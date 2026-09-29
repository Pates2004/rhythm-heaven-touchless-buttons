from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from build_touchless_buttons import assemble
from disasm_nds import added_arm9_autoload
from test_button_flow import press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(description='Compare Game Select sound channels.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('state', type=Path)
    parser.add_argument('--replace-tile-cue', type=lambda value: int(value, 0))
    parser.add_argument('--expect-stronger-cursor', action='store_true')
    args = parser.parse_args()
    extension_base, extension = added_arm9_autoload(args.rom.read_bytes())
    flag_address = extension_base + len(extension) - 4
    emu = DeSmuME()
    events: list[tuple[int, int]] = []
    native: list[tuple[int, int, int, int, int]] = []
    levels: list[tuple[int, int]] = []
    scene = [0]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            0x0228ACAC,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xffffffff
            ),
        )
        def capture_play(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            events.append((regs.r1 & 0xffffffff,
                           emu.memory.unsigned.read_long(0x022786b0)))

        emu.memory.register_exec(0x0200C320, capture_play)
        def capture_native(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            native.append((regs.r0 & 0xffffffff, regs.r1 & 0xffffffff,
                           regs.r2 & 0xffffffff, regs.r3 & 0xffffffff,
                           emu.memory.unsigned.read_long(regs.r13 & 0xffffffff)))
            if (args.replace_tile_cue is not None and regs.r2 == 0x35
                    and emu.memory.unsigned.read_long(flag_address) == 1):
                regs.r2 = args.replace_tile_cue

        emu.memory.register_exec(0x02014520, capture_native)
        emu.memory.register_exec(
            0x0200C49C,
            lambda _address, _size: levels.append((
                emu.memory.register_arm9.r0 & 0xffffffff,
                emu.memory.register_arm9.r1 & 0xffffffff,
            )),
        )

        def channels() -> tuple[tuple[int, int, int, int], ...]:
            mem = emu.memory.unsigned
            return tuple(tuple(mem.read_long(0x04000400 + 16 * index + offset)
                               for offset in (0, 4, 8, 12))
                         for index in range(16))

        def trial(label: str, key: int | None = None, touch: bool = False,
                  mute_cursor: bool = False) -> list[tuple[tuple[int, ...], ...]]:
            emu.savestate.load_file(str(args.state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 25)
            assert scene[0], 'Game Select scene did not load'
            if emu.memory.unsigned.read_long(scene[0] + 0x118c):
                press(emu, Keys.KEY_B, hold=8, after=240)
            run_frames(emu, 30)
            assert not emu.memory.unsigned.read_long(scene[0] + 0x118c)
            if mute_cursor:
                emu.memory.write(0x02281400, 0x02281404, 1,
                                 assemble(0x02281400, 'nop'))
            events.clear()
            native.clear()
            levels.clear()
            if key is not None:
                emu.input.keypad_add_key(keymask(key))
            if touch:
                emu.input.touch_set_pos(64, 96)
            frames = []
            for frame in range(56):
                if frame == 8:
                    if key is not None:
                        emu.input.keypad_rm_key(keymask(key))
                    if touch:
                        emu.input.touch_release()
                emu.cycle(with_joystick=False)
                frames.append(channels())
            manager = emu.memory.unsigned.read_long(0x022786b0)
            ui_manager = emu.memory.unsigned.read_long(0x0228764c)
            print(f'{label}: cursor={emu.memory.unsigned.read_long(0x0228f20c)} '
                  f'calls={[(hex(sound), hex(bank)) for sound, bank in events]} '
                  f'manager=0x{manager:x} ui=0x{ui_manager:x} '
                  f'native={[(hex(a), hex(b), hex(c), hex(d), hex(e)) for a, b, c, d, e in native]} '
                  f'levels={[(hex(a), hex(b)) for a, b in levels]}', flush=True)
            return frames

        idle = trial('idle')
        right = None
        muted = None
        for label, key, touched, ablated in (
            ('right', Keys.KEY_RIGHT, False, False),
            ('right_without_cursor_call', Keys.KEY_RIGHT, False, True),
            ('down', Keys.KEY_DOWN, False, False),
            ('extras', Keys.KEY_LEFT, False, False),
            ('touch_game', None, True, False),
        ):
            frames = trial(label, key, touched, ablated)
            if label == 'right':
                right = frames
            elif label == 'right_without_cursor_call':
                muted = frames
            changed = {}
            for index in range(16):
                deltas = [(frame, current[index])
                          for frame, (base, current) in enumerate(zip(idle, frames))
                          if base[index] != current[index]]
                if deltas:
                    changed[index] = (len(deltas),
                                      [(frame, tuple(hex(word) for word in words))
                                       for frame, words in deltas[:3]])
            print(f'{label} channel_differences={changed}', flush=True)
        assert right is not None and muted is not None
        specific = {index: sum(left[index] != right_frame[index]
                               for left, right_frame in zip(right, muted))
                    for index in range(16)}
        print(f'cursor_call_specific_channel_frames={specific}', flush=True)
        assert any(specific.values()), 'Cursor call did not reach sound hardware'
        if args.expect_stronger_cursor:
            assert specific[0] >= 12, (
                f'Game movement is still the very short 0x35 cue: {specific}'
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
