from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


GAME_SELECT_UPDATE = 0x0228ACAC


def overlay_ids(emu: DeSmuME, rom: Path) -> set[int]:
    return {overlay_id for _, overlay_id in identify_overlay(emu, rom)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--touch-skip", action="store_true")
    parser.add_argument("--touch-x", type=int, default=220)
    parser.add_argument("--touch-y", type=int, default=150)
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    game_select_scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        refresh_input_patch(emu, rom)

        def capture_scene(_address: int, _size: int) -> None:
            game_select_scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        run_frames(emu, 4)

        for step in range(1, args.steps + 1):
            ids = overlay_ids(emu, rom)
            key = Keys.KEY_SELECT if 15 in ids else Keys.KEY_A
            if 15 in ids and args.touch_skip:
                key_name = "TOUCH"
                touch(
                    emu,
                    args.touch_x,
                    args.touch_y,
                    hold=8,
                    after=360,
                )
            else:
                key_name = "SELECT" if key == Keys.KEY_SELECT else "A"
                press(emu, key, hold=8, after=360)
            overlays = identify_overlay(emu, rom)[:5]
            print(
                f"step={step:02d} key={key_name} overlays={overlays} "
                f"scene=0x{game_select_scene[0]:08x}"
            )
            emu.screenshot().save(
                output.with_name(f"{output.name}_{step:02d}_{key_name}.png")
            )
            if game_select_scene[0]:
                run_frames(emu, 180)
                state = output.with_suffix(".dst")
                emu.savestate.save_file(str(state))
                print(f"game_select_state={state}")
                return

        raise RuntimeError("Game Select was not reached")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
