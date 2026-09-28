from __future__ import annotations

import argparse
from pathlib import Path

from PIL import ImageChops
from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from test_game_select_progression import refresh_input_patch


EVENT_HANDLERS = (0x02287C04, 0x02288548, 0x02288714)
PRACTICE_SIGNAL = 0x02280C74
HELD_TOUCH_HELPER = 0x02297690
BUTTON_TOUCH_EVENT = 0x02297698
BUTTON_TOUCH_EMIT_DONE = 0x022977D8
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
    HELD_TOUCH_HELPER,
    BUTTON_TOUCH_EVENT,
    BUTTON_TOUCH_EMIT_DONE,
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
    parser.add_argument("--button", choices=("a", "b", "x", "y", "ab"))
    parser.add_argument(
        "--flick", type=int, nargs=4, metavar=("X1", "Y1", "X2", "Y2")
    )
    parser.add_argument("--restore-touchless-input", type=Path)
    parser.add_argument("--after", type=int, default=240)
    parser.add_argument("--hold", type=int, default=8)
    args = parser.parse_args()

    emu = DeSmuME()
    events: list[tuple[int, int, tuple[int, ...]]] = []
    samples: list[tuple[int, ...]] = []
    signals: list[tuple[int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def trace_event(address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            if address == PRACTICE_SIGNAL:
                signals.append(
                    (registers.r0 & 0xFFFFFFFF, registers.r1 & 0xFFFFFFFF)
                )
                return
            if address == HELD_TOUCH_HELPER:
                base = registers.r0 & 0xFFFFFFFF
                values = (
                    registers.r1 & 0xFFFFFFFF,
                    emu.memory.unsigned.read_short(0x0205358C),
                    emu.memory.unsigned.read_short(base + 0x2C),
                    emu.memory.unsigned.read_long(HELD_TOUCH_HELPER),
                )
                events.append((address, base, values))
                return
            if address == BUTTON_TOUCH_EVENT:
                stack = registers.r13 & 0xFFFFFFFF
                values = (
                    emu.memory.unsigned.read_long(0x0226403C),
                    emu.memory.unsigned.read_short(0x02053610),
                    emu.memory.unsigned.read_long(stack),
                    emu.memory.unsigned.read_long(stack + 4),
                    emu.memory.unsigned.read_long(BUTTON_TOUCH_EVENT),
                )
                events.append((address, stack, values))
                return
            if address == BUTTON_TOUCH_EMIT_DONE:
                stack = registers.r13 & 0xFFFFFFFF
                values = (
                    emu.memory.unsigned.read_long(stack),
                    emu.memory.unsigned.read_long(stack + 4),
                )
                events.append((address, stack, values))
                return
            if len(events) >= 1000:
                return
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
                sample = values[:4] + values[6:10] + values[12:16]
                if not samples or samples[-1] != sample:
                    samples.append(sample)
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

        state = str(args.savestate.resolve())
        if args.point or args.button or args.flick:
            emu.savestate.load_file(state)
            run_frames(emu, 10 + args.after)
            baseline = emu.screenshot()
            baseline_scene = emu.memory.unsigned[
                PRACTICE_SCENE : PRACTICE_SCENE + 0xC00
            ]

            emu.savestate.load_file(state)
            refresh_input_patch(emu, args.rom.resolve())
            run_frames(emu, 2)
            for address in EVENT_HANDLERS + CORE_HANDLERS + (PRACTICE_SIGNAL,):
                emu.memory.register_exec(address, trace_event)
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
                key = {
                    "a": Keys.KEY_A,
                    "b": Keys.KEY_B,
                    "x": Keys.KEY_X,
                    "y": Keys.KEY_Y,
                    "ab": Keys.KEY_A,
                }[args.button]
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
            key_state = tuple(
                emu.memory.unsigned.read_short(0x02053610 + offset)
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
                released_pad = emu.input.keypad_get()
            else:
                emu.input.keypad_update(0)
                released_pad = emu.input.keypad_get()
            run_frames(emu, args.after)
            final_touch = tuple(
                emu.memory.unsigned.read_short(0x0205358C + offset)
                for offset in (0, 2, 4, 6)
            )
            final_key = tuple(
                emu.memory.unsigned.read_short(0x02053610 + offset)
                for offset in (0, 2, 4, 6)
            )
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
                f"high_touch={high_touch} key_state={key_state} "
                f"final_touch={final_touch} final_key={final_key} "
                f"released_pad={released_pad} running={emu.is_running()} "
                f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x} "
                f"samples={samples} signals={signals} "
                f"scene=0x{scene:08x} scene_changes={scene_changes} "
                f"fields={fields} events={events[:40]}"
            )
            return

        tested = 0
        for y in range(args.step // 2, 192, args.step):
            for x in range(args.step // 2, 256, args.step):
                emu.savestate.load_file(state)
                refresh_input_patch(emu, args.rom.resolve())
                for address in EVENT_HANDLERS + CORE_HANDLERS + (PRACTICE_SIGNAL,):
                    emu.memory.register_exec(address, trace_event)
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
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
