from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import press, run_frames
from test_game_select_progression import refresh_input_patch


OVERLAY_ID = 48
UPDATE_ADDRESS = 0x022884B0
SELECT_ADDRESS = 0x02288DDC
TOGGLE_ADDRESS = 0x0228876C
BACK_ADDRESS = 0x02288970
CURSOR_SOUND = 0x35
HOVER_ADDRESS = 0x02285FB8


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def refresh_update_hook(emu: DeSmuME, rom: Path) -> None:
    base, overlay = overlay_data(rom.read_bytes(), OVERLAY_ID)
    offset = UPDATE_ADDRESS - base
    emu.memory.write(
        UPDATE_ADDRESS,
        UPDATE_ADDRESS + 4,
        1,
        overlay[offset : offset + 4],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify button controls in the Listen to Music list."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument('--no-refresh', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes: list[int] = []
    sounds: list[int] = []
    calls: list[tuple[int, int, int]] = []
    hovers: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def load() -> int:
            emu.savestate.load_file(str(args.savestate.resolve()))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
                refresh_update_hook(emu, rom)
            emu.volume_set(0)
            scenes.clear()
            sounds.clear()
            calls.clear()
            hovers.clear()
            run_frames(emu, 6)
            if not scenes:
                raise RuntimeError("Listen to Music scene was not found")
            return scenes[0]

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_call(address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            calls.append(
                (
                    address,
                    registers.r1 & 0xFFFFFFFF,
                    registers.r2 & 0xFFFFFFFF,
                )
            )

        def capture_hover(_address: int, _size: int) -> None:
            hovers.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

        emu.memory.register_exec(UPDATE_ADDRESS, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        for address in (SELECT_ADDRESS, TOGGLE_ADDRESS, BACK_ADDRESS):
            emu.memory.register_exec(address, capture_call)
        emu.memory.register_exec(HOVER_ADDRESS, capture_hover)

        scene = load()
        count = word(emu, scene + 0xBB4)
        if count <= 2:
            raise AssertionError(f"Unexpected music count: {count}")

        sounds.clear()
        press(emu, Keys.KEY_DOWN, hold=8, after=30)
        if word(emu, scene + 0xD50) != 1 or CURSOR_SOUND not in sounds:
            raise AssertionError(
                f"Did not select Game Select: selected={word(emu, scene + 0xD50)} "
                f"sounds={sounds}"
            )

        updated = word(emu, scene + 0xD30)
        mixed = word(emu, scene + 0xD34)

        def advance_to(target: int) -> None:
            for _ in range(count + 3):
                hovers.clear()
                sounds.clear()
                press(emu, Keys.KEY_DOWN, hold=1, after=8)
                if target in hovers:
                    if CURSOR_SOUND not in sounds:
                        raise AssertionError(f"No cursor sound: {sounds}")
                    return
                if not emu.is_running():
                    raise AssertionError("Music list stopped during navigation")
            raise AssertionError(f"Music button 0x{target:08x} was not reachable")

        advance_to(updated)
        calls.clear()
        press(emu, Keys.KEY_A, hold=1, after=30)
        if not any(address == TOGGLE_ADDRESS and obj == updated for address, obj, _ in calls):
            raise AssertionError(f"A missed Updated: calls={calls}")

        scene = load()
        advance_to(mixed)
        calls.clear()
        press(emu, Keys.KEY_A, hold=1, after=30)
        if not any(address == TOGGLE_ADDRESS and obj == mixed for address, obj, _ in calls):
            raise AssertionError(f"A missed Mixed Up: calls={calls}")

        scene = load()
        selected = word(emu, scene + 0xD50)
        calls.clear()
        press(emu, Keys.KEY_A, hold=8, after=30)
        if not any(
            address == SELECT_ADDRESS and value == selected
            for address, value, _ in calls
        ):
            raise AssertionError(f"A did not activate the selected song: {calls}")

        scene = load()
        sounds.clear()
        for _ in range(count + 3):
            press(emu, Keys.KEY_DOWN, hold=1, after=8)
        assert CURSOR_SOUND in sounds, 'Music list did not move down'
        sounds.clear()
        press(emu, Keys.KEY_DOWN, hold=1, after=8)
        assert CURSOR_SOUND not in sounds, 'Sound past final music option'
        sounds.clear()
        for _ in range(count + 3):
            press(emu, Keys.KEY_UP, hold=1, after=8)
        assert CURSOR_SOUND in sounds, 'Music list did not move up'
        sounds.clear()
        press(emu, Keys.KEY_UP, hold=1, after=8)
        assert CURSOR_SOUND not in sounds, 'Sound before first music option'

        scene = load()
        back = word(emu, scene + 0xD08)
        calls.clear()
        press(emu, Keys.KEY_B, hold=8, after=30)
        if not any(
            address == BACK_ADDRESS and value == back
            for address, value, _ in calls
        ):
            raise AssertionError(f"B missed Back: calls={calls}")

        print(
            "music_list_controls=ok "
            f"scene=0x{scene:08x} count={count} "
            f"buttons=0x{updated:08x}/0x{mixed:08x}/0x{back:08x}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
