from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME


WATCH_ADDRESS = 0x02053B80


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--frames", type=int, default=3600)
    args = parser.parse_args()

    emu = DeSmuME()
    records: list[tuple[int, ...]] = []
    try:
        def capture(address: int, size: int) -> None:
            if len(records) >= 64:
                return
            registers = emu.memory.register_arm9
            pc = registers.r15 & 0xFFFFFFFF
            value = emu.memory.unsigned.read_long(address & ~3)
            if pc in (0x00000008, 0x020008D0) or value == 0:
                return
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
                    pc,
                    value,
                )
            )

        emu.memory.register_write(WATCH_ADDRESS, capture, size=0x300)
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        for _ in range(args.frames):
            emu.cycle(with_joystick=False)
            if len(records) >= 64:
                break
        print(f"records={len(records)} running={emu.is_running()}")
        for record in records:
            print(tuple(hex(value) for value in record))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
