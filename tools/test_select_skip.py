from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


ACTION_MASK = 0x0203812C


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("select_skip"))
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    emu.open(str(rom))
    emu.volume_set(0)
    try:
        def load() -> None:
            emu.savestate.load_file(str(state))
            refresh_input_patch(emu, rom)
            emu.volume_set(0)
            run_frames(emu, 2)

        load()
        before = emu.screenshot()
        initial_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        select_result = emu.screenshot()

        load()
        touch(emu, 240, 33, hold=8, after=180)
        touch_result = emu.screenshot()

        before.save(output.with_name(output.name + "_before.png"))
        select_result.save(output.with_name(output.name + "_select.png"))
        touch_result.save(output.with_name(output.name + "_touch.png"))

        select_changed = changed_pixels(before, select_result)
        result_difference = changed_pixels(select_result, touch_result)
        final_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        print(
            f"select_changed={select_changed} "
            f"select_vs_touch_changed={result_difference} "
            f"mask=0x{initial_mask:08x}->0x{final_mask:08x} "
            f"running={emu.is_running()}"
        )

        assert select_changed > 0
        assert result_difference == 0
        assert final_mask == initial_mask
        assert emu.is_running()
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
