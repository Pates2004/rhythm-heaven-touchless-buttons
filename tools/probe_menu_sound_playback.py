from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from build_touchless_buttons import assemble
from test_button_flow import press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(description='Inspect DS menu sound playback.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('save_state', type=Path)
    parser.add_argument('game_state', type=Path)
    parser.add_argument('--sweep-save', action='store_true')
    parser.add_argument('--save-ids', nargs='*', type=lambda text: int(text, 0),
                        default=[])
    parser.add_argument('--replace', type=lambda text: int(text, 0))
    args = parser.parse_args()
    emu = DeSmuME()
    calls: list[list[int]] = []
    sound_trace: list[tuple[str, int, int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture_call(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sound_id = regs.r1 & 0xFFFFFFFF
            if sound_id == 0x35 and args.replace is not None:
                regs.r1 = args.replace
            calls.append([sound_id, 0, 0, regs.r0 & 0xffffffff,
                          regs.lr & 0xffffffff])

        def capture_return(_address: int, _size: int) -> None:
            if calls:
                handle = emu.memory.register_arm9.r4 & 0xFFFFFFFF
                calls[-1][1] = handle
                calls[-1][2] = (emu.memory.unsigned.read_long(handle + 0x30)
                                 if handle else 0)

        emu.memory.register_exec(0x0200C320, capture_call)
        emu.memory.register_exec(0x0200C340, capture_return)

        for address, name in ((0x02029F40, 'sequence'),
                              (0x02028B54, 'archive_swap'),
                              (0x02028BE0, 'lookup_input'),
                              (0x02029F3C, 'lookup_output'),
                              (0x02029F58, 'bank'),
                              (0x02029F70, 'player'),
                              (0x0202A14C, 'start')):
            def trace(_address: int, _size: int, label: str = name) -> None:
                regs = emu.memory.register_arm9
                manager = emu.memory.unsigned.read_long(0x022786b0)
                archive = (emu.memory.unsigned.read_long(manager + 0x8c)
                           if 0x02000000 <= manager < 0x02400000 else 0)
                sound_trace.append((label, regs.r0 & 0xffffffff,
                                    regs.r2 & 0xffffffff, regs.lr & 0xffffffff,
                                    archive))
            emu.memory.register_exec(address, trace)

        def channels() -> tuple[int, ...]:
            return tuple(emu.memory.unsigned.read_long(0x04000400 + offset)
                         for offset in range(16 * 16) if offset % 4 == 0)

        def sample(label: str, key: int | None, report: bool = True
                   ) -> list[tuple[int, ...]]:
            calls.clear()
            sound_trace.clear()
            before = channels()
            ui_manager = emu.memory.unsigned.read_long(0x0228764c)
            if key is not None:
                emu.input.keypad_add_key(keymask(key))
            during = []
            for _ in range(8):
                emu.cycle(with_joystick=False)
                during.append(channels())
            if key is not None:
                emu.input.keypad_rm_key(keymask(key))
            run_frames(emu, 30)
            changed = sorted({i // 4 for i, value in enumerate(before)
                              if any(frame[i] != value for frame in during)})
            started = [i for i in range(16) if not before[i * 4] & 0x80000000
                       and any(frame[i * 4] & 0x80000000 for frame in during)]
            if report:
                print(f'{label}: sounds={[[hex(value) for value in call] for call in calls]} '
                      f'ui_manager=0x{ui_manager:08x} channels={changed} '
                      f'started={started} trace={sound_trace[:12]}',
                      flush=True)
            return during

        for name, key in (('save_idle', None), ('save_right', Keys.KEY_RIGHT),
                          ('save_a', Keys.KEY_A), ('save_b', Keys.KEY_B)):
            emu.savestate.load_file(str(args.save_state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 25)
            sample(name, key)

        for sound_id in args.save_ids:
            emu.savestate.load_file(str(args.save_state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 25)
            instruction = assemble(0x02289C30, f'mov r1, #{sound_id}')
            emu.memory.write(0x02289C30, 0x02289C34, 1, instruction)
            sample(f'save_id_{sound_id:02x}', Keys.KEY_RIGHT)

        emu.savestate.load_file(str(args.save_state.resolve()))
        emu.volume_set(0)
        run_frames(emu, 25)
        sound_trace.clear()
        calls.clear()
        emu.input.touch_set_pos(60, 50)
        run_frames(emu, 8)
        emu.input.touch_release()
        run_frames(emu, 30)
        print(f'save_native_touch: calls={calls} trace={sound_trace[:24]}',
              flush=True)

        if args.sweep_save:
            emu.savestate.load_file(str(args.save_state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 25)
            idle = sample('save_reference', None, report=False)
            for sound_id in range(0x60):
                emu.savestate.load_file(str(args.save_state.resolve()))
                emu.volume_set(0)
                run_frames(emu, 25)
                instruction = assemble(0x02289C30, f'mov r1, #{sound_id}')
                emu.memory.write(0x02289C30, 0x02289C34, 1, instruction)
                result = sample('save_sweep', Keys.KEY_RIGHT, report=False)
                extra = sorted({index // 4 for baseline, frame in zip(idle, result)
                                for index, (left, right) in enumerate(zip(baseline, frame))
                                if left != right})
                if extra:
                    print(f'save_sound_id=0x{sound_id:02x} extra_channels={extra}',
                          flush=True)

        emu.savestate.load_file(str(args.game_state.resolve()))
        emu.volume_set(0)
        run_frames(emu, 25)
        press(emu, Keys.KEY_B, hold=8, after=240)
        native_objects: list[tuple[int, int, int]] = []

        def native_sound_return(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            object_address = regs.r5 & 0xffffffff
            native_objects.append((object_address,
                                   emu.memory.unsigned.read_long(0x0228f208),
                                   regs.r0 & 0xffffffff))

        emu.memory.register_exec(0x02014538, native_sound_return)
        sample('game_idle', None)
        sample('game_right', Keys.KEY_RIGHT)
        print(f'game_native_sound_objects={native_objects[:8]} '
              f'campaign=0x{emu.memory.unsigned.read_long(0x0228f204):08x} '
              f'game_scene=0x{emu.memory.unsigned.read_long(0x0228f208):08x} '
              f'native_handle=0x{emu.memory.unsigned.read_long(native_objects[-1][0] + 0x5c):08x}',
              flush=True)
        for index in range(2, 6):
            sample(f'game_right_{index}', Keys.KEY_RIGHT)
        sample('game_a', Keys.KEY_A)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
