from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from test_button_flow import flick_touch, identify_overlay, run_frames
from test_game_select_progression import refresh_input_patch


PRACTICE_UPDATE = 0x02288530
PRACTICE_SIGNAL = 0x02280C74


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    directions = (
        ("right", 192, 96),
        ("left", 64, 96),
        ("down", 128, 160),
        ("up", 128, 32),
        ("up_right", 192, 32),
        ("up_left", 64, 32),
        ("down_right", 192, 160),
        ("down_left", 64, 160),
    )

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        for name, end_x, end_y in directions:
            emu.savestate.load_file(str(state))
            refresh_input_patch(emu, rom)
            emu.volume_set(0)
            scene = [0]
            signals: list[tuple[int, int]] = []

            def capture_scene(_address: int, _size: int) -> None:
                scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

            def capture_signal(_address: int, _size: int) -> None:
                regs = emu.memory.register_arm9
                signals.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

            emu.memory.register_exec(PRACTICE_UPDATE, capture_scene)
            emu.memory.register_exec(PRACTICE_SIGNAL, capture_signal)
            run_frames(emu, 2)
            emu.input.touch_set_pos(128, 96)
            run_frames(emu, 2)
            emu.input.touch_set_pos(end_x, end_y)
            run_frames(emu, 2)
            emu.input.touch_release()
            run_frames(emu, 1200)
            emu.screenshot().save(
                output.with_name(output.name + f"_{name}.png")
            )
            fields = ()
            if scene[0]:
                fields = tuple(
                    emu.memory.unsigned.read_long(scene[0] + offset)
                    for offset in (0xBB4, 0xBC8, 0xBCC, 0xBD0, 0xBDC)
                )
            print(
                f"{name}: scene=0x{scene[0]:08x} fields={fields} "
                f"signals={signals[-8:]} overlays={identify_overlay(emu, rom)[:3]}"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
