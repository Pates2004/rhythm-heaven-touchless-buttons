from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("game_state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scene = [0]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.game_state.resolve()))
        emu.reset()

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(0x02288290, capture_scene)
        run_frames(emu, 900)
        press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=360)
        assert 0x02000000 <= scene[0] < 0x02400000, "Save menu did not open"
        mem = emu.memory.unsigned

        def describe() -> tuple[int, int, int, tuple[tuple[int, int], ...]]:
            return (
                mem.read_long(scene[0] + 0xBB4),
                mem.read_long(scene[0] + 0xC60),
                mem.read_long(scene[0] + 0xC84),
                tuple(
                    (mem.read_long(scene[0] + 0xBF4 + offset), mem.read_long(scene[0] + 0xC00 + offset))
                    for offset in (0, 4, 8)
                ),
            )

        print(f"after_reset={describe()} overlays={identify_overlay(emu, rom)[:3]}")
        emu.screenshot().save(output.with_name(output.name + "_slots.png"))
        emu.savestate.save_file(str(output.with_name(output.name + "_slots.dst")))
        press(emu, Keys.KEY_A, hold=8, after=300)
        print(f"after_A={describe()} overlays={identify_overlay(emu, rom)[:3]}")
        emu.screenshot().save(output.with_name(output.name + "_selected.png"))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
