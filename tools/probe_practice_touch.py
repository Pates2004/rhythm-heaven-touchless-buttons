from __future__ import annotations

import argparse
from pathlib import Path

from PIL import ImageChops
from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME


EVENT_HANDLERS = (0x02287C04, 0x02288548, 0x02288714)
CORE_HANDLERS = (
    0x02006200,
    0x02006418,
    0x020066E4,
    0x02006794,
    0x02006AFC,
    0x02038064,
    0x020380C0,
    0x02038140,
    0x02053148,
)
ARM9_ROM_OFFSET = 0x4000
ARM9_RAM_BASE = 0x02000000
PRACTICE_SCENE = 0x022AAF68


def run_frames(emu: DeSmuME, count: int) -> None:
    for _ in range(count):
        emu.cycle(with_joystick=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--step", type=int, default=16)
    parser.add_argument("--point", type=int, nargs=2, metavar=("X", "Y"))
    parser.add_argument("--button", choices=("a", "b", "ab"))
    parser.add_argument(
        "--flick", type=int, nargs=4, metavar=("X1", "Y1", "X2", "Y2")
    )
    parser.add_argument("--restore-touchless-input", type=Path)
    parser.add_argument("--after", type=int, default=240)
    parser.add_argument("--hold", type=int, default=8)
    args = parser.parse_args()

    emu = DeSmuME()
    events: list[tuple[int, int, tuple[int, ...]]] = []
    try:
        emu.open(str(args.rom.resolve()))

        def trace_event(address: int, _size: int) -> None:
            if len(events) >= 20:
                return
            registers = emu.memory.register_arm9
            if address == 0x02006200:
                stack = registers.r13 & 0xFFFFFFFF
                values = (
                    registers.r1 & 0xFFFFFFFF,
                    registers.r2 & 0xFFFFFFFF,
                    registers.r3 & 0xFFFFFFFF,
                    emu.memory.unsigned.read_long(stack),
                    emu.memory.unsigned.read_long(stack + 4),
                )
                events.append((address, registers.r0 & 0xFFFFFFFF, values))
                return
            if address == 0x02006418:
                pointer = registers.r6 & 0xFFFFFFFF
                values = tuple(
                    emu.memory.unsigned.read_long(pointer + offset)
                    for offset in range(0, 0x50, 4)
                )
                events.append((address, pointer, values))
                return
            pointer = registers.r1 & 0xFFFFFFFF
            if 0x02000000 <= pointer < 0x02400000:
                values = tuple(
                    emu.memory.unsigned.read_long(pointer + offset)
                    for offset in range(0, 0x18, 4)
                )
            else:
                values = ()
            events.append((address, registers.r0 & 0xFFFFFFFF, values))

        for address in EVENT_HANDLERS + CORE_HANDLERS:
            emu.memory.register_exec(address, trace_event)

        state = str(args.savestate.resolve())
        if args.point or args.button or args.flick:
            emu.savestate.load_file(state)
            run_frames(emu, 10 + args.after)
            baseline = emu.screenshot()
            baseline_scene = emu.memory.unsigned[
                PRACTICE_SCENE : PRACTICE_SCENE + 0xC00
            ]

            emu.savestate.load_file(state)
            run_frames(emu, 2)
            if args.restore_touchless_input:
                touchless = args.restore_touchless_input.read_bytes()
                for start, end in (
                    (0x02005EA0, 0x02005EA4),
                    (0x0200643C, 0x02006440),
                    (0x020380C0, 0x02038284),
                    (0x02053148, 0x02053154),
                ):
                    offset = ARM9_ROM_OFFSET + start - ARM9_RAM_BASE
                    emu.memory.unsigned[start:end:1] = touchless[
                        offset : offset + end - start
                    ]
            before = emu.screenshot()
            events.clear()
            if args.point:
                x, y = args.point
                emu.input.touch_set_pos(x, y)
            elif args.flick:
                x, y, end_x, end_y = args.flick
                emu.input.touch_set_pos(x, y)
            else:
                x = y = -1
                key = Keys.KEY_A if args.button in ("a", "ab") else Keys.KEY_B
                key_mask = keymask(key)
                emu.input.keypad_update(key_mask)
            run_frames(emu, args.hold)
            if args.flick:
                emu.input.touch_set_pos(end_x, end_y)
                run_frames(emu, 2)
            elif args.button == "ab":
                key_mask = keymask(Keys.KEY_A) | keymask(Keys.KEY_B)
                emu.input.keypad_update(key_mask)
                run_frames(emu, 8)
            high_touch = tuple(
                emu.memory.unsigned.read_short(0x0205358C + offset)
                for offset in (0, 2, 4, 6)
            )
            held = emu.screenshot()
            held.save(
                args.savestate.with_name(
                    args.savestate.stem
                    + (
                        f"_point_{x}_{y}_held.png"
                        if args.point or args.flick
                        else f"_{args.button}_held.png"
                    )
                )
            )
            if args.point or args.flick:
                emu.input.touch_release()
            else:
                emu.input.keypad_rm_key(key_mask)
            run_frames(emu, args.after)
            after = emu.screenshot()
            difference = ImageChops.difference(
                baseline.convert("RGB"), after.convert("RGB")
            )
            changed = sum(
                pixel != (0, 0, 0) for pixel in difference.getdata()
            )
            scene = next(
                (r0 for address, r0, _ in events if address == 0x02288548),
                PRACTICE_SCENE,
            )
            fields = tuple(
                emu.memory.unsigned.read_long(scene + offset)
                for offset in range(0xB98, 0xBE0, 4)
            )
            scene_data = emu.memory.unsigned[
                PRACTICE_SCENE : PRACTICE_SCENE + 0xC00
            ]
            scene_changes = sum(
                old != new for old, new in zip(baseline_scene, scene_data)
            )
            after.save(
                args.savestate.with_name(
                    args.savestate.stem
                    + (
                        f"_point_{x}_{y}.png"
                        if args.point or args.flick
                        else f"_{args.button}.png"
                    )
                )
            )
            print(
                f"input={args.point or args.flick or args.button} changed={changed} "
                f"high_touch={high_touch} "
                f"scene=0x{scene:08x} scene_changes={scene_changes} "
                f"fields={fields} events={events}"
            )
            return

        tested = 0
        for y in range(args.step // 2, 192, args.step):
            for x in range(args.step // 2, 256, args.step):
                emu.savestate.load_file(state)
                run_frames(emu, 2)
                events.clear()
                emu.input.touch_set_pos(x, y)
                run_frames(emu, 8)
                high_touch = tuple(
                    emu.memory.unsigned.read_short(0x0205358C + offset)
                    for offset in (0, 2, 4, 6)
                )
                emu.input.touch_release()
                run_frames(emu, 12)
                tested += 1
                if events:
                    print(
                        f"hit=({x},{y}) high_touch={high_touch} "
                        f"events={events} tested={tested}"
                    )
                    emu.screenshot().save(
                        args.savestate.with_name(
                            args.savestate.stem + f"_hit_{x}_{y}.png"
                        )
                    )
                    return

        print(f"hit=None tested={tested} running={emu.is_running()}")
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
