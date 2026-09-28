from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


MASK = 0x0203812C
PAUSE_POINTER = 0x02297BF4
EVENT_DISPATCH = 0x02006418
HEARTBEAT = 0x02053184
PAUSE_HELPER = 0x02297AF0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--key", choices=("none", "a", "x", "select", "start"), default="a")
    args = parser.parse_args()
    emu = DeSmuME()
    counts = {HEARTBEAT: 0, PAUSE_HELPER: 0}
    events: list[tuple[int, int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        mem = emu.memory.unsigned

        def count(address: int, _size: int) -> None:
            counts[address] += 1

        def event(_address: int, _size: int) -> None:
            stack = emu.memory.register_arm9.r13 & 0xFFFFFFFF
            sample = (mem.read_short(stack), mem.read_short(stack + 2), mem.read_short(stack + 4))
            if sample[2] and sample not in events:
                events.append(sample)

        for address in counts:
            emu.memory.register_exec(address, count)
        emu.memory.register_exec(EVENT_DISPATCH, event)

        def snapshot() -> tuple[int, int, int, int, int]:
            pointer = mem.read_long(PAUSE_POINTER)
            return (
                mem.read_long(MASK), pointer, mem.read_long(pointer) if pointer else 0,
                mem.read_long(pointer + 0x38) if pointer else 0,
                mem.read_long(0x022ABBD0),
            )

        print(f"before={snapshot()}", flush=True)
        key = {"a": Keys.KEY_A, "x": Keys.KEY_X, "select": Keys.KEY_SELECT, "start": Keys.KEY_START}.get(args.key)
        if key is not None:
            press(emu, key, hold=8, after=180)
        else:
            run_frames(emu, 188)
        print(f"after={snapshot()} counts={counts} events={events[:15]}", flush=True)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
