from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re

from desmume.emulator import DeSmuME
from desmume.controls import Keys

from test_button_flow import run_frames


SYMBOL_RE = re.compile(r"^(\S+).*kind:function\(arm,size=(0x[0-9a-fA-F]+)\).*addr:(0x[0-9a-fA-F]+)")


def functions(path: Path) -> list[tuple[str, int, int]]:
    result = []
    for line in path.read_text().splitlines():
        match = SYMBOL_RE.match(line)
        if match:
            result.append((match.group(1), int(match.group(3), 16), int(match.group(2), 16)))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--touch-x", type=int)
    parser.add_argument("--touch-y", type=int)
    parser.add_argument("--key", choices=("a", "b"))
    parser.add_argument(
        "--symbols",
        type=Path,
        default=Path("research/rhgold/config/YLZE01/arm9/symbols.txt"),
    )
    args = parser.parse_args()

    funcs = functions(args.symbols)
    names = {address: name for name, address, _ in funcs}
    counts: Counter[int] = Counter()
    first_args: dict[int, tuple[int, int, int, int]] = {}
    enabled = [False]
    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))

        def capture(address: int, _size: int) -> None:
            if not enabled[0]:
                return
            counts[address] += 1
            if address not in first_args:
                regs = emu.memory.register_arm9
                first_args[address] = tuple(
                    getattr(regs, f"r{index}") & 0xFFFFFFFF for index in range(4)
                )

        for _, address, _ in funcs:
            emu.memory.register_exec(address, capture)

        results = {}
        for mode in ("idle", "touch"):
            emu.savestate.load_file(str(args.savestate.resolve()))
            run_frames(emu, 2)
            counts.clear()
            first_args.clear()
            enabled[0] = True
            if mode == "touch" and args.key:
                key = Keys.KEY_A if args.key == "a" else Keys.KEY_B
                emu.input.keypad_add_key(key)
                run_frames(emu, 4)
                emu.input.keypad_rm_key(key)
                run_frames(emu, 8)
            elif mode == "touch":
                if args.touch_x is None or args.touch_y is None:
                    parser.error("touch coordinates or --key are required")
                emu.input.touch_set_pos(args.touch_x, args.touch_y)
                run_frames(emu, 4)
                emu.input.touch_release()
                run_frames(emu, 8)
            else:
                run_frames(emu, 12)
            enabled[0] = False
            results[mode] = (counts.copy(), first_args.copy())

        idle = results["idle"][0]
        action, action_args = results["touch"]
        for address, count in sorted(action.items()):
            delta = count - idle[address]
            if delta > 0 and count <= 16:
                print(
                    f"0x{address:08x} {names[address]} idle={idle[address]} "
                    f"touch={count} args={action_args[address]}"
                )
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
