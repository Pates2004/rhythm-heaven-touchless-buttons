from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(description='Trace native menu sound IDs.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('occupied_save', type=Path)
    parser.add_argument('game_select', type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    sounds: list[tuple[int, int]] = []
    game_scene = [0]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture_sound(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sounds.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))

        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(
            0x0228ACAC,
            lambda _address, _size: game_scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )

        def load(path: Path) -> None:
            emu.savestate.load_file(str(path.resolve()))
            emu.volume_set(0)
            run_frames(emu, 20)
            sounds.clear()

        def sample(label: str, *keys: int, after: int = 80) -> list[tuple[int, int]]:
            sounds.clear()
            press(emu, *keys, hold=8, after=after)
            print(f'{label}: {sounds}', flush=True)
            return list(sounds)

        save_state = args.occupied_save
        load(save_state)
        sample('save_options_right', Keys.KEY_RIGHT)
        sample('save_change_label_A', Keys.KEY_A, after=180)
        sample('save_change_label_B', Keys.KEY_B, after=180)

        load(save_state)
        sample('save_options_back_B', Keys.KEY_B)

        load(save_state)
        sample('save_start_A', Keys.KEY_A, after=360)

        load(args.game_select)
        if game_scene[0] and emu.memory.unsigned.read_long(game_scene[0] + 0x118C):
            sample('game_description_initial_B', Keys.KEY_B, after=120)
        sample('game_select_right', Keys.KEY_RIGHT)
        confirmation = sample('game_description_A', Keys.KEY_A, after=120)
        assert game_scene[0] and emu.memory.unsigned.read_long(
            game_scene[0] + 0x118C
        ) == 1, 'A did not open the game description'
        assert (0, 0x24) in confirmation, 'A did not play the game confirmation cue'
        sample('game_description_B', Keys.KEY_B, after=120)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
