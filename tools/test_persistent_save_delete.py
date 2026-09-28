from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


TITLE_POINTER = 0x0205320C
SAVE_UPDATE = 0x02288290


def enter_saves(emu: DeSmuME) -> int:
    scene = [0]

    def capture_scene(_address: int, _size: int) -> None:
        scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

    emu.memory.register_exec(SAVE_UPDATE, capture_scene)
    mem = emu.memory.unsigned
    for _ in range(2400):
        emu.cycle(with_joystick=False)
        title = mem.read_long(TITLE_POINTER)
        if 0x02000000 <= title < 0x02400000 and (
            mem.read_long(title + 0xBB4) == 1 and mem.read_long(title + 0xC0C)
        ):
            break
    else:
        raise AssertionError('Title did not become ready')
    run_frames(emu, 180)
    press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=360)
    assert scene[0] and mem.read_long(scene[0] + 0xBB4) == 0
    return scene[0]


def state(emu: DeSmuME, scene: int) -> int:
    return emu.memory.unsigned.read_long(scene + 0xBB4)


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Erase only a copied save and confirm it stays erased after restart.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('copied_battery', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--phase', choices=('erase', 'verify'), required=True)
    args = parser.parse_args()
    rom = args.rom.resolve()
    battery = args.copied_battery.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    before_hash = hashlib.sha256(battery.read_bytes()).hexdigest()
    assert battery.stat().st_size == 8192, 'Only the prepared 8-KiB copy is supported'

    if args.phase == 'verify':
        emu = DeSmuME()
        try:
            emu.open(str(rom))
            emu.volume_set(0)
            scene = enter_saves(emu)
            press(emu, Keys.KEY_A, after=120)
            assert state(emu, scene) == 3, 'The first profile did not survive'
            press(emu, Keys.KEY_B, after=120)
            assert state(emu, scene) == 0
            for _ in range(2):
                press(emu, Keys.KEY_RIGHT, after=30)
            press(emu, Keys.KEY_A, after=180)
            assert state(emu, scene) == 4, (
                'Erased third slot did not persist as a new game after restart'
            )
            emu.screenshot().save(output.with_name(output.name + '_restarted.png'))
            print('copied_save_erase_persisted=ok')
        finally:
            emu.volume_set(0)
            emu.destroy()
        assert hashlib.sha256(battery.read_bytes()).hexdigest() == before_hash
        return

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        assert emu.backup.import_file(str(battery), 0), 'Battery import failed'
        scene = enter_saves(emu)
        for _ in range(2):
            press(emu, Keys.KEY_RIGHT, after=30)
        assert emu.memory.unsigned.read_long(scene + 0xC60) == 2
        press(emu, Keys.KEY_A, after=120)
        assert state(emu, scene) == 3, 'The copied third slot is not occupied'
        emu.screenshot().save(output.with_name(output.name + '_occupied.png'))
        for _ in range(2):
            press(emu, Keys.KEY_RIGHT, after=30)
        press(emu, Keys.KEY_A, after=120)
        assert state(emu, scene) == 5, 'Erase confirmation did not open'
        assert emu.memory.unsigned.read_long(scene + 0xC84) == 1
        press(emu, Keys.KEY_LEFT, after=30)
        assert emu.memory.unsigned.read_long(scene + 0xC84) == 0
        press(emu, Keys.KEY_A, after=360)
        assert state(emu, scene) == 0, 'Yes did not erase the copied slot'
        emu.screenshot().save(output.with_name(output.name + '_erased.png'))
    finally:
        emu.volume_set(0)
        emu.destroy()

    assert hashlib.sha256(battery.read_bytes()).hexdigest() == before_hash, (
        'The supplied input battery was unexpectedly changed'
    )
    print('copied_save_erase_attempted=ok')


if __name__ == '__main__':
    main()
