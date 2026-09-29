from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames
from test_game_select_progression import refresh_helper, refresh_input_patch


GAME_SELECT_UPDATE = 0x0228ACAC
CURSOR_POINTER = 0x0228F208
CURSOR_INDEX = 0x0228F20C
TILE_VTABLE = 0x0228D3E0
TILE_INDICES = set(range(25)) | set(range(30, 55))
SIDE_INDICES = set(range(25, 29))


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify button navigation bypasses the Game Select slider."
    )
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument('--natural', action='store_true')
    parser.add_argument('--ram-game-limit', type=int, choices=(30,),
                        help='Emulate the intermediate 30-game layout in RAM only.')
    parser.add_argument('--no-refresh', action='store_true')
    parser.add_argument('--game-cue', type=lambda value: int(value, 0),
                        default=0x35)
    parser.add_argument('--debug-audio', action='store_true')
    args = parser.parse_args()
    if args.natural and args.ram_game_limit:
        parser.error('A RAM-modified layout is not a natural progression test')

    rom = args.rom.resolve()
    savestate = args.savestate.resolve()
    emu = DeSmuME()
    scenes: list[int] = []
    sounds: list[int] = []
    pitches: list[int] = []
    campaign_observations: list[tuple[int, int, bool, bool]] = []
    measuring = [False]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(savestate))
        if not args.natural and not args.no_refresh:
            refresh_helper(emu, rom)
            refresh_input_patch(emu, rom)
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        def capture_sound(_address: int, _size: int) -> None:
            if measuring[0]:
                sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def capture_pitch(_address: int, _size: int) -> None:
            if measuring[0]:
                pitches.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(0x0200C4D0, capture_pitch)
        run_frames(emu, 4)
        if not scenes:
            raise RuntimeError("Game Select scene was not found")
        scene = scenes[0]
        if (args.natural or args.ram_game_limit) and word(emu, scene + 0x118C) == 1:
            press(emu, Keys.KEY_B, hold=8, after=240)
            run_frames(emu, 4)
            assert word(emu, scene + 0x118C) == 0, 'Description did not close'

        pointers: dict[int, int] = {}
        available_tiles: set[int] = set()
        for index in sorted(TILE_INDICES):
            tile = word(emu, scene + 0xBE8 + index * 4)
            if not tile or word(emu, tile) != TILE_VTABLE:
                raise AssertionError(f"Missing game tile at index {index}")
            pointers[tile] = index
            # Exercise the complete ten-column layout independently of save progress.
            if args.ram_game_limit is not None:
                visible = int(position < 25 or index >= 30 and index % 5 == 0)
                emu.memory.write_long(tile + 8, visible)
                emu.memory.write_long(tile + 0x90, visible)
            elif not args.natural:
                emu.memory.write_long(tile + 8, 1)
                emu.memory.write_long(tile + 0x90, 1)
            if word(emu, tile + 8) or word(emu, tile + 0x90):
                available_tiles.add(index)

        for index in sorted(SIDE_INDICES):
            side = word(emu, scene + 0xF08 + (index - 25) * 4)
            if not side:
                raise AssertionError(f"Missing side item at index {index}")
            pointers[side] = index

        run_frames(emu, 2)
        start = word(emu, CURSOR_INDEX)
        assert start == 0, f'Expected the first game at entry, got {start}'
        visited: set[int] = {start}
        view_columns: set[int] = set()

        def move(key: int, expected: int) -> None:
            previous = word(emu, CURSOR_INDEX)
            sounds.clear()
            pitches.clear()
            measuring[0] = True
            press(emu, key, hold=4, after=24)
            measuring[0] = False
            pointer = word(emu, CURSOR_POINTER)
            index = word(emu, CURSOR_INDEX)
            if args.debug_audio:
                print(f'audio_step={previous}->{index} '
                      f'sounds={sounds} pitches={pitches} '
                      f'owner=0x{word(emu, scene + 8):08x}', flush=True)
            assert index == expected, (key, previous, expected, index, sounds)
            if index == previous:
                assert not any(cue in (0x29, args.game_cue) for cue in sounds), (
                    'Sound at a blocked edge', key, index, sounds
                )
                return
            if pointers.get(pointer) != index:
                raise AssertionError(
                    f"Cursor pointer/index mismatch: 0x{pointer:08x}/{index}"
                )
            game_state = word(emu, 0x0228F204)
            if not 0x02000000 <= game_state < 0x02400000:
                raise AssertionError("Game Select view state is missing")
            visible_column = emu.memory.unsigned.read_short(game_state + 0xA8)
            if index in TILE_INDICES:
                column = word(emu, pointer + 0xA0)
                expected_column = 5 - max(0, column - 5)
                if args.natural:
                    mem = emu.memory.unsigned
                    mode = mem.read_byte(game_state + 0xB8)
                    target = (
                        mem.read_byte(game_state + 0xB9),
                        mem.read_byte(game_state + 0xBA),
                    )
                    selected = (word(emu, pointer + 0x9C), column)
                    playable = word(emu, pointer + 8) != 0
                    is_target = playable and mode != 0 and selected == target
                    raised = 0x40 in pitches
                    assert args.game_cue in sounds, (
                        f'No movement cue at tile {index}: {sounds}, {pitches}'
                    )
                    assert (0xFFFFFFC0 in pitches) == (not playable), (
                        f'Locked cue mismatch at game {index}: {pitches}'
                    )
                    assert is_target == raised, (
                        f'Perfect cue mismatch at tile {index}: '
                        f'mode={mode} target={target} selected={selected} '
                        f'pitches={pitches}'
                    )
                    campaign_observations.append((index, mode, is_target, raised))
            else:
                expected_column = 4
                assert 0x29 in sounds and args.game_cue not in sounds, (
                    'Extras must use the save/pause cursor cue', sounds
                )
            if visible_column != expected_column:
                raise AssertionError(
                    f"Cursor {index} is outside its view: "
                    f"view={visible_column} expected={expected_column}"
                )
            view_columns.add(visible_column)
            if args.output and index in (0, 19, 30, 40, 50, 54):
                output = args.output.resolve()
                output.parent.mkdir(parents=True, exist_ok=True)
                emu.screenshot().save(
                    output.with_name(output.name + f"_tile_{index:02d}.png")
                )
            visited.add(index)

        def tile_index(column: int, row: int) -> int:
            return column % 5 + row * 5 + (30 if column >= 5 else 0)

        move(Keys.KEY_LEFT, 25)
        for index in range(26, 29):
            move(Keys.KEY_DOWN, index)
        move(Keys.KEY_DOWN, 28)
        for index in range(27, 24, -1):
            move(Keys.KEY_UP, index)
        move(Keys.KEY_RIGHT, 0)

        visible_columns = [column for column in range(10)
                           if tile_index(column, 0) in available_tiles]
        assert visible_columns and visible_columns[0] == 0
        for place, column in enumerate(visible_columns):
            for row in range(1, 5):
                move(Keys.KEY_DOWN, tile_index(column, row))
            move(Keys.KEY_DOWN, tile_index(column, 4))
            for row in range(3, -1, -1):
                move(Keys.KEY_UP, tile_index(column, row))
            move(Keys.KEY_UP, tile_index(column, 0))
            if place + 1 < len(visible_columns):
                move(Keys.KEY_RIGHT, tile_index(visible_columns[place + 1], 0))
        last = tile_index(visible_columns[-1], 0)
        move(Keys.KEY_RIGHT, last)
        for column in reversed(visible_columns[:-1]):
            move(Keys.KEY_LEFT, tile_index(column, 0))
        move(Keys.KEY_LEFT, 25)
        move(Keys.KEY_LEFT, 25)
        move(Keys.KEY_UP, 25)
        assert visited == available_tiles | SIDE_INDICES, (
            'Visible tiles not reachable', sorted((available_tiles | SIDE_INDICES) - visited)
        )
        if 29 in visited:
            raise AssertionError("Slider placeholder index 29 received the cursor")

        columns = {
            word(emu, pointer + 0xA0)
            for pointer, index in pointers.items()
            if index in available_tiles
        }
        expected_columns = set(range(5)) | set(range(6, 11))
        if not args.natural and columns != expected_columns:
            raise AssertionError(f"Unexpected game columns: {sorted(columns)}")
        expected_views = set(range(6))
        if not args.natural and view_columns != expected_views:
            raise AssertionError(f"Game Select missed a camera column: {view_columns}")

        print(f'available_games={len(available_tiles)} '
              f'ram_game_limit={args.ram_game_limit}')
        print(
            "game_select_slider_navigation=ok "
            f"games={len(TILE_INDICES)} sides={len(SIDE_INDICES)} "
            f"targets={visited} columns={sorted(columns)} "
            f"view_columns={sorted(view_columns)}"
        )
        if args.natural:
            modes = sorted({mode for _, mode, _, _ in campaign_observations})
            targets = [
                index for index, _, is_target, _ in campaign_observations
                if is_target
            ]
            print(
                f'natural_perfect_campaign=ok modes={modes} '
                f'visited_targets={targets} '
                f'verified_tiles={len(campaign_observations)}'
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
