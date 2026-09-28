from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        readings = []
        for state in (args.before, args.after):
            emu.savestate.load_file(str(state.resolve()))
            mem = emu.memory.unsigned
            pointer = mem.read_long(0x02297BF4)
            words = tuple(mem.read_long(pointer + offset) for offset in range(0, 0x160, 4))
            children = {
                offset: tuple(mem.read_long(value + field) for field in range(0, 0x80, 4))
                for offset, value in enumerate(words)
                if 0x02000000 <= value < 0x02400000
            }
            readings.append((pointer, words, children))

        (before_ptr, before, before_children), (after_ptr, after, after_children) = readings
        print(f"pause_pointer=0x{before_ptr:08x}->0x{after_ptr:08x}")
        for offset, (left, right) in enumerate(zip(before, after)):
            if left != right:
                print(f"+0x{offset * 4:03x}: 0x{left:08x}->0x{right:08x}")
        for index in before_children.keys() & after_children.keys():
            for field, (left, right) in enumerate(zip(before_children[index], after_children[index])):
                if left != right:
                    print(f"child+0x{index * 4:03x}+0x{field * 4:02x}: 0x{left:08x}->0x{right:08x}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
