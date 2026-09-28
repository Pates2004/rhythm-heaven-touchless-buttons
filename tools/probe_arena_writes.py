from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--frames", type=int, default=1200)
    args = parser.parse_args()

    emu = DeSmuME()
    records: list[tuple[int, ...]] = []
    try:
        def capture(address: int, size: int) -> None:
            if len(records) >= 64:
                return
            registers = emu.memory.register_arm9
            records.append(
                (
                    address,
                    size,
                    registers.r0 & 0xFFFFFFFF,
                    registers.r1 & 0xFFFFFFFF,
                    registers.r2 & 0xFFFFFFFF,
                    registers.r3 & 0xFFFFFFFF,
                    registers.r13 & 0xFFFFFFFF,
                    registers.r14 & 0xFFFFFFFF,
                    registers.r15 & 0xFFFFFFFF,
                    emu.memory.unsigned.read_long(address & ~3),
                )
            )

        emu.memory.register_write(0x027FFDA0, capture, size=4)
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        previous_arena = emu.memory.unsigned.read_long(0x027FFDA0)
        transitions: list[tuple[int, int, int]] = []
        for _ in range(args.frames):
            emu.cycle(with_joystick=False)
            arena = emu.memory.unsigned.read_long(0x027FFDA0)
            if arena != previous_arena:
                transitions.append(
                    (
                        previous_arena,
                        arena,
                        emu.memory.register_arm9.r15 & 0xFFFFFFFF,
                    )
                )
                previous_arena = arena
        print(f"records={len(records)} running={emu.is_running()}")
        print(
            "transitions="
            + repr([tuple(hex(value) for value in item) for item in transitions])
        )
        for record in records:
            print(tuple(hex(value) for value in record))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
