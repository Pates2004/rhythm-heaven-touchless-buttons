from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames, touch
from test_game_select_progression import refresh_input_patch


SYMBOL_RE = re.compile(r"func_ov\d+_([0-9a-fA-F]{8}).*size=(0x[0-9a-fA-F]+)")


def read_functions(path: Path) -> list[tuple[int, int]]:
    functions = []
    for line in path.read_text().splitlines():
        match = SYMBOL_RE.search(line)
        if match:
            functions.append((int(match.group(1), 16), int(match.group(2), 16)))
    return functions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--touch-x", type=int, default=64)
    parser.add_argument("--touch-y", type=int, default=96)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--symbols",
        type=Path,
        default=Path(
            "research/rhgold/config/YLZE01/arm9/overlays/ov018/symbols.txt"
        ),
    )
    args = parser.parse_args()
    if args.output:
        args.output.resolve().parent.mkdir(parents=True, exist_ok=True)

    functions = read_functions(args.symbols)
    for target in (0x02287CF4, 0x02287DB4):
        if all(address != target for address, _ in functions):
            functions.append((target, 4))
    emu = DeSmuME()
    counts: Counter[int] = Counter()
    first_args: dict[int, tuple[int, ...]] = {}
    target_args: dict[int, list[tuple[int, ...]]] = {}
    enabled = [False]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture(address: int, _size: int) -> None:
            if not enabled[0]:
                return
            counts[address] += 1
            if address not in first_args:
                registers = emu.memory.register_arm9
                first_args[address] = tuple(
                    getattr(registers, f"r{index}") & 0xFFFFFFFF
                    for index in range(4)
                )
            if address in (
                0x02287B00,
                0x02287CF4,
                0x02287D14,
                0x02287DB4,
                0x02287E60,
            ):
                values = target_args.setdefault(address, [])
                if len(values) < 16:
                    registers = emu.memory.register_arm9
                    values.append(
                        tuple(
                            getattr(registers, f"r{index}") & 0xFFFFFFFF
                            for index in range(4)
                        )
                    )

        results: dict[
            str,
            tuple[
                Counter[int],
                dict[int, tuple[int, ...]],
                dict[int, list[tuple[int, ...]]],
            ],
        ] = {}
        for name, action in (
            ("idle", lambda: run_frames(emu, 68)),
            ("a", lambda: press(emu, Keys.KEY_A, hold=8, after=60)),
            ("dpad", lambda: press(emu, Keys.KEY_RIGHT, hold=8, after=60)),
            (
                "touch",
                lambda: touch(
                    emu, args.touch_x, args.touch_y, hold=8, after=60
                ),
            ),
        ):
            emu.savestate.load_file(str(args.savestate.resolve()))
            refresh_input_patch(emu, args.rom.resolve())
            emu.volume_set(0)
            # Savestate loading clears execution breakpoints in DeSmuME.
            for address, _ in functions:
                emu.memory.register_exec(address, capture)
            run_frames(emu, 2)
            counts.clear()
            first_args.clear()
            target_args.clear()
            enabled[0] = True
            action()
            enabled[0] = False
            if args.output:
                emu.screenshot().save(
                    args.output.with_name(f"{args.output.name}_{name}.png")
                )
            results[name] = (
                counts.copy(),
                first_args.copy(),
                {address: values.copy() for address, values in target_args.items()},
            )

        idle_counts = results["idle"][0]
        idle_args = results["idle"][1]
        print("idle_frame_candidates")
        for address, count in sorted(idle_counts.items()):
            if 60 <= count <= 75:
                print(
                    f"0x{address:08x} count={count} "
                    f"args={idle_args.get(address)}"
                )
        for name in ("a", "dpad", "touch"):
            action_counts, action_args, action_sequences = results[name]
            print(f"action={name}")
            for address in (
                0x02287B00,
                0x02287CF4,
                0x02287D14,
                0x02287DB4,
                0x02287E60,
                0x02288240,
                0x02288264,
            ):
                if action_counts[address]:
                    print(
                        f"target=0x{address:08x} count={action_counts[address]} "
                        f"args={action_args.get(address)} "
                        f"sequence={action_sequences.get(address)}"
                    )
            addresses = sorted(set(idle_counts) | set(action_counts))
            for address in addresses:
                delta = action_counts[address] - idle_counts[address]
                if delta:
                    size = dict(functions)[address]
                    print(
                        f"0x{address:08x} size=0x{size:x} "
                        f"idle={idle_counts[address]} action={action_counts[address]} "
                        f"delta={delta:+d} args={action_args.get(address)}"
                    )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
