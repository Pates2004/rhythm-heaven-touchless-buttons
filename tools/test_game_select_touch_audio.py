from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import added_arm9_autoload
from test_button_flow import press, run_frames, touch


GAME_SELECT_UPDATE = 0x0228ACAC
CURSOR_INDEX = 0x0228F20C
NATIVE_CUES = {0x3E, 0x55}


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare native touch and D-pad Game Select sound calls.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('state', type=Path)
    parser.add_argument('--replace-button-cue', action='store_true')
    parser.add_argument('--expect-patched', action='store_true')
    args = parser.parse_args()
    if args.expect_patched and args.replace_button_cue:
        parser.error('Use either an installed patch or an emulator-only substitution')
    autoload_base, autoload = added_arm9_autoload(args.rom.read_bytes())
    audio_flag = autoload_base + len(autoload) - 4

    emu = DeSmuME()
    scene = [0]
    calls: list[tuple[int, int]] = []
    native_calls: list[tuple[int, int, int, int]] = []
    native_sources: list[tuple[int, int, int, int, int]] = []
    current_case = ['']
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            GAME_SELECT_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        emu.memory.register_exec(
            0x0200C320,
            lambda _address, _size: calls.append((
                emu.memory.register_arm9.r1 & 0xFFFFFFFF,
                emu.memory.register_arm9.lr & 0xFFFFFFFF,
            )),
        )
        def capture_native(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            native_calls.append((
                regs.lr & 0xFFFFFFFF,
                regs.r1 & 0xFFFFFFFF,
                regs.r2 & 0xFFFFFFFF,
                mem.read_long(audio_flag),
            ))
            if (args.replace_button_cue and current_case[0].startswith('dpad_')
                    and regs.r2 in NATIVE_CUES):
                regs.r2 = 0x35

        emu.memory.register_exec(0x02014520, capture_native)
        def capture_source(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            native_sources.append((
                regs.lr & 0xFFFFFFFF, regs.r0 & 0xFFFFFFFF,
                regs.r2 & 0xFFFFFFFF, mem.read_long(audio_flag),
                mem.read_long(CURSOR_INDEX),
            ))

        emu.memory.register_exec(0x022813D0, capture_source)
        mem = emu.memory.unsigned

        def load() -> None:
            emu.savestate.load_file(str(args.state.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 30)
            assert 0x02000000 <= scene[0] < 0x02400000
            if mem.read_long(scene[0] + 0x118C):
                press(emu, Keys.KEY_B, hold=8, after=240)
            calls.clear()
            native_calls.clear()
            native_sources.clear()

        results: dict[str, list[tuple[int, int]]] = {}
        for label, action in (
            ('dpad_right', lambda: press(emu, Keys.KEY_RIGHT, hold=8, after=40)),
            ('dpad_down', lambda: press(emu, Keys.KEY_DOWN, hold=8, after=40)),
            ('dpad_left_extras', lambda: press(emu, Keys.KEY_LEFT, hold=8, after=40)),
            ('dpad_extras_down', lambda: (
                press(emu, Keys.KEY_LEFT, hold=8, after=40),
                calls.clear(),
                press(emu, Keys.KEY_DOWN, hold=8, after=40),
            )),
            ('dpad_extras_right', lambda: (
                press(emu, Keys.KEY_LEFT, hold=8, after=40),
                calls.clear(),
                press(emu, Keys.KEY_RIGHT, hold=8, after=40),
            )),
            ('touch_64_96', lambda: touch(emu, 64, 96, hold=8, after=60)),
            ('touch_236_96', lambda: touch(emu, 236, 96, hold=8, after=60)),
        ):
            load()
            current_case[0] = label
            start_index = mem.read_long(CURSOR_INDEX)
            action()
            results[label] = list(calls)
            print(
                f'{label} cursor={start_index}->{mem.read_long(CURSOR_INDEX)} '
                f'description={mem.read_long(scene[0] + 0x118C)} '
                f'sounds={[(hex(sound), hex(caller)) for sound, caller in calls]} '
                f'native={[(hex(caller), hex(context), hex(cue), hex(value)) for caller, context, cue, value in native_calls[:10]]}',
                flush=True,
            )
            print(f'{label} sources={[(hex(caller), hex(owner), hex(cue), flag, cursor) for caller, owner, cue, flag, cursor in native_sources[:10]]}', flush=True)
            assert emu.is_running()
            if args.expect_patched:
                assert mem.read_long(audio_flag) == 0, 'Navigation audio flag leaked'

        expected_cues = {0x35} if args.replace_button_cue else NATIVE_CUES
        if args.expect_patched:
            expected_cues = {0x3e}
            for direction in ('dpad_right', 'dpad_down'):
                assert [sound for sound, _ in results[direction]] == [0x3e], (
                    direction, results[direction]
                )
            assert all([sound for sound, _ in results[label]] == [0x35, 0x36]
                       for label in ('touch_64_96', 'touch_236_96'))
            assert [sound for sound, _ in results['dpad_left_extras']] == [0x29], (
                results['dpad_left_extras']
            )
            assert [sound for sound, _ in results['dpad_extras_down']] == [0x29]
            assert [sound for sound, _ in results['dpad_extras_right']] == [0x3e]
        assert any(sound in expected_cues for sound, _ in results['dpad_right'])
        assert any(sound in expected_cues for sound, _ in results['dpad_down'])
        if args.expect_patched:
            print('native_touch_preserved_separately_from_button_movement=ok')
        else:
            touch_cues = {sound for label in ('touch_64_96', 'touch_236_96')
                          for sound, _ in results[label] if sound in expected_cues}
            if touch_cues:
                assert touch_cues.intersection(
                    sound for sound, _ in results['dpad_right'] + results['dpad_down']
                ), 'Touch and D-pad use unrelated cursor sound IDs'
                print('native_touch_and_dpad_cursor_ids_overlap=ok')
            else:
                print('touch_and_unpatched_dpad_ids_differ=expected')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
