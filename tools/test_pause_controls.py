from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


SOUND_PLAY = 0x0200C320


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument('--output', type=Path, default=Path('Workspace/pause_controls'))
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument(
        "--check-touch-lock", action="store_true",
        help="Verify locked physical touch and buttons coexist on the pause screen.",
    )
    parser.add_argument(
        "--check-reopen", action="store_true",
        help="Verify that leaving and reopening pause resets the Quit selection.",
    )
    parser.add_argument(
        "--check-post-resume-actions", action="store_true",
        help="Verify that A/B return to Touchless actions after Continue.",
    )
    parser.add_argument(
        "--check-menu-after-quit", action="store_true",
        help="Verify D-pad and A still work in Game Select after Quit.",
    )
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    sounds: list[tuple[int, int]] = []
    game_select_scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            0x0228ACAC,
            lambda _address, _size: game_select_scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )

        def capture_sound(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sounds.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

        def load() -> None:
            emu.savestate.load_file(str(state))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
            emu.memory.register_exec(SOUND_PLAY, capture_sound)
            emu.volume_set(0)
            run_frames(emu, 2)

        load()
        paused = emu.screenshot()
        press(emu, Keys.KEY_A, hold=8, after=120)
        continued = emu.screenshot()
        assert changed_pixels(paused, continued) > 0, "A did not choose Continue"
        assert not emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
            'A did not actually close the pause screen'
        )

        load()
        press(emu, Keys.KEY_B, hold=8, after=120)
        backed = emu.screenshot()
        assert changed_pixels(paused, backed) > 0, "B did not choose Continue"
        assert not emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
            'B did not actually close the pause screen'
        )

        load()
        before_sounds = len(sounds)
        press(emu, Keys.KEY_RIGHT, hold=8, after=20)
        assert (0, 0x29) in sounds[before_sounds:], "Missing save-style pause cursor sound"
        still_paused = emu.screenshot()
        assert changed_pixels(paused, still_paused) > 0, (
            'D-pad did not visibly focus the Quit button'
        )
        for key in (Keys.KEY_RIGHT, Keys.KEY_UP, Keys.KEY_DOWN):
            before_sounds = len(sounds)
            press(emu, key, hold=8, after=20)
            assert (0, 0x29) not in sounds[before_sounds:], (
                f'Pause cursor sounded past its boundary on {key}'
            )
        press(emu, Keys.KEY_LEFT, hold=8, after=20)
        assert changed_pixels(paused, emu.screenshot()) == 0, (
            'Moving back did not restore the Continue focus'
        )
        before_sounds = len(sounds)
        press(emu, Keys.KEY_LEFT, hold=8, after=20)
        assert (0, 0x29) not in sounds[before_sounds:], (
            'Pause cursor sounded before Continue'
        )
        press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=30)
        assert emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
            'A+B activated the pause menu'
        )
        press(emu, Keys.KEY_RIGHT, hold=8, after=20)
        press(emu, Keys.KEY_A, hold=8, after=360)
        quit_result = emu.screenshot()
        assert changed_pixels(paused, quit_result) > 0, "A did not choose Quit"
        assert 18 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
            'A on the selected Quit did not return to Game Select'
        )
        if args.check_menu_after_quit:
            assert game_select_scene[0], 'Game Select did not update after Quit'
            if emu.memory.unsigned.read_long(game_select_scene[0] + 0x118C):
                press(emu, Keys.KEY_B, hold=8, after=240)
                assert not emu.memory.unsigned.read_long(
                    game_select_scene[0] + 0x118C
                ), 'B did not close the returned game description'
            previous = emu.memory.unsigned.read_long(0x0228F20C)
            press(emu, Keys.KEY_LEFT, hold=8, after=24)
            assert emu.memory.unsigned.read_long(0x0228F20C) != previous, (
                'D-pad did not recover after Quit'
            )
            press(emu, Keys.KEY_RIGHT, hold=8, after=24)
            assert emu.memory.unsigned.read_long(0x0228F20C) == previous, (
                'D-pad did not return from the extras column'
            )
            press(emu, Keys.KEY_A, hold=8, after=180)
            assert emu.memory.unsigned.read_long(game_select_scene[0] + 0x118C), (
                'A did not open a Game Select description after Quit'
            )

        load()
        touch(emu, 120, 128, hold=8, after=360)
        assert 18 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
            'Physical touch did not select Quit with button focus enabled'
        )

        if args.check_touch_lock:
            load()
            press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
            assert emu.memory.unsigned.read_long(0x0203812C) & 0x8000, (
                'L+R did not lock physical touch in pause'
            )
            touch(emu, 120, 128, hold=8, after=120)
            assert 18 not in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                'Physical touch selected Quit while locked'
            )
            press(emu, Keys.KEY_RIGHT, hold=8, after=20)
            press(emu, Keys.KEY_A, hold=8, after=360)
            assert 18 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                'Touch lock also blocked button Quit'
            )
            assert emu.memory.unsigned.read_long(0x0203812C) & 0x8000, (
                'Touch lock was lost when leaving pause'
            )

            load()
            press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
            press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
            assert not emu.memory.unsigned.read_long(0x0203812C) & 0x8000, (
                'L+R did not unlock physical touch in pause'
            )
            touch(emu, 120, 128, hold=8, after=360)
            assert 18 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                'Touch did not recover after unlocking in pause'
            )

        if args.check_reopen:
            load()
            press(emu, Keys.KEY_RIGHT, hold=8, after=20)
            press(emu, Keys.KEY_B, hold=8, after=120)
            assert not emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
                'B did not unpause before reopening'
            )
            press(emu, Keys.KEY_START, hold=8, after=30)
            assert emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
                'Pause did not become visible after reopening'
            )
            assert all(
                emu.memory.unsigned.read_long(widget + 0x54) & 0x8000
                for widget in (0x0226498C, 0x02264A70)
            ), 'Pause did not reopen after B'
            press(emu, Keys.KEY_A, hold=8, after=120)
            assert 18 not in {overlay for _, overlay in identify_overlay(emu, rom)}, (
                'Quit selection remained active after reopening pause'
            )
            assert emu.is_running(), 'The minigame stopped after resuming twice'

        if args.check_post_resume_actions:
            touch_events: list[tuple[int, int, int, int]] = []

            def capture_touch(_address: int, _size: int) -> None:
                registers = emu.memory.register_arm9
                stack = registers.r13 & 0xFFFFFFFF
                memory = emu.memory.unsigned
                touch_events.append((
                    registers.r0 & 0xFFFFFFFF,
                    memory.read_short(stack),
                    memory.read_short(stack + 2),
                    memory.read_short(stack + 4),
                ))

            emu.memory.register_exec(0x02006418, capture_touch)
            for key in (Keys.KEY_A, Keys.KEY_B):
                load()
                press(emu, Keys.KEY_B, hold=8, after=120)
                assert not emu.memory.unsigned.read_long(0x0203812C) & 0x2000, (
                    'Pause still masks game actions after Continue'
                )
                touch_events.clear()
                press(emu, key, hold=8, after=30)
                assert (1, 128, 96, 1) in touch_events, (
                    f'{key} did not produce a game tap after Continue'
                )

        paused.save(output.with_name(output.name + "_paused.png"))
        continued.save(output.with_name(output.name + "_continue.png"))
        quit_result.save(output.with_name(output.name + "_quit.png"))
        print(
            "pause_controls=ok visual_focus=ok touch_quit=ok "
            f"touch_lock={'ok' if args.check_touch_lock else 'not_checked'} "
            f"reopen={'ok' if args.check_reopen else 'not_checked'} "
            f"post_resume={'ok' if args.check_post_resume_actions else 'not_checked'} "
            f"post_quit_menu={'ok' if args.check_menu_after_quit else 'not_checked'} "
            f"sounds={sounds[before_sounds:]} running={emu.is_running()}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
