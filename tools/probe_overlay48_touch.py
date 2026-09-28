from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, run_frames, touch


UPDATE_ADDRESS = 0x022884B0
EVENT_ADDRESS = 0x02288970


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(description="Find live touch targets in overlay 48.")
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scene_address = [0]
    events: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene_address[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_event(_address: int, _size: int) -> None:
            events.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(UPDATE_ADDRESS, capture_scene)
        emu.memory.register_exec(EVENT_ADDRESS, capture_event)

        for y in range(16, 184, 16):
            for x in range(16, 248, 16):
                emu.savestate.load_file(str(args.savestate.resolve()))
                emu.volume_set(0)
                run_frames(emu, 4)
                scene = scene_address[0]
                if not 0x02000000 <= scene < 0x02400000:
                    raise RuntimeError("Overlay 48 update did not run")
                events.clear()
                before = emu.screenshot()
                touch(emu, x, y, hold=6, after=140)
                if events:
                    new_image = emu.screenshot()
                    difference = changed_pixels(before, new_image)
                    print(
                        f"touch=({x},{y}) "
                        f"objects={[hex(event) for event in events]} "
                        f"mode={word(emu, scene + 4)} "
                        f"index={word(emu, scene + 0xD50)} "
                        f"transition={word(emu, scene + 0xD4C)} "
                        f"pixels={difference}"
                    )
                    if difference:
                        new_image.save(
                            output.with_name(f"{output.name}_{x}_{y}.png")
                        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
