from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames


GAME_SELECT_UPDATE = 0x0228ACAC
SAVE_UPDATE = 0x02288290
TITLE_POINTER = 0x0205320C


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check Select outside tutorials and visible Skip prompts.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('--game-select', type=Path, required=True)
    parser.add_argument('--save-options', type=Path, required=True)
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scenes = {'game': 0, 'save': 0}
    select_events: list[tuple[int, int, int, int]] = []
    measuring = [False]
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture(name: str):
            def callback(_address: int, _size: int) -> None:
                scenes[name] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

            return callback

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture('game'))
        emu.memory.register_exec(SAVE_UPDATE, capture('save'))

        def capture_touch(_address: int, _size: int) -> None:
            if not measuring[0]:
                return
            registers = emu.memory.register_arm9
            stack = registers.r13 & 0xFFFFFFFF
            select_events.append((
                registers.r0 & 0xFFFFFFFF,
                emu.memory.unsigned.read_short(stack),
                emu.memory.unsigned.read_short(stack + 2),
                emu.memory.unsigned.read_short(stack + 4),
            ))

        emu.memory.register_exec(0x02006418, capture_touch)
        mem = emu.memory.unsigned

        for _ in range(2400):
            run_frames(emu, 1)
            title = mem.read_long(TITLE_POINTER)
            if (0x02000000 <= title < 0x02400000
                    and mem.read_long(title + 0xBB4) == 1
                    and mem.read_long(title + 0xC0C)):
                break
        else:
            raise AssertionError('Title prompt did not appear')
        run_frames(emu, 180)
        before = mem.read_long(title + 0xC3C)
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        assert mem.read_long(title + 0xC3C) == before, 'Select advanced the title'
        assert 45 in {i for _, i in identify_overlay(emu, rom)[:3]}
        print('title_select=ignored', flush=True)

        emu.savestate.load_file(str(args.save_options.resolve()))
        emu.volume_set(0)
        run_frames(emu, 6)
        assert scenes['save'] and mem.read_long(scenes['save'] + 0xBB4) == 3
        original = mem.read_long(scenes['save'] + 0xC84)
        select_events.clear()
        measuring[0] = True
        press(emu, Keys.KEY_SELECT, hold=8, after=90)
        measuring[0] = False
        assert not any(event == (1, 241, 34, 1) for event in select_events), (
            'Select injected a Skip touch into the occupied-save menu'
        )
        assert mem.read_long(scenes['save'] + 0xBB4) == 3, (
            'Select activated an occupied-save option'
        )
        assert mem.read_long(scenes['save'] + 0xC84) == original, (
            'Select changed the occupied-save focus'
        )
        print('save_options_select=ignored', flush=True)
        press(emu, Keys.KEY_B, hold=8, after=120)
        assert mem.read_long(scenes['save'] + 0xBB4) == 0, (
            'B stopped backing out of occupied-save options'
        )

        emu.savestate.load_file(str(args.game_select.resolve()))
        emu.volume_set(0)
        run_frames(emu, 8)
        assert scenes['game'] and 18 in {i for _, i in identify_overlay(emu, rom)[:3]}
        if mem.read_long(scenes['game'] + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
        assert not mem.read_long(scenes['game'] + 0x118C)
        selected = mem.read_long(0x0228F20C)
        select_events.clear()
        measuring[0] = True
        press(emu, Keys.KEY_SELECT, hold=8, after=150)
        measuring[0] = False
        assert not any(event == (1, 241, 34, 1) for event in select_events), (
            'Select injected a Skip touch into Game Select'
        )
        assert 18 in {i for _, i in identify_overlay(emu, rom)[:3]}, (
            'Select opened a Game Select side menu'
        )
        assert not mem.read_long(scenes['game'] + 0x118C), (
            'Select opened a game description'
        )
        assert mem.read_long(0x0228F20C) == selected
        assert emu.is_running()
        print('game_select_select=ignored', flush=True)
        press(emu, Keys.KEY_A, hold=8, after=180)
        assert mem.read_long(scenes['game'] + 0x118C) == 1, (
            'A stopped confirming the selected game after Select'
        )
        press(emu, Keys.KEY_B, hold=8, after=180)
        assert not mem.read_long(scenes['game'] + 0x118C), (
            'B stopped cancelling the game description after Select'
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
