from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import added_arm9_autoload
from test_button_flow import changed_pixels, identify_overlay, press, run_frames


GAME_SELECT_UPDATE = 0x0228ACAC
CURSOR_INDEX = 0x0228F20C
TILE_VTABLE = 0x0228D3E0
GAME_INDICES = tuple(range(25)) + tuple(range(30, 55))


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Open naturally available games from a completed save by buttons.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--indices', type=int, nargs='+', default=[0, 10, 20, 30, 40, 54])
    parser.add_argument('--settle-frames', type=int, default=240)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--state-prefix', type=Path)
    parser.add_argument(
        '--exercise-actions', action='store_true',
        help='Check tap and flick events after each game has rendered.',
    )
    parser.add_argument(
        '--check-pause', action='store_true',
        help='Open native pause, visibly select Quit, and return by buttons.',
    )
    parser.add_argument(
        '--check-audio-pitch', action='store_true',
        help='Reject raised entry pitch; also check pause with --check-pause.',
    )
    args = parser.parse_args()
    if any(index not in GAME_INDICES for index in args.indices):
        parser.error('Every requested index must be a game tile, not a side item or slider')

    rom = args.rom.resolve()
    autoload_base, autoload = added_arm9_autoload(rom.read_bytes())
    audio_flag = autoload_base + len(autoload) - 4
    emu = DeSmuME()
    scene = [0]
    sounds: list[tuple[int, int]] = []
    native_audio: list[tuple[int, int]] = []
    action = ['']
    events: dict[str, Counter[tuple[int, int, int, int]]] = {}
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            GAME_SELECT_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        def capture_sound(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            sounds.append((registers.r0 & 0xFFFFFFFF, registers.r1 & 0xFFFFFFFF))

        emu.memory.register_exec(0x0200C320, capture_sound)
        if args.check_audio_pitch:
            def capture_native(_address: int, _size: int) -> None:
                registers = emu.memory.register_arm9
                native_audio.append((
                    registers.r2 & 0xFFFFFFFF,
                    emu.memory.unsigned.read_long(registers.r13 & 0xFFFFFFFF),
                ))

            emu.memory.register_exec(0x02014520, capture_native)
        if args.exercise_actions:
            def capture_event(_address: int, _size: int) -> None:
                if not action[0]:
                    return
                regs = emu.memory.register_arm9
                stack = regs.r13 & 0xFFFFFFFF
                mem = emu.memory.unsigned
                events[action[0]][
                    (regs.r0 & 0xFFFFFFFF, mem.read_short(stack),
                     mem.read_short(stack + 2), mem.read_short(stack + 4))
                ] += 1

            emu.memory.register_exec(0x02006418, capture_event)

        completed = 0
        for target in args.indices:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 4)
            assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
            if word(emu, scene[0] + 0x118C):
                press(emu, Keys.KEY_B, hold=8, after=240)
                assert not word(emu, scene[0] + 0x118C)

            candidate = word(emu, scene[0] + 0xBE8 + target * 4)
            assert candidate and word(emu, candidate) == TILE_VTABLE, (
                f'Game {target} has no tile in this save'
            )
            assert word(emu, candidate + 8), (
                f'Game {target} is not naturally available in this save'
            )

            assert word(emu, CURSOR_INDEX) == 0, 'Unexpected Game Select entry'
            stage = target >= 30
            column = target % 5 + (5 if stage else 0)
            row = (target - 30) // 5 if stage else target // 5
            for _ in range(column):
                press(emu, Keys.KEY_RIGHT, hold=2, after=16)
            for _ in range(row):
                press(emu, Keys.KEY_DOWN, hold=2, after=16)
            assert word(emu, CURSOR_INDEX) == target, (
                f'Game {target} was not reachable with the spatial D-pad'
            )

            tile = word(emu, 0x0228F208)
            assert word(emu, tile) == TILE_VTABLE and word(emu, tile + 8), (
                f'Game {target} is not naturally available'
            )
            before = emu.screenshot()
            sound_start = len(sounds)
            press(emu, Keys.KEY_A, hold=8, after=180)
            assert word(emu, scene[0] + 0x118C) == 1, (
                f'A did not open the description for game {target}'
            )
            assert (0, 0x24) in sounds[sound_start:], (
                f'A did not play the confirmation cue for game {target}'
            )
            native_audio.clear()
            press(emu, Keys.KEY_A, hold=8, after=360)
            if args.check_audio_pitch:
                entry_cues = [pitch for cue, pitch in native_audio
                              if cue in (0x24, 0x29)]
                assert entry_cues and all(pitch == 0 for pitch in entry_cues), (
                    f'Game {target} entry raised a native cue', native_audio
                )
            for _ in range(60):
                overlays = {i for _, i in identify_overlay(emu, rom)[:2]}
                if 18 not in overlays and changed_pixels(before, emu.screenshot()):
                    break
                run_frames(emu, 30)
            else:
                raise AssertionError(f'Game {target} did not leave Game Select visibly')
            elapsed = 0
            for _ in range(15):
                run_frames(emu, args.settle_frames if elapsed == 0 else 120)
                elapsed += args.settle_frames if elapsed == 0 else 120
                overlays = {i for _, i in identify_overlay(emu, rom)[:2]}
                screen = emu.screenshot().convert('RGB')
                if 18 not in overlays and screen.getbbox() and changed_pixels(before, screen):
                    break
            else:
                raise AssertionError(
                    f'Game {target} did not render after {elapsed} frames: '
                    f'overlays={overlays}'
                )
            assert emu.is_running(), f'Emulator stopped starting game {target}'
            assert word(emu, audio_flag) == 0, (
                f'Game Select navigation audio leaked into game {target}'
            )
            if args.state_prefix:
                prefix = args.state_prefix.resolve()
                destination = prefix.with_name(
                    prefix.name + f'_{target:02d}.dst'
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                emu.savestate.save_file(str(destination))
            if args.exercise_actions:
                for name, key in (
                    ('A', Keys.KEY_A), ('B', Keys.KEY_B),
                    ('X', Keys.KEY_X), ('Y', Keys.KEY_Y),
                ):
                    events[name] = Counter()
                    action[0] = name
                    press(emu, key, hold=8, after=4)
                    action[0] = ''
                    if name in ('A', 'B'):
                        assert events[name][(1, 128, 96, 1)] > 0, (
                            f'{name} did not produce a tap in game {target}'
                        )
                    # X and Y follow Touchless game-specific handling; their
                    # effect is compared with the base ROM by the parity test.
                    assert emu.is_running(), f'Game {target} stopped after {name}'
                    assert word(emu, audio_flag) == 0, (
                        f'Navigation audio leaked after {name} in game {target}'
                    )
            if args.check_pause:
                press(emu, Keys.KEY_SELECT, hold=8, after=180)
                native_audio.clear()
                press(emu, Keys.KEY_START, hold=8, after=30)
                if args.check_audio_pitch:
                    pause_cues = [pitch for cue, pitch in native_audio if cue == 0x31]
                    assert pause_cues and all(pitch == 0 for pitch in pause_cues), (
                        f'Game {target} pause raised the native opening cue',
                        native_audio
                    )
                memory = emu.memory.unsigned
                assert memory.read_long(0x02264B54) == 0x0203DB34 and (
                    memory.read_long(0x02264B54 + 0x54) & 2
                ), f'Game {target} did not display the native Pause banner'
                widgets = (0x0226498C, 0x02264A70)
                assert all(
                    memory.read_long(widget) == 0x0203DB34
                    and memory.read_long(widget + 0x54) & 0x8000
                    for widget in widgets
                ), f'Game {target} did not expose its native pause buttons'
                paused = emu.screenshot()
                press(emu, Keys.KEY_RIGHT, hold=8, after=20)
                assert changed_pixels(paused, emu.screenshot()) > 0, (
                    f'Game {target} pause has no visible D-pad focus'
                )
                assert 18 not in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                    f'Game {target} Quit was activated by the D-pad alone'
                )
                press(emu, Keys.KEY_A, hold=8, after=360)
                assert 18 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                    f'Game {target} could not return from pause with A'
                )
                assert emu.is_running(), f'Game {target} stopped during pause exit'
            if args.output:
                output = args.output.resolve().with_name(
                    args.output.name + f'_{target:02d}.png'
                )
                output.parent.mkdir(parents=True, exist_ok=True)
                screen.save(output)
            action_status = 'sampled' if args.exercise_actions else 'not_checked'
            print(
                f'game_entry={target} overlays={sorted(overlays)} '
                f'load_frames={elapsed} controls=ok '
                f'actions={action_status} '
                f'pause={"ok" if args.check_pause else "not_checked"}',
                flush=True,
            )
            completed += 1
        print('game_entries_checked={} audio_pitch={}'.format(
            completed, 'ok' if args.check_audio_pitch else 'not_checked'
        ), flush=True)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
