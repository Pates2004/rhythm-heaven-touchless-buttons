from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


ACTION_MASK = 0x0203812C


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, default=Path("select_skip"))
    parser.add_argument("--touch-x", type=int, default=240)
    parser.add_argument("--touch-y", type=int, default=33)
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument("--save-after-select", type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    emu.open(str(rom))
    emu.volume_set(0)
    try:
        def load() -> None:
            emu.savestate.load_file(str(state))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
            emu.volume_set(0)
            run_frames(emu, 2)

        load()
        before = emu.screenshot()
        pause_active = (
            emu.memory.unsigned.read_long(0x022ABBD0) == 0x022889B4
        )
        initial_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        select_result = emu.screenshot()
        select_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        if args.save_after_select:
            destination = args.save_after_select.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))

        load()
        touch(emu, args.touch_x, args.touch_y, hold=8, after=180)
        touch_result = emu.screenshot()

        before.save(output.with_name(output.name + "_before.png"))
        select_result.save(output.with_name(output.name + "_select.png"))
        touch_result.save(output.with_name(output.name + "_touch.png"))

        select_changed = changed_pixels(before, select_result)
        result_difference = changed_pixels(select_result, touch_result)
        touch_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        print(
            f"select_changed={select_changed} "
            f"select_vs_touch_changed={result_difference} "
            f"mask=0x{initial_mask:08x}->"
            f"select:0x{select_mask:08x}/touch:0x{touch_mask:08x} "
            f"pause_active={pause_active} running={emu.is_running()}"
        )

        assert select_changed > 0
        if not pause_active:
            assert result_difference == 0
        assert select_mask == touch_mask
        assert emu.is_running()

        if not pause_active:
            touch_events: list[tuple[int, int, int, int]] = []

            def capture_touch(_address: int, _size: int) -> None:
                registers = emu.memory.register_arm9
                stack = registers.r13 & 0xFFFFFFFF
                mem = emu.memory.unsigned
                event = (
                    registers.r0 & 0xFFFFFFFF,
                    mem.read_short(stack),
                    mem.read_short(stack + 2),
                    mem.read_short(stack + 4),
                )
                if event[3]:
                    touch_events.append(event)

            emu.memory.register_exec(0x02006418, capture_touch)
            load()
            press(emu, Keys.KEY_SELECT, hold=8, after=180)
            touch_events.clear()
            press(emu, Keys.KEY_A, hold=8, after=30)
            assert (1, 128, 96, 1) in touch_events, (
                "Select left action buttons disabled after skipping"
            )
            print("post_skip_button_tap=ok")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
