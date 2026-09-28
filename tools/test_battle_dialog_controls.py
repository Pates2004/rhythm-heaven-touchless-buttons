from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify A and B both reach an active Barista dialog callback."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--from-game-select", action="store_true")
    parser.add_argument("--dialog-state", type=Path)
    args = parser.parse_args()
    emu = DeSmuME()
    scenes: list[int] = []
    game_scene = [0]
    activated: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scenes[:] = [emu.memory.register_arm9.r0 & 0xFFFFFFFF]

        def capture_dialog(_address: int, _size: int) -> None:
            activated.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

        emu.memory.register_exec(0x02287F58, capture_scene)
        emu.memory.register_exec(
            0x0228ACAC,
            lambda _address, _size: game_scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        emu.memory.register_exec(0x02286644, capture_dialog)

        for name, key in (("A", Keys.KEY_A), ("B", Keys.KEY_B)):
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            scenes.clear()
            activated.clear()
            if args.from_game_select:
                game_scene[0] = 0
                run_frames(emu, 4)
                assert game_scene[0], 'Game Select scene was not found'
                if emu.memory.unsigned.read_long(game_scene[0] + 0x118C):
                    press(emu, Keys.KEY_B, hold=8, after=240)
                    assert not emu.memory.unsigned.read_long(
                        game_scene[0] + 0x118C
                    ), 'Game description did not close'
                for _ in range(55):
                    if emu.memory.unsigned.read_long(0x0228F20C) == 25:
                        break
                    press(emu, Keys.KEY_RIGHT, hold=4, after=24)
                else:
                    raise AssertionError('Cafe was not reachable with the D-pad')
                press(emu, Keys.KEY_A, hold=8, after=360)
                assert 47 in {overlay_id for _, overlay_id in identify_overlay(emu, args.rom.resolve())}, (
                    "D-pad and A did not enter the Cafe"
                )
            run_frames(emu, 4)
            assert scenes, "Barista scene was not found"
            dialog = emu.memory.unsigned.read_long(scenes[0] + 0xC08)
            assert dialog and emu.memory.unsigned.read_long(dialog + 8), (
                "Dialog is not visible in the supplied state"
            )
            if args.dialog_state and name == "A":
                destination = args.dialog_state.resolve()
                destination.parent.mkdir(parents=True, exist_ok=True)
                emu.savestate.save_file(str(destination))
            before = emu.screenshot()
            press(emu, key, hold=8, after=180)
            assert dialog in activated, f"{name} did not reach the dialog callback"
            assert changed_pixels(before, emu.screenshot()) > 0, (
                f"{name} did not advance the dialog"
            )
            assert emu.is_running(), f"Emulator stopped after {name}"
            print(f"battle_dialog_{name.lower()}=ok item=0x{dialog:08x}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
