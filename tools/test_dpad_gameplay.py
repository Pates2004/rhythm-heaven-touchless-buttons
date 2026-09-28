from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_touchless_gameplay_parity import BASE_ROM, sample


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare game D-pad events with the original Touchless ROM.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--no-refresh', action='store_true',
                        help='Accepted for older test commands; fresh states are required.')
    parser.add_argument('--expect-fallback', action='store_true',
                        help='Legacy option; native Touchless parity is checked instead.')
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        base = BASE_ROM.read_bytes()
        state = args.savestate.resolve()
        for name, key in (
            ('UP', Keys.KEY_UP), ('DOWN', Keys.KEY_DOWN),
            ('LEFT', Keys.KEY_LEFT), ('RIGHT', Keys.KEY_RIGHT),
        ):
            original = sample(emu, state, base, key, False, 8)
            built = sample(emu, state, base, key, True, 8)
            print(f'{name}: matches_touchless={original == built} '
                  f'events={len(original[0])}/{len(built[0])}')
            assert original == built, f'{name} differs from original Touchless'
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
