from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import Image, ImageDraw

from test_button_flow import identify_overlay, press, run_frames
from test_natural_game_entries import (
    CURSOR_INDEX, GAME_INDICES, GAME_SELECT_UPDATE, TILE_VTABLE, word,
)


def capture(emu: DeSmuME, rom: Path, state: Path, target: int,
            scene: list[int]) -> tuple[int, Image.Image]:
    emu.savestate.load_file(str(state))
    emu.volume_set(0)
    scene[0] = 0
    run_frames(emu, 4)
    assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
    if word(emu, scene[0] + 0x118C):
        press(emu, Keys.KEY_B, hold=8, after=240)

    tile = word(emu, scene[0] + 0xBE8 + target * 4)
    assert tile and word(emu, tile) == TILE_VTABLE and word(emu, tile + 8)
    game_id = word(emu, tile + 0x98)
    for _ in range(55):
        if word(emu, CURSOR_INDEX) == target:
            break
        press(emu, Keys.KEY_RIGHT, hold=2, after=16)
    else:
        raise AssertionError(f'Game tile {target} is unreachable')
    press(emu, Keys.KEY_A, hold=8, after=180)
    assert word(emu, scene[0] + 0x118C) == 1
    return game_id, emu.screenshot().convert('RGB').rotate(90, expand=True)


def main() -> None:
    parser = argparse.ArgumentParser(description='Capture 50 in-game description cards.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_select_state', type=Path)
    parser.add_argument('--output-prefix', type=Path, required=True)
    args = parser.parse_args()
    rom = args.rom.resolve()
    state = args.game_select_state.resolve()
    prefix = args.output_prefix.resolve()
    prefix.parent.mkdir(parents=True, exist_ok=True)
    scene = [0]
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.memory.register_exec(
            GAME_SELECT_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        montage = None
        for count, tile in enumerate(GAME_INDICES):
            game_id, image = capture(emu, rom, state, tile, scene)
            if montage is None:
                width, height = image.size
                montage = Image.new('RGB', (width * 5, (height + 22) * 5))
            x, y = count % 5 * width, count % 25 // 5 * (height + 22)
            montage.paste(image, (x, y + 22))
            ImageDraw.Draw(montage).text((x + 3, y + 3),
                                          f'tile {tile}, id {game_id}', fill='white')
            print(f'tile={tile} id={game_id}', flush=True)
            if count % 25 == 24:
                montage.save(prefix.with_name(prefix.name + f'_{count // 25}.png'))
                montage = None
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
