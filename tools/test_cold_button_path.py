from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C
SAVE_UPDATE = 0x02288290
PRACTICE_UPDATE = 0x02288530
PRACTICE_SIGNAL = 0x02280C74
GAME_SELECT_UPDATE = 0x0228ACAC


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Test a new save from cold boot through Game Select without touch."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument('--paused-state', type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes = {"save": 0, "practice": 0, "games": 0}
    practice_signals: list[int] = []
    onboarding_mode_seen: set[int] = set()
    yes_calls = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(name: str):
            def callback(_address: int, _size: int) -> None:
                scenes[name] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

            return callback

        def capture_signal(_address: int, _size: int) -> None:
            practice_signals.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(SAVE_UPDATE, capture_scene("save"))
        emu.memory.register_exec(PRACTICE_UPDATE, capture_scene("practice"))
        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene("games"))
        emu.memory.register_exec(PRACTICE_SIGNAL, capture_signal)
        emu.memory.register_exec(
            0x02053184,
            lambda _address, _size: onboarding_mode_seen.add(
                emu.memory.unsigned.read_long(0x0203812C) & 0x16000
            ),
        )
        emu.memory.register_exec(
            0x02287460,
            lambda _address, _size: yes_calls.__setitem__(0, yes_calls[0] + 1),
        )
        mem = emu.memory.unsigned

        for _ in range(2400):
            emu.cycle(with_joystick=False)
            title = mem.read_long(TITLE_POINTER)
            if not 0x02000000 <= title < 0x02400000:
                title = TITLE
            if mem.read_long(title + 0xBB4) == 1 and mem.read_long(title + 0xC0C):
                break
        else:
            raise AssertionError("Title prompt did not become ready")

        run_frames(emu, 180)
        press(emu, Keys.KEY_A, Keys.KEY_B, after=360)
        save = scenes["save"]
        assert 0x02000000 <= save < 0x02400000, "A+B did not open saves"
        assert mem.read_long(save + 0xBB4) == 0
        press(emu, Keys.KEY_A, after=180)
        assert mem.read_long(save + 0xBB4) == 4, "A did not open name entry"
        press(emu, Keys.KEY_A, after=180)
        assert mem.read_long(save + 0xBB4) == 6, "A did not open confirmation"
        press(emu, Keys.KEY_LEFT, after=30)
        press(emu, Keys.KEY_A, after=600)
        assert mem.read_long(save + 0xBB4) != 6, "Save was not confirmed"

        for step in range(1, 7):
            press(emu, Keys.KEY_A, hold=8, after=360)
            if scenes["practice"]:
                break
        else:
            raise AssertionError(
                f'Buttons did not reach mandatory practice: '
                f'yes_calls={yes_calls[0]} modes={sorted(onboarding_mode_seen)} '
                f'current=0x{mem.read_long(0x0203812C):08x}'
            )
        assert scenes["games"] == 0, "Test skipped mandatory practice"
        print(f"practice_reached=ok intro_steps={step}", flush=True)

        for _ in range(2):
            press(emu, Keys.KEY_A, after=300)
        assert scenes["practice"] and not scenes["games"]
        before = len(practice_signals)
        for _ in range(10):
            press(emu, Keys.KEY_X, hold=2, after=300)
        assert len(practice_signals) > before, "X did not trigger practice actions"
        print(
            f"practice_taps={len(practice_signals) - before} "
            f"state={mem.read_long(scenes['practice'] + 0xBB4)}",
            flush=True,
        )

        for step in range(1, 121):
            button = Keys.KEY_A if step % 2 else Keys.KEY_Y
            press(emu, button, hold=1, after=360)
            if scenes["games"]:
                break
        else:
            raise AssertionError("Buttons did not reach Game Select")

        run_frames(emu, 180)
        overlay_ids = {overlay_id for _, overlay_id in identify_overlay(emu, rom)}
        assert 18 in overlay_ids, f"Game Select overlay is missing: {overlay_ids}"
        assert emu.is_running(), "Emulator stopped after practice"
        available = [
            index for index in (*range(25), *range(30, 55))
            if mem.read_long(
                mem.read_long(scenes['games'] + 0xBE8 + index * 4) + 8
            )
        ]
        assert available, 'Game Select has no available game'
        selected = mem.read_long(0x0228F20C)
        assert selected == available[0], (
            f'First available game is {available[0]}, but cursor chose {selected}'
        )
        print(
            f"cold_button_path=ok practice_steps={step} "
            f"game_scene=0x{scenes['games']:08x} first_game={selected} "
            f"overlays={sorted(overlay_ids)}",
            flush=True,
        )
        if args.output:
            output = args.output.resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            emu.screenshot().save(output.with_suffix(".png"))
            emu.savestate.save_file(str(output.with_suffix(".dst")))
            print(f"game_select_state={output.with_suffix('.dst')}")

        for _ in range(3):
            press(emu, Keys.KEY_A, hold=8, after=240)
        run_frames(emu, 600)
        game_overlays = {overlay_id for _, overlay_id in identify_overlay(emu, rom)}
        assert 18 not in game_overlays and any(
            overlay not in (0, 46) for overlay in game_overlays
        ), f"A did not enter a real minigame: {game_overlays}"
        assert emu.is_running(), "Emulator stopped when starting a minigame"
        game_screen = emu.screenshot()
        assert game_screen.convert("RGB").getbbox(), "Minigame remains black after loading"
        print(f"minigame_tutorial_reached=ok overlays={sorted(game_overlays)}", flush=True)
        if args.output:
            game = output.with_name(output.name + "_minigame")
            game_screen.save(game.with_suffix(".png"))
            emu.savestate.save_file(str(game.with_suffix(".dst")))
        if args.paused_state:
            press(emu, Keys.KEY_SELECT, hold=8, after=180)
            press(emu, Keys.KEY_START, hold=8, after=30)
            assert emu.memory.unsigned.read_long(0x02264B54 + 0x54) & 2, (
                'The first minigame did not display its pause menu'
            )
            destination = args.paused_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))
            print(f'paused_state={destination}')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
