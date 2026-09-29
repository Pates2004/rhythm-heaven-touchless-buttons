from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME
from test_button_flow import identify_overlay


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C
PAD = 0x02053610


def read_state(emu: DeSmuME) -> tuple[int, int, int, int, int, int, int]:
    mem = emu.memory.unsigned
    title = mem.read_long(TITLE_POINTER)
    if not 0x02000000 <= title < 0x02400000:
        title = TITLE
    return (
        mem.read_long(title + 0xBB4),
        mem.read_long(title + 0xC0C),
        mem.read_long(title + 0xC10),
        mem.read_long(title + 0xC14),
        mem.read_long(title + 0xC3C),
        mem.read_short(PAD),
        mem.read_short(PAD + 2),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument('--output', type=Path, default=Path('Workspace/title_test'))
    parser.add_argument(
        "--input",
        choices=("ab", "touch", "slide", "start", "scan", "flag", "none"),
        default="ab",
    )
    parser.add_argument("--max-boot-frames", type=int, default=2400)
    parser.add_argument("--settle-frames", type=int, default=180)
    parser.add_argument("--after-frames", type=int, default=360)
    parser.add_argument('--trace-sounds', action='store_true')
    parser.add_argument('--ab-hold', type=int, default=1)
    parser.add_argument("--slide-axis", choices=("x", "y"), default="x")
    parser.add_argument("--slide-fixed", type=int, default=96)
    parser.add_argument("--slide-start", type=int, default=112)
    parser.add_argument("--slide-end", type=int, default=255)
    parser.add_argument("--slide-step", type=int, default=143)
    parser.add_argument("--slide-hold", type=int, default=1)
    parser.add_argument('--slide-start-hold', type=int, default=13)
    args = parser.parse_args()
    if (args.slide_step <= 0 or args.slide_hold <= 0
            or args.slide_start_hold < 0 or args.ab_hold <= 0):
        parser.error('Slide step and both hold durations must be valid')
    if args.input == "slide":
        variable_limit, fixed_limit = (255, 191) if args.slide_axis == "x" else (191, 255)
        if (
            not 0 <= args.slide_start <= variable_limit
            or not 0 <= args.slide_end <= variable_limit
            or not 0 <= args.slide_fixed <= fixed_limit
        ):
            parser.error("slide coordinates must remain inside the touchscreen")

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    touch_samples: list[tuple[int, tuple[int, ...], tuple[int, ...]]] = []
    title_events: list[tuple[int, int, int, int, int]] = []
    sound_calls: list[tuple[str, int, int, int, int]] = []
    mask_writes: list[tuple[str, int, int]] = []
    sound_phase = ['boot']
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        if args.trace_sounds:
            def capture_sound(_address: int, _size: int) -> None:
                registers = emu.memory.register_arm9
                sound_calls.append((
                    sound_phase[0],
                    registers.r0 & 0xFFFFFFFF,
                    registers.r1 & 0xFFFFFFFF,
                    registers.r14 & 0xFFFFFFFF,
                    emu.memory.unsigned.read_long(0x0203812C),
                ))

            emu.memory.register_exec(0x0200C320, capture_sound)

            def capture_mask(_address: int, _size: int) -> None:
                if len(mask_writes) < 60:
                    mask_writes.append((
                        sound_phase[0],
                        emu.memory.get_next_instruction(),
                        emu.memory.unsigned.read_long(0x0203812C),
                    ))

            emu.memory.register_write(0x0203812C, capture_mask, size=4)

        exec_counts = {
            0x02000EF8: 0,
            0x0205304C: 0,
            0x020530C0: 0,
            0x020530E8: 0,
            0x02287EAC: 0,
            0x02288A88: 0,
            0x02288AA4: 0,
        }

        def count_exec(address: int, _size: int) -> None:
            exec_counts[address] += 1

        for address in exec_counts:
            emu.memory.register_exec(address, count_exec)

        def sample_title_event(_address: int, _size: int) -> None:
            if args.input != 'slide' or len(title_events) >= 80:
                return
            event = emu.memory.register_arm9.r1 & 0xFFFFFFFF
            mem = emu.memory.unsigned
            title_events.append(tuple(mem.read_long(event + offset)
                                      for offset in (0, 4, 8, 12, 16)))

        emu.memory.register_exec(0x02288234, sample_title_event)

        ready_frame = None
        for frame in range(args.max_boot_frames):
            emu.cycle(with_joystick=False)
            state = read_state(emu)
            if state[0] == 1 and state[1] != 0:
                ready_frame = frame
                break

        if ready_frame is None:
            raise RuntimeError(
                f"Title prompt did not become ready; final state={read_state(emu)}"
            )

        for _ in range(args.settle_frames):
            emu.cycle(with_joystick=False)

        before = read_state(emu)
        counts_before = dict(exec_counts)
        emu.screenshot().save(output.with_name(output.name + "_before.png"))
        sound_calls.clear()
        mask_writes.clear()
        sound_phase[0] = 'input'

        scan_hit = None
        if args.input == "ab":
            ab = keymask(Keys.KEY_A) | keymask(Keys.KEY_B)
            emu.input.keypad_update(ab)
            for frame in range(args.ab_hold):
                sound_phase[0] = f'ab_{frame}'
                emu.cycle(with_joystick=False)
            pressed = read_state(emu)
            emu.input.keypad_rm_key(ab)
        elif args.input == "touch":
            for x in (112, 112, 112, 112, 136, 184, 232):
                emu.input.touch_set_pos(x, 96)
                emu.cycle(with_joystick=False)
                touch_samples.append(
                    (
                        x,
                        tuple(
                            emu.memory.unsigned.read_short(0x0205358C + offset)
                            for offset in (0, 2, 4, 6)
                        ),
                        tuple(
                            emu.memory.unsigned.read_short(0x02263EC8 + offset)
                            for offset in (0x18, 0x2C, 0x2E, 0x30, 0x32)
                        ),
                        read_state(emu)[:5],
                    )
                )
            emu.input.touch_release()
            emu.cycle(with_joystick=False)
            pressed = read_state(emu)
        elif args.input == "slide":
            step = args.slide_step if args.slide_end > args.slide_start else -args.slide_step
            previous = read_state(emu)
            positions = list(range(args.slide_start, args.slide_end, step))
            positions.append(args.slide_end)
            for sample_index, variable in enumerate(positions):
                x, y = (
                    (variable, args.slide_fixed)
                    if args.slide_axis == "x"
                    else (args.slide_fixed, variable)
                )
                sound_phase[0] = f'slide_{x}_{y}'
                emu.input.touch_set_pos(x, y)
                hold_frames = (args.slide_start_hold if sample_index == 0
                               and args.slide_start_hold else args.slide_hold)
                for _ in range(hold_frames):
                    emu.cycle(with_joystick=False)
                current = read_state(emu)
                if current[:5] != previous[:5]:
                    print(f"slide_at={x},{y} state={current[:5]}", flush=True)
                previous = current
            emu.input.touch_release()
            sound_phase[0] = 'release'
            emu.cycle(with_joystick=False)
            pressed = read_state(emu)
        elif args.input == "start":
            start = keymask(Keys.KEY_START)
            emu.input.keypad_update(start)
            emu.cycle(with_joystick=False)
            pressed = read_state(emu)
            emu.input.keypad_rm_key(start)
        elif args.input == "scan":
            pressed = before
            for y in range(16, 192, 16):
                for x in range(16, 256, 16):
                    emu.input.touch_set_pos(x, y)
                    emu.cycle(with_joystick=False)
                    emu.cycle(with_joystick=False)
                    emu.input.touch_release()
                    emu.cycle(with_joystick=False)
                    pressed = read_state(emu)
                    if pressed[0] != 1 or exec_counts[0x02288A88] != 0:
                        scan_hit = (x, y)
                        break
                if scan_hit is not None:
                    break
        elif args.input == "flag":
            title = emu.memory.unsigned.read_long(TITLE_POINTER)
            emu.memory.write_long(title + 0xC3C, 1)
            emu.cycle(with_joystick=False)
            pressed = read_state(emu)
        else:
            emu.cycle(with_joystick=False)
            pressed = read_state(emu)

        sound_phase[0] = 'after'
        transitions: list[tuple[int, tuple[int, ...]]] = []
        previous = pressed
        for frame in range(args.after_frames):
            emu.cycle(with_joystick=False)
            current = read_state(emu)
            if current[:5] != previous[:5]:
                transitions.append((frame, current))
            previous = current

        after = read_state(emu)
        if args.trace_sounds and args.input == 'ab':
            assert sum(call[2] == 0x3B for call in sound_calls) == 1, (
                f'A+B must play the successful-slide cue once: '
                f'{sound_calls} mask_writes={mask_writes}'
            )
        if args.trace_sounds and args.input == 'slide':
            assert any(call[2] == 0x3B for call in sound_calls), (
                f'Title slide did not play its success cue: {sound_calls}'
            )
        if args.input == 'slide':
            print(f'title_events={title_events[:20]}...{title_events[-8:]}',
                  flush=True)
        emu.screenshot().save(output.with_name(output.name + "_after.png"))

        if args.input == "ab":
            if after[:5] == before[:5]:
                raise AssertionError("A+B did not leave the title screen")
        elif args.input == "slide":
            save_loaded = 46 in {item for _, item in identify_overlay(
                emu, args.rom.resolve()
            )[:5]}
            if after[:5] == before[:5] or not save_loaded or not any(
                event[0] == 0x101 for event in title_events
            ):
                raise AssertionError(
                    f"Sliding the title graphic did not open saves: "
                    f"before={before} pressed={pressed} after={after} "
                    f"callbacks={exec_counts[0x02288A88]} "
                    f"save_loaded={save_loaded}"
                )
        elif args.input == "touch":
            if not any(sample[2][0] != 0 for sample in touch_samples):
                raise AssertionError("Touch input did not reach the title touch state")
            if after[:5] != before[:5]:
                raise AssertionError("Touch-only title test changed the title scene")
        elif args.input == "start":
            if after[:5] != before[:5]:
                raise AssertionError("Start unexpectedly left the title screen")
        elif args.input == "none":
            if after[:5] != before[:5]:
                raise AssertionError("No-input title test changed the title scene")

        print(f"ready_frame={ready_frame}")
        print(f"before={before}")
        print(f"pressed={pressed}")
        print(f"scan_hit={scan_hit}")
        print(f"after={after}")
        print(f"counts_before={counts_before}")
        print(f"counts_after={exec_counts}")
        print(f"running={emu.is_running()}")
        print(f"next_instruction=0x{emu.memory.get_next_instruction():08x}")
        regs = emu.memory.register_arm9
        print("arm9=" + " ".join(f"r{i}=0x{regs[i]:08x}" for i in range(16)))
        print(f"keypad=0x{emu.input.keypad_get():04x}")
        print(f"touch_samples={touch_samples}")
        if args.trace_sounds:
            print(f'sound_calls={sound_calls[:80]} total={len(sound_calls)}')
        print("transitions:")
        for frame, state in transitions[:80]:
            print(f"  +{frame}: {state}")
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
