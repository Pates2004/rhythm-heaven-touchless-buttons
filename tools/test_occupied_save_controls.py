from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import ImageChops

from test_button_flow import identify_overlay, press, run_frames, touch


SAVE_UPDATE = 0x02288290
SOUND_PLAY = 0x0200C320


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    sounds: list[tuple[int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_sound(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sounds.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

        emu.memory.register_exec(SAVE_UPDATE, capture_scene)
        emu.memory.register_exec(SOUND_PLAY, capture_sound)
        mem = emu.memory.unsigned

        def state() -> int:
            return mem.read_long(scene[0] + 0xBB4)

        def cursor() -> int:
            return mem.read_long(scene[0] + 0xC84)

        def fresh() -> None:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 20)
            assert 0x02000000 <= scene[0] < 0x02400000
            assert state() == 3 and cursor() == 0

        def move(key: int, expected: int) -> None:
            before = len(sounds)
            press(emu, key, after=30)
            assert cursor() == expected, (key, cursor(), expected)
            assert (0, 0x29) in sounds[before:], 'Missing cursor sound'

        def blocked(key: int, expected: int) -> None:
            before = len(sounds)
            press(emu, key, after=30)
            assert cursor() == expected, (key, cursor(), expected)
            assert (0, 0x29) not in sounds[before:], 'Sound at menu boundary'

        fresh()
        run_frames(emu, 31)
        before_image = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        fresh()
        move(Keys.KEY_DOWN, 1)
        focus_changed = ImageChops.difference(
            before_image, emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        ).getbbox() is not None
        assert focus_changed, 'D-pad did not visibly focus the occupied-save option'
        if args.output:
            output = args.output.resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            emu.screenshot().save(output.with_name(output.name + '_label_focus.png'))
        move(Keys.KEY_RIGHT, 2)
        move(Keys.KEY_DOWN, 3)
        blocked(Keys.KEY_RIGHT, 3)
        blocked(Keys.KEY_DOWN, 3)
        move(Keys.KEY_UP, 2)
        move(Keys.KEY_LEFT, 1)
        move(Keys.KEY_UP, 0)
        fresh()
        blocked(Keys.KEY_UP, 0)
        blocked(Keys.KEY_LEFT, 0)
        print(f'occupied_options_navigation=ok visual_focus_change={focus_changed}')

        fresh()
        press(emu, Keys.KEY_A, after=360)
        overlays = {overlay for _, overlay in identify_overlay(emu, rom)}
        assert 18 in overlays, f'A did not start saved game: {overlays}'
        assert emu.is_running()
        print('occupied_save_start=ok')

        fresh()
        move(Keys.KEY_DOWN, 1)
        before_sounds = len(sounds)
        press(emu, Keys.KEY_A, after=180)
        assert state() == 4, f'Change Label did not open: {state()}'
        assert (0, 0x24) in sounds[before_sounds:], 'Missing occupied-save confirm cue'
        before_sounds = len(sounds)
        press(emu, Keys.KEY_B, after=240)
        assert state() == 3, f'Change Label did not cancel: {state()}'
        assert (0, 0x23) in sounds[before_sounds:], 'Missing occupied-save cancel cue'
        print('occupied_save_change_label=ok')

        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        press(emu, Keys.KEY_A, after=180)
        assert state() == 5, f'Erase confirmation did not open: {state()}'
        assert cursor() == 1, 'Erase must default to No'
        run_frames(emu, 31)
        no_focus = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        press(emu, Keys.KEY_A, after=180)
        move(Keys.KEY_LEFT, 0)
        yes_focus = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        erase_focus_changed = ImageChops.difference(no_focus, yes_focus).getbbox()
        assert erase_focus_changed is not None, 'Erase Yes/No focus is not visible'
        print(f'erase_confirmation_visual_focus={erase_focus_changed is not None}')
        if args.output:
            yes_focus.save(output.with_name(output.name + '_erase_yes_focus.png'))
        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        press(emu, Keys.KEY_A, after=180)
        press(emu, Keys.KEY_B, after=180)
        assert state() == 3, f'B did not cancel erase: {state()}'
        print('occupied_save_erase_cancel=ok')

        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        move(Keys.KEY_DOWN, 3)
        press(emu, Keys.KEY_A, after=240)
        assert state() == 0, f'Back did not return to save slots: {state()}'
        fresh()
        press(emu, Keys.KEY_B, after=240)
        assert state() == 0, f'B did not return to save slots: {state()}'
        print('occupied_save_back=ok')

        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        press(emu, Keys.KEY_A, after=180)
        move(Keys.KEY_LEFT, 0)
        move(Keys.KEY_RIGHT, 1)
        press(emu, Keys.KEY_A, after=180)
        assert state() == 3, f'No did not cancel erase: {state()}'
        print('occupied_save_erase_no=ok')

        fresh()
        move(Keys.KEY_DOWN, 1)
        move(Keys.KEY_RIGHT, 2)
        press(emu, Keys.KEY_A, after=180)
        move(Keys.KEY_LEFT, 0)
        press(emu, Keys.KEY_A, after=360)
        assert state() == 0, f'Yes did not delete copied profile: {state()}'
        if args.output:
            emu.screenshot().save(output.with_name(output.name + '_deleted_copy.png'))
        print('occupied_save_erase_yes_copy=ok')

        fresh()
        touch(emu, 60, 50, after=180)
        assert state() == 4, 'Touch Change Label stopped working'
        print('occupied_save_touch=ok')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
