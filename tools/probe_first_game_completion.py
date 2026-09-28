from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Follow the first minigame after skipping its tutorial without touch."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("tutorial_state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=14400)
    parser.add_argument("--period", type=int, default=1200)
    args = parser.parse_args()
    if args.frames <= 0 or args.period <= 0:
        parser.error("frames and period must be positive")

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.tutorial_state.resolve()))
        run_frames(emu, 4)
        assert 4 in {overlay for _, overlay in identify_overlay(emu, rom)}, (
            "The supplied state is not the first minigame"
        )
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        emu.screenshot().save(output.with_name(output.name + "_00000.png"))
        print("tutorial_skipped=ok", flush=True)
        elapsed = 0
        while elapsed < args.frames:
            step = min(args.period, args.frames - elapsed)
            run_frames(emu, step)
            elapsed += step
            overlays = identify_overlay(emu, rom)[:3]
            emu.screenshot().save(
                output.with_name(output.name + f"_{elapsed:05d}.png")
            )
            print(
                f"frames={elapsed} overlays={overlays} running={emu.is_running()}",
                flush=True,
            )
            assert emu.is_running(), f"Emulator stopped after {elapsed} frames"
        emu.savestate.save_file(str(output.with_suffix(".dst")))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
