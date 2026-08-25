from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def capture_scene(emu: DeSmuME) -> int:
    scenes: list[int] = []

    def capture(_address: int, _size: int) -> None:
        if not scenes:
            scenes.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

    emu.memory.register_exec(0x0228ACAC, capture)
    run_frames(emu, 2)
    if not scenes:
        raise RuntimeError("Game Select update did not run")
    return scenes[0]


def run_case(
    emu: DeSmuME, rom: Path, state: Path, perfect_active: bool
) -> tuple[list[tuple[int, int]], list[int]]:
    emu.savestate.load_file(str(state))
    refresh_helper(emu, rom)
    refresh_input_patch(emu, rom)
    scene = capture_scene(emu)

    cursor_index = word(emu, 0x0228F20C)
    destination_index = (cursor_index - 5) % 55
    destination = word(emu, scene + 0xBE8 + destination_index * 4)
    if destination == 0:
        raise RuntimeError(f"No tile at test index {destination_index}")

    # The fresh save only exposes one playable game. Temporarily expose the
    # preceding row's tile so a single Up press exercises a real cursor move.
    emu.memory.write_long(destination + 8, 1)
    emu.memory.write_long(destination + 0x90, 1)
    emu.memory.write_long(destination + 0x98, 0x1D)
    campaign = word(emu, 0x0228F204)
    emu.memory.write_byte(campaign + 0xB8, 3 if perfect_active else 0)
    emu.memory.write_byte(campaign + 0xB9, word(emu, destination + 0x9C))
    emu.memory.write_byte(campaign + 0xBA, word(emu, destination + 0xA0))
    run_frames(emu, 120)

    plays: list[tuple[int, int]] = []
    pitches: list[int] = []
    helper_keys: list[int] = []
    busy_values: list[int] = []
    enabled = [False]

    def capture_play(_address: int, _size: int) -> None:
        if enabled[0]:
            regs = emu.memory.register_arm9
            plays.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

    def capture_pitch(_address: int, _size: int) -> None:
        if enabled[0]:
            pitches.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

    def capture_helper_key(_address: int, _size: int) -> None:
        if enabled[0]:
            helper_keys.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

    def capture_busy(_address: int, _size: int) -> None:
        if enabled[0]:
            busy_values.append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

    emu.memory.register_exec(0x0200C320, capture_play)
    emu.memory.register_exec(0x0200C4D0, capture_pitch)
    emu.memory.register_exec(0x0228F314, capture_helper_key)
    emu.memory.register_exec(0x0228F244, capture_busy)
    enabled[0] = True
    press(emu, Keys.KEY_UP, hold=4, after=4)
    enabled[0] = False

    final_index = word(emu, 0x0228F20C)
    key_state = int.from_bytes(
        emu.memory.unsigned[0x02053610:0x02053614], "little"
    )
    print(
        f"perfect_active={perfect_active} scene=0x{scene:08x} "
        f"cursor={cursor_index}->{final_index} target={destination_index} "
        f"tile=0x{destination:08x} enabled={word(emu, destination + 8)} "
        f"kind={word(emu, destination + 0x98)} campaign=0x{campaign:08x} "
        f"keys=0x{key_state:08x} helper_keys={helper_keys} busy={busy_values}"
    )
    if final_index != destination_index:
        raise AssertionError("D-pad did not move to the test tile")
    return plays, pitches


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        inactive = run_case(emu, rom, state, perfect_active=False)
        active = run_case(emu, rom, state, perfect_active=True)
        print(f"inactive plays={inactive[0]} pitches={inactive[1]}")
        print(f"active   plays={active[0]} pitches={active[1]}")
        assert (0, 0x35) in inactive[0]
        assert 0x40 not in inactive[1]
        assert (0, 0x35) in active[0]
        assert 0x40 in active[1]
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
