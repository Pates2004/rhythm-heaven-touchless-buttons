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
    parser.add_argument("--output", type=Path, default=Path("touch_lock"))
    parser.add_argument("--no-refresh", action="store_true")
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    emu = DeSmuME()
    sound_calls: list[tuple[int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def sound_call(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sound_calls.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

        emu.memory.register_exec(0x0200C320, sound_call)

        def load() -> None:
            emu.savestate.load_file(str(state))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
            run_frames(emu, 2)

        load()
        before = emu.screenshot()
        touch(emu, 240, 33, hold=8, after=90)
        unlocked = emu.screenshot()
        unlocked.save(output.with_name(output.name + "_unlocked_touch.png"))
        unlocked_changed = changed_pixels(before, unlocked)
        print(f"unlocked_touch_changed={unlocked_changed}")
        assert unlocked_changed > 0

        load()
        before = emu.screenshot()
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        locked_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        locked_sound = sound_calls[-1:]
        touch(emu, 240, 33, hold=8, after=90)
        locked = emu.screenshot()
        locked.save(output.with_name(output.name + "_locked_touch.png"))

        load()
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        run_frames(emu, 98)
        locked_without_touch = emu.screenshot()
        locked_touch_changed = changed_pixels(locked_without_touch, locked)
        print(
            f"locked_mask=0x{locked_mask:08x} "
            f"locked_touch_changed={locked_touch_changed} "
            f"sound={locked_sound}"
        )
        assert locked_mask & 0x8000
        assert locked_touch_changed == 0
        assert locked_sound and locked_sound[-1] == (0, 0x36)

        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        unlocked_mask = emu.memory.unsigned.read_long(ACTION_MASK)
        unlocked_sound = sound_calls[-1:]
        touch(emu, 240, 33, hold=8, after=90)
        unlocked_again = emu.screenshot()
        unlocked_again.save(
            output.with_name(output.name + "_unlocked_again_touch.png")
        )

        load()
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        run_frames(emu, 98)
        unlocked_without_touch = emu.screenshot()
        unlocked_again_changed = changed_pixels(unlocked_without_touch, unlocked_again)
        print(
            f"unlocked_mask=0x{unlocked_mask:08x} "
            f"unlocked_again_changed={unlocked_again_changed} "
            f"sound={unlocked_sound}"
        )
        assert not unlocked_mask & 0x8000
        assert unlocked_again_changed > 0
        assert unlocked_sound and unlocked_sound[-1] == (0, 0x35)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
