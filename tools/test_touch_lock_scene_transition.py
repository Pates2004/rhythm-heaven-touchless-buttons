from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames, touch


ACTION_MASK = 0x0203812C


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Verify touchscreen lock survives the Game Select transition.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_select_state', type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve()

    emu = DeSmuME()
    scene = [0]
    updates = [0]
    events: list[tuple[int, int]] = []
    sounds: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            updates[0] += 1

        def capture_touch(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            events.append((
                registers.r0 & 0xFFFFFFFF,
                emu.memory.unsigned.read_short(registers.r13 + 4),
            ))

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(0x0228ACAC, capture_scene)
        emu.memory.register_exec(0x02006418, capture_touch)
        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.savestate.load_file(str(args.game_select_state.resolve()))
        run_frames(emu, 4)
        mem = emu.memory.unsigned
        assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
        if mem.read_long(scene[0] + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
        assert not mem.read_long(scene[0] + 0x118C), 'Game description did not close'
        for _ in range(55):
            if mem.read_long(0x0228F20C) == 2:
                break
            press(emu, Keys.KEY_RIGHT, hold=2, after=16)
        else:
            raise AssertionError('Glee Club was not reachable with the D-pad')

        before = updates[0]
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        assert mem.read_long(ACTION_MASK) & 0x8000, 'L+R did not lock touch'
        assert sounds[-1] == 0x23, 'Lock sound was not played'
        assert updates[0] - before >= 20, 'Game Select stopped updating after L+R'

        press(emu, Keys.KEY_A, hold=8, after=180)
        assert mem.read_long(scene[0] + 0x118C), 'A did not open the description'
        press(emu, Keys.KEY_A, hold=8, after=360)
        for _ in range(12):
            run_frames(emu, 120)
            overlays = {i for _, i in identify_overlay(emu, rom)}
            if 8 in overlays and emu.screenshot().convert('RGB').getbbox():
                break
        else:
            raise AssertionError(
                f'L+R blocked the Glee Club transition: overlays={overlays}'
            )
        assert mem.read_long(ACTION_MASK) & 0x8000, 'Touch lock was lost on entry'

        events.clear()
        touch(emu, 240, 33, hold=8, after=60)
        assert not any(result == pressed == 1 for result, pressed in events), (
            'Physical touch reached the locked minigame'
        )
        before_skip = emu.screenshot()
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        assert changed_pixels(before_skip, emu.screenshot()) > 0, (
            'Select did not advance the tutorial while touch was locked'
        )

        events.clear()
        press(emu, Keys.KEY_A, hold=8, after=30)
        assert any(result == pressed == 1 for result, pressed in events), (
            'The lock also disabled button actions'
        )
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=20)
        assert not mem.read_long(ACTION_MASK) & 0x8000, 'L+R did not unlock touch'
        assert sounds[-1] == 0x23, 'Unlock sound was not played'
        events.clear()
        touch(emu, 128, 96, hold=8, after=30)
        assert any(result == pressed == 1 for result, pressed in events), (
            'Physical touch did not recover in the minigame'
        )
        assert emu.is_running()
        print('touch_lock_scene_transition=ok sounds=ok buttons=active')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
