from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME


TITLE = 0x022C1878
FIELDS = {
    "state": TITLE + 0xBB4,
    "button": TITLE + 0xC0C,
    "held": TITLE + 0xC10,
    "timer": TITLE + 0xC14,
    "done": TITLE + 0xC3C,
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--frames", type=int, default=800)
    args = parser.parse_args()

    emu = DeSmuME()
    frame = [0]
    events: list[tuple[int, str, int, int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def make_callback(name: str, field_address: int):
            def callback(address: int, size: int) -> None:
                if len(events) >= 500:
                    return
                events.append(
                    (
                        frame[0],
                        name,
                        address,
                        size,
                        emu.memory.get_next_instruction(),
                    )
                )

            emu.memory.register_write(field_address, callback, size=4)

        for name, address in FIELDS.items():
            make_callback(name, address)

        for current_frame in range(args.frames):
            frame[0] = current_frame
            emu.cycle(with_joystick=False)

        for event in events:
            print(
                f"frame={event[0]:4d} field={event[1]:6s} "
                f"address=0x{event[2]:08x} size={event[3]} pc=0x{event[4]:08x}"
            )
        print(
            "final "
            + " ".join(
                f"{name}=0x{emu.memory.unsigned.read_long(address):08x}"
                for name, address in FIELDS.items()
            )
        )
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
