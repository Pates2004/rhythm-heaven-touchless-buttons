from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


def safe_words(emu: DeSmuME, address: int, count: int = 6) -> tuple[int, ...]:
    if not 0x02000000 <= address <= 0x023FFFFC - count * 4:
        return ()
    return tuple(
        emu.memory.unsigned.read_long(address + index * 4)
        for index in range(count)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("states", nargs="+", type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    records: list[tuple] = []
    try:
        emu.open(str(rom))

        def capture(address: int, _size: int) -> None:
            if len(records) >= 16:
                return
            registers = emu.memory.register_arm9
            r0 = registers.r0 & 0xFFFFFFFF
            r4 = registers.r4 & 0xFFFFFFFF
            r6 = registers.r6 & 0xFFFFFFFF
            records.append(
                (
                    address,
                    r0,
                    r4,
                    r6,
                    registers.r14 & 0xFFFFFFFF,
                    safe_words(emu, r0),
                    safe_words(emu, r4),
                    safe_words(emu, r6),
                )
            )

        for address in (0x0200F838, 0x0200F860, 0x02038230):
            emu.memory.register_exec(address, capture)

        for state in args.states:
            for name, key in (("dpad", Keys.KEY_RIGHT), ("a", Keys.KEY_A)):
                emu.savestate.load_file(str(state.resolve()))
                run_frames(emu, 30)
                records.clear()
                press(emu, key, hold=8, after=12)
                print(f"state={state} key={name} records={len(records)}")
                for record in records:
                    print(record)
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
