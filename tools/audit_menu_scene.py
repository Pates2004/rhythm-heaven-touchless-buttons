from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames
from test_game_select_progression import refresh_input_patch


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Capture a menu scene and dump its object pointers."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--update", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--start", type=lambda value: int(value, 0), default=0)
    parser.add_argument("--end", type=lambda value: int(value, 0), default=0x1400)
    parser.add_argument("--action", choices=("idle", "a", "b", "up", "down", "left", "right"), default="idle")
    parser.add_argument("--scene", type=lambda value: int(value, 0))
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    emu = DeSmuME()
    scenes: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        refresh_input_patch(emu, args.rom.resolve())
        emu.volume_set(0)
        def capture(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000 and scene not in scenes:
                scenes.append(scene)

        emu.memory.register_exec(args.update, capture)
        if args.scene is not None:
            scenes.append(args.scene)
        elif args.action == "idle":
            run_frames(emu, 16)
        else:
            key = {
                "a": Keys.KEY_A,
                "b": Keys.KEY_B,
                "up": Keys.KEY_UP,
                "down": Keys.KEY_DOWN,
                "left": Keys.KEY_LEFT,
                "right": Keys.KEY_RIGHT,
            }[args.action]
            press(emu, key, hold=8, after=8)
        print(f"overlays={identify_overlay(emu, args.rom.resolve())[:8]}")
        if not scenes:
            raise RuntimeError("Scene update was not called")

        scene = scenes[0]
        print(f"scene=0x{scene:08x}")
        if args.raw:
            for offset in range(args.start, args.end, 4):
                print(f"raw+0x{offset:03x}=0x{word(emu, scene + offset):08x}")
            return
        for offset in range(args.start, args.end, 4):
            pointer = word(emu, scene + offset)
            if not 0x02000000 <= pointer < 0x02400000:
                continue
            vtable = word(emu, pointer)
            if not 0x02000000 <= vtable < 0x02400000:
                continue
            values = " ".join(
                f"{word(emu, pointer + field):08x}" for field in range(0, 0xA0, 4)
            )
            print(
                f"scene+0x{offset:03x}=0x{pointer:08x} "
                f"vtable=0x{vtable:08x} object={values}"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
