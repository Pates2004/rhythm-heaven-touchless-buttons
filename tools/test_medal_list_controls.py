from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import press, run_frames
from test_game_select_progression import refresh_input_patch


OVERLAY_ID = 50
UPDATE_ADDRESS = 0x022887F0
EVENT_ADDRESS = 0x02288C04
CURSOR_SOUND = 0x35


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def refresh_update_hook(emu: DeSmuME, rom: Path) -> None:
    base, overlay = overlay_data(rom.read_bytes(), OVERLAY_ID)
    offset = UPDATE_ADDRESS - base
    emu.memory.write(UPDATE_ADDRESS, UPDATE_ADDRESS + 4, 1, overlay[offset : offset + 4])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify all four Medal Corner list variants."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestates", type=Path, nargs="+")
    parser.add_argument('--no-refresh', action='store_true')
    args = parser.parse_args()
    if len(args.savestates) > 4:
        parser.error("Medal Corner has only four list variants")

    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes: list[int] = []
    sounds: list[int] = []
    callbacks: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_event(_address: int, _size: int) -> None:
            callbacks.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(UPDATE_ADDRESS, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(EVENT_ADDRESS, capture_event)

        for mode, savestate in enumerate(args.savestates):
            def load() -> int:
                emu.savestate.load_file(str(savestate.resolve()))
                if not args.no_refresh:
                    refresh_input_patch(emu, rom)
                    refresh_update_hook(emu, rom)
                emu.volume_set(0)
                scenes.clear()
                sounds.clear()
                callbacks.clear()
                run_frames(emu, 6)
                if not scenes:
                    raise RuntimeError(f"Medal list scene {mode} was not found")
                return scenes[0]

            scene = load()
            config = word(emu, scene + 0xBB4)
            count = word(emu, config)
            records = word(emu, config + 4)
            available = [
                index
                for index in range(count)
                if word(emu, records + index * 0x18 + 0x10)
            ]
            selected = word(emu, scene + 0xD2C)
            if selected != available[0]:
                raise AssertionError(
                    f"Mode {mode} selected {selected}, expected {available[0]}"
                )

            sounds.clear()
            press(emu, Keys.KEY_DOWN, hold=8, after=40)
            selected = word(emu, scene + 0xD2C)
            expected = available[1] if len(available) > 1 else available[0]
            if selected != expected or CURSOR_SOUND not in sounds:
                raise AssertionError(
                    f"Mode {mode} navigation failed: {selected}/{sounds}"
                )

            enter = word(emu, scene + 0xCAC)
            enter_enabled = word(emu, enter + 8)
            callbacks.clear()
            press(emu, Keys.KEY_A, hold=8, after=40)
            if enter not in callbacks:
                raise AssertionError(
                    f"Mode {mode} A missed Enter: enabled={enter_enabled} "
                    f"callbacks={callbacks}"
                )

            scene = load()
            back = word(emu, scene + 0xCB0)
            callbacks.clear()
            press(emu, Keys.KEY_B, hold=8, after=40)
            if back not in callbacks:
                raise AssertionError(
                    f"Mode {mode} B missed Back: {callbacks}"
                )

            print(
                f"medal_list_mode={mode} count={count} "
                f"available={available} controls=ok"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
