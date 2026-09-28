from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import changed_pixels, identify_overlay, press, run_frames
from test_game_select_progression import refresh_input_patch


OVERLAY_ID = 48
UPDATE_ADDRESS = 0x022884B0
EVENT_ADDRESS = 0x02288970
RENDER_ADDRESS = 0x0228937C


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the Read Something menu.")
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--scrolled-state", type=Path)
    parser.add_argument("--detail-state", type=Path)
    parser.add_argument('--no-refresh', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    base, overlay = overlay_data(rom.read_bytes(), OVERLAY_ID)
    offset = UPDATE_ADDRESS - base
    emu = DeSmuME()
    scenes: list[int] = []
    events: list[int] = []
    renders: list[int] = []
    sounds: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]

        def capture_event(_address: int, _size: int) -> None:
            events.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_render(_address: int, _size: int) -> None:
            renders.append(emu.memory.register_arm9.r2 & 0xFFFFFFFF)

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(UPDATE_ADDRESS, capture_scene)
        emu.memory.register_exec(EVENT_ADDRESS, capture_event)
        emu.memory.register_exec(RENDER_ADDRESS, capture_render)
        emu.memory.register_exec(0x0200C320, capture_sound)

        def load() -> int:
            emu.savestate.load_file(str(args.savestate.resolve()))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
                emu.memory.write(
                    UPDATE_ADDRESS,
                    UPDATE_ADDRESS + 4,
                    1,
                    overlay[offset : offset + 4],
                )
            emu.volume_set(0)
            scenes.clear()
            events.clear()
            renders.clear()
            sounds.clear()
            run_frames(emu, 6)
            if not scenes:
                raise RuntimeError("Read Something scene was not found")
            return scenes[0]

        scene = load()
        count = word(emu, scene + 0xBB4)
        if count != 32 or word(emu, scene + 4) != 0:
            raise AssertionError(f"Unexpected reading menu: count={count}")

        press(emu, Keys.KEY_DOWN, hold=8, after=36)
        if word(emu, scene + 0xBC0) != 0 or renders:
            raise AssertionError(f"Reading cursor did not move: {renders}")
        if 0x35 not in sounds:
            raise AssertionError("Reading navigation has no audio feedback")
        if args.scrolled_state:
            destination = args.scrolled_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))
        events.clear()
        selected_item = word(emu, scene + 0xD18)
        enabled = word(emu, selected_item + 8)
        if not enabled:
            raise AssertionError("Selected reading row remains disabled")
        detail_before = emu.screenshot()
        press(emu, Keys.KEY_A, hold=8, after=180)
        if selected_item not in events or changed_pixels(detail_before, emu.screenshot()) == 0:
            raise AssertionError(
                f"A did not open the selected text: "
                f"item=0x{selected_item:08x} events={[hex(event) for event in events]} "
                f"index={word(emu, scene + 0xD50)} "
                f"mode={word(emu, scene + 4)} transition={word(emu, scene + 0xD4C)} "
                f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
            )

        if not any(overlay_id == 49 for _, overlay_id in identify_overlay(emu, rom)[:3]):
            raise AssertionError('A did not open the reading detail overlay')
        if args.detail_state:
            destination = args.detail_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))

        scene = load()
        back = word(emu, scene + 0xD08)
        press(emu, Keys.KEY_B, hold=8, after=180)
        if back not in events:
            raise AssertionError(f"B did not activate the original Back: {events}")

        if not any(overlay_id == 47 for _, overlay_id in identify_overlay(emu, rom)[:3]):
            raise AssertionError('B did not return to Cafe')

        print(
            f"reading_list_controls=ok scene=0x{scene:08x} "
            f"count={count} item=0x{selected_item:08x} back=0x{back:08x}"
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
