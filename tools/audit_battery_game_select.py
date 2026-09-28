from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C
GAME_SELECT_UPDATE = 0x0228ACAC
OVERLAY_BASE = 0x02287660
OVERLAY_END = 0x0228F200


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def half(emu: DeSmuME, address: int) -> int:
    return int.from_bytes(emu.memory.unsigned[address : address + 2], "little")


def wait_for_title(emu: DeSmuME) -> None:
    for _ in range(2400):
        emu.cycle(with_joystick=False)
        title = word(emu, TITLE_POINTER)
        if not 0x02000000 <= title < 0x02400000:
            title = TITLE
        if word(emu, title + 0xBB4) == 1 and word(emu, title + 0xC0C):
            return
    raise RuntimeError("Title prompt did not become ready")


def dump_scene_objects(emu: DeSmuME, scene: int) -> None:
    by_vtable: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for offset in range(0, 0x1200, 4):
        pointer = word(emu, scene + offset)
        if not 0x02000000 <= pointer < 0x02400000:
            continue
        vtable = word(emu, pointer)
        if OVERLAY_BASE <= vtable < OVERLAY_END:
            by_vtable[vtable].append((offset, pointer))

    for vtable, objects in sorted(by_vtable.items()):
        locations = " ".join(
            f"+0x{offset:03x}=0x{pointer:08x}" for offset, pointer in objects
        )
        print(
            f"vtable=0x{vtable:08x} count={len(objects)} "
            f"locations={locations}"
        )
        detailed = objects
        if len(objects) > 8:
            detailed = [objects[0], *(item for item in objects if item[0] >= 0xF00)]
        for offset, pointer in detailed:
            values = " ".join(
                f"{word(emu, pointer + field):08x}"
                for field in range(0, 0xB8, 4)
            )
            print(
                f"  scene+0x{offset:03x}=0x{pointer:08x} "
                f"object={values}"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--battery", type=Path)
    source.add_argument("--savestate", type=Path)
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

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        if args.savestate:
            emu.savestate.load_file(str(args.savestate.resolve()))
            refresh_helper(emu, rom, clear_cursor=False)
            refresh_input_patch(emu, rom)
            run_frames(emu, 4)
        else:
            battery = args.battery.resolve()
            if not emu.backup.import_file(str(battery)):
                raise RuntimeError(f"Could not import battery save: {battery}")
            emu.reset()
            emu.volume_set(0)
            wait_for_title(emu)
            run_frames(emu, 180)
            press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=360)
            emu.screenshot().save(output.with_name(output.name + "_save.png"))

            for attempt in range(3):
                press(emu, Keys.KEY_A, hold=8, after=600)
                overlays = identify_overlay(emu, rom)
                print(f"attempt={attempt + 1} overlays={overlays[:5]}")
                if scene[0]:
                    break
        if not scene[0]:
            emu.screenshot().save(output.with_name(output.name + "_stopped.png"))
            raise RuntimeError("Game Select was not reached from the imported save")

        run_frames(emu, 180)
        emu.screenshot().save(output.with_suffix(".png"))
        emu.savestate.save_file(str(output.with_suffix(".dst")))
        print(f"scene=0x{scene[0]:08x}")
        game_state = word(emu, 0x0228F204)
        print(
            f"game_state=0x{game_state:08x} "
            f"view_a6={half(emu, game_state + 0xA6)} "
            f"view_a8={half(emu, game_state + 0xA8)}"
        )
        dump_scene_objects(emu, scene[0])
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
