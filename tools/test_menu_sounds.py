from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C
SAVE_MENU_SCENE = 0x022AFAAC
GAME_SELECT_CURSOR = 0x0228F20C


def read_title_state(emu: DeSmuME) -> tuple[int, int]:
    mem = emu.memory.unsigned
    title = mem.read_long(TITLE_POINTER)
    if not 0x02000000 <= title < 0x02400000:
        title = TITLE
    return mem.read_long(title + 0xBB4), mem.read_long(title + 0xC0C)


def boot_to_save_menu(emu: DeSmuME, state_path: Path) -> None:
    for _ in range(2400):
        emu.cycle(with_joystick=False)
        state, button = read_title_state(emu)
        if state == 1 and button != 0:
            break
    else:
        raise RuntimeError("Title prompt did not become ready")
    run_frames(emu, 180)
    press(emu, Keys.KEY_A, Keys.KEY_B, after=360)
    emu.savestate.save_file(str(state_path))


def sound_case(
    emu: DeSmuME,
    rom: Path,
    state_path: Path,
    sound_calls: list[tuple[int, int]],
    *keys: int,
) -> tuple[list[tuple[int, int]], int]:
    emu.savestate.load_file(str(state_path))
    refresh_input_patch(emu, rom)
    run_frames(emu, 2)
    sound_calls.clear()
    before = emu.screenshot()
    press(emu, *keys, hold=8, after=120)
    changed = sum(
        1
        for left, right in zip(before.convert("RGB").getdata(), emu.screenshot().convert("RGB").getdata())
        if left != right
    )
    return list(sound_calls), changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("game_select_state", type=Path)
    parser.add_argument("--output-state", type=Path, required=True)
    args = parser.parse_args()

    rom = args.rom.resolve()
    game_select_state = args.game_select_state.resolve()
    output_state = args.output_state.resolve()
    output_state.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    sound_calls: list[tuple[int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_sound(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            sound_calls.append(
                (registers.r0 & 0xFFFFFFFF, registers.r1 & 0xFFFFFFFF)
            )

        emu.memory.register_exec(0x0200C320, capture_sound)
        boot_to_save_menu(emu, output_state)
        sound_calls.clear()
        press(emu, Keys.KEY_UP, hold=8, after=120)
        print(f"save_live_up: sounds={list(sound_calls)}")

        emu.savestate.load_file(str(game_select_state))
        refresh_helper(emu, rom, clear_cursor=False)
        refresh_input_patch(emu, rom)
        run_frames(emu, 300)
        update_calls = [0]

        def capture_game_select_update(_address: int, _size: int) -> None:
            update_calls[0] += 1

        emu.memory.register_exec(0x0228ACAC, capture_game_select_update)
        for name, keys in (
            ("game_up", (Keys.KEY_UP,)),
            ("game_down", (Keys.KEY_DOWN,)),
            ("game_left", (Keys.KEY_LEFT,)),
            ("game_right", (Keys.KEY_RIGHT,)),
            ("game_a", (Keys.KEY_A,)),
            ("game_b", (Keys.KEY_B,)),
        ):
            emu.savestate.load_file(str(game_select_state))
            refresh_helper(emu, rom, clear_cursor=False)
            refresh_input_patch(emu, rom)
            run_frames(emu, 300)
            before_cursor = emu.memory.unsigned.read_long(GAME_SELECT_CURSOR)
            sound_calls.clear()
            press(emu, *keys, hold=8, after=120)
            after_cursor = emu.memory.unsigned.read_long(GAME_SELECT_CURSOR)
            print(
                f"{name}: sounds={list(sound_calls)} "
                f"cursor=0x{before_cursor:08x}->0x{after_cursor:08x} "
                f"updates={update_calls[0]}"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
