from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


def has_overlay(emu: DeSmuME, rom: Path, overlay_id: int) -> bool:
    return overlay_id in {item for _, item in identify_overlay(emu, rom)[:3]}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check a no-touch first game from tutorial through results and back."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("tutorial_state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument('--probe-button-flag', action='store_true')
    args = parser.parse_args()
    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.tutorial_state.resolve()))
        run_frames(emu, 4)
        assert has_overlay(emu, rom, 4), "First game tutorial is not active"
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        assert has_overlay(emu, rom, 4), "Select did not enter the first minigame"

        for elapsed in range(600, 12001, 600):
            run_frames(emu, 600)
            if has_overlay(emu, rom, 20):
                break
        else:
            raise AssertionError("The first minigame did not reach its results")
        run_frames(emu, 1200)
        assert has_overlay(emu, rom, 20), "The result did not become interactive"
        assert emu.is_running(), "Emulator stopped at the result"
        result_state = output.with_suffix(".dst")
        emu.savestate.save_file(str(result_state))
        emu.screenshot().save(output.with_name(output.name + "_result.png"))

        for name, key in (("a", Keys.KEY_A), ("b", Keys.KEY_B)):
            emu.savestate.load_file(str(result_state))
            emu.volume_set(0)
            if args.probe_button_flag:
                mask = emu.memory.unsigned.read_long(0x0203812C)
                emu.memory.write_long(0x0203812C, mask | 0x10000)
            press(emu, key, hold=8, after=360)
            assert has_overlay(emu, rom, 14), f"{name.upper()} did not close the score"
            press(emu, Keys.KEY_B, hold=8, after=360)
            assert has_overlay(emu, rom, 18), (
                f"B did not return to Game Select after {name.upper()}"
            )
            assert emu.is_running(), "Emulator stopped returning to Game Select"
            emu.screenshot().save(output.with_name(output.name + f"_{name}_games.png"))
            print(f"first_game_{name}_then_b=game_select frames={elapsed + 1200}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
