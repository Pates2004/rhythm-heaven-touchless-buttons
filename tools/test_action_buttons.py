from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_touchless_gameplay_parity import BASE_ROM, sample


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check face-button input against the original Touchless handler.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--no-refresh', action='store_true',
                        help='Accepted for older test commands; fresh states are required.')
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        state = args.savestate.resolve()
        base = BASE_ROM.read_bytes()
        idle = sample(emu, state, base, None, False, 8)
        for name, key in (
            ('A', Keys.KEY_A), ('B', Keys.KEY_B),
            ('X', Keys.KEY_X), ('Y', Keys.KEY_Y),
        ):
            original = sample(emu, state, base, key, False, 8)
            built = sample(emu, state, base, key, True, 8)
            print(f'{name}: matches_touchless={original == built} '
                  f'original_responds={original != idle}')
            assert original == built, f'{name} differs from original Touchless'
            assert original != idle, f'Original Touchless ignored {name} here'
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
