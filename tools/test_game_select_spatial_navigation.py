from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import added_arm9_autoload
from test_button_flow import press, run_frames


UPDATE = 0x0228ACAC
CURSOR = 0x0228F20C
POINTER = 0x0228F208
TILE_VTABLE = 0x0228D3E0
CURSOR_CUES = {0x29, 0x35}
GAME_CUES = {0x35}


def tile_index(column: int, row: int) -> int:
    return column + row * 5 + (25 if column >= 5 else 0)


def position(index: int) -> tuple[int, int]:
    if 25 <= index <= 28:
        return -1, index - 25
    second_stage = index >= 30
    return index % 5 + (5 if second_stage else 0), (
        (index - 30) // 5 if second_stage else index // 5
    )


def main() -> None:
    parser = argparse.ArgumentParser(description='Verify spatial, bounded Game Select.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('state', type=Path)
    parser.add_argument('--expected-columns', type=int, required=True)
    parser.add_argument('--simulate-locked', action='store_true')
    parser.add_argument('--ram-columns', type=int, choices=(6,))
    parser.add_argument('--expect-natural-perfect', action='store_true')
    args = parser.parse_args()
    autoload_base, autoload = added_arm9_autoload(args.rom.read_bytes())
    audio_flag = autoload_base + len(autoload) - 4

    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    native_cues: list[tuple[int, int, bool]] = []
    pitches: list[tuple[int, int, int]] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        mem = emu.memory.unsigned
        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(UPDATE, capture_scene)
        def capture_sound(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sound = regs.r1 & 0xffffffff
            sounds.append(sound)
            if sound in GAME_CUES and scene[0] and mem.read_long(audio_flag):
                index = mem.read_long(CURSOR)
                game_state = mem.read_long(0x0228F204)
                tile = mem.read_long(POINTER)
                active = bool(
                    tile and mem.read_long(tile + 8)
                    and mem.read_byte(game_state + 0xB8)
                    and mem.read_byte(game_state + 0xB9) == mem.read_long(tile + 0x9C)
                    and mem.read_byte(game_state + 0xBA) == mem.read_long(tile + 0xA0)
                )
                native_cues.append((sound, index, active))

        emu.memory.register_exec(0x0200C320, capture_sound)
        def capture_pitch(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            handle = regs.r0 & 0xffffffff
            pitches.append((handle, regs.r1 & 0xffffffff,
                            mem.read_long(handle + 0x1c) if handle else 0))

        emu.memory.register_exec(0x0200C4D0, capture_pitch)
        emu.savestate.load_file(str(args.state.resolve()))
        emu.volume_set(0)
        run_frames(emu, 8)
        mem = emu.memory.unsigned
        assert 0x02000000 <= scene[0] < 0x02400000
        if mem.read_long(scene[0] + 0x118C):
            press(emu, Keys.KEY_B, hold=8, after=240)
            assert not mem.read_long(scene[0] + 0x118C)

        tiles = {}
        for col in range(10):
            for row in range(5):
                index = tile_index(col, row)
                tile = mem.read_long(scene[0] + 0xBE8 + index * 4)
                assert tile and mem.read_long(tile) == TILE_VTABLE
                tiles[index] = tile
                if args.ram_columns and col >= args.ram_columns:
                    emu.memory.write_long(tile + 8, 0)
                    emu.memory.write_long(tile + 0x90, 0)
        sides = {
            index: mem.read_long(scene[0] + 0xF08 + (index - 25) * 4)
            for index in range(25, 29)
        }
        assert all(sides.values())

        locked_index = None
        if args.simulate_locked:
            locked_index = next(
                (index for index in tiles if position(index)[1] == 0
                 and mem.read_long(tiles[index] + 8)), None
            )
            assert locked_index is not None, 'No available first-row tile to lock'
            emu.memory.write_long(tiles[locked_index] + 8, 0)
            emu.memory.write_long(tiles[locked_index] + 0x90, 1)

        def visible(index: int) -> bool:
            tile = tiles[index]
            return bool(mem.read_long(tile + 8) or mem.read_long(tile + 0x90))

        columns = [col for col in range(10)
                   if any(visible(tile_index(col, row)) for row in range(5))]
        assert len(columns) == args.expected_columns, columns
        visited = {mem.read_long(CURSOR)}
        seen_views: set[int] = set()
        perfect_verified = 0

        def expected(index: int, key: int) -> int:
            col, row = position(index)
            if key in (Keys.KEY_UP, Keys.KEY_DOWN):
                step = -1 if key == Keys.KEY_UP else 1
                limit = 4 if col < 0 else 5
                for other_row in range(row + step, limit if step > 0 else -1, step):
                    if col < 0:
                        return 25 + other_row
                    next_index = tile_index(col, other_row)
                    if visible(next_index):
                        return next_index
                return index
            step = -1 if key == Keys.KEY_LEFT else 1
            for next_col in range(col + step, 10 if step > 0 else -1, step):
                if next_col not in columns:
                    continue
                if visible(tile_index(next_col, row)):
                    return tile_index(next_col, row)
                for other_row in range(5):
                    if visible(tile_index(next_col, other_row)):
                        return tile_index(next_col, other_row)
            if step < 0 and col >= 0:
                return 25 + min(row, 3)
            return index

        def move(key: int) -> int:
            nonlocal perfect_verified
            before = mem.read_long(CURSOR)
            target = expected(before, key)
            sounds.clear()
            native_cues.clear()
            pitches.clear()
            press(emu, key, hold=4, after=24)
            actual = mem.read_long(CURSOR)
            assert actual == target, (key, before, target, actual, sounds,
                                      mem.read_long(scene[0] + 0x118C),
                                      emu.memory.register_arm9.pc)
            assert actual != 29
            assert mem.read_long(POINTER) == (sides[actual] if 25 <= actual <= 28
                                               else tiles[actual])
            cues = CURSOR_CUES.intersection(sounds)
            raised = [(handle, pitch) for handle, pitch, previous in pitches
                      if previous == 0x7f and pitch == previous + 0x40]
            if actual == before:
                assert not cues, ('Sound at boundary', key, before, sounds)
                assert not raised, ('Perfect cue at boundary', key, before, pitches)
            elif 25 <= actual <= 28:
                assert cues == {0x29}, ('No distinct extras cue', key, actual, sounds)
                assert not raised, ('Perfect cue on extras', actual, pitches)
            else:
                assert GAME_CUES.intersection(cues), ('No game cue', key, actual, sounds)
                assert 0x29 not in cues, ('Extras cue played on a game', actual, sounds)
                selected_cues = [active for _, index, active in native_cues
                                 if index == actual]
                assert selected_cues, ('No native cursor cue', actual, native_cues)
                assert bool(raised) == selected_cues[-1], (
                    'Perfect pitch mismatch', actual, native_cues, pitches
                )
                if raised:
                    assert len(raised) == 1 and raised[0][0] == mem.read_long(
                        mem.read_long(scene[0] + 8) + 0x5C
                    ), ('Pitch did not reach the native cursor sound', raised)
                    perfect_verified += 1
                if actual == locked_index:
                    assert any((previous, pitch) == (0x7f, 0x3f)
                               for _, pitch, previous in pitches), (
                        'No distinct locked-game pitch', actual, sounds, pitches
                    )
                game_state = mem.read_long(0x0228F204)
                stage_col = mem.read_long(tiles[actual] + 0xA0)
                view = mem.read_short(game_state + 0xA8)
                assert view == 5 - max(0, stage_col - 5), (actual, view, stage_col)
                seen_views.add(view)
            assert all(handle == 0 or 0x02000000 <= handle < 0x02400000
                       for handle, _, _ in pitches), ('Invalid audio handle', pitches)
            visited.add(actual)
            return actual

        for _ in range(5):
            move(Keys.KEY_UP)
        move(Keys.KEY_UP)
        for _ in range(10):
            move(Keys.KEY_LEFT)
        assert position(mem.read_long(CURSOR))[0] == -1
        move(Keys.KEY_LEFT)
        for _ in range(4):
            move(Keys.KEY_UP)
        for _ in range(4):
            move(Keys.KEY_DOWN)
        move(Keys.KEY_DOWN)
        for _ in range(len(columns)):
            assert position(move(Keys.KEY_RIGHT))[0] in columns
            for _ in range(5):
                move(Keys.KEY_DOWN)
            move(Keys.KEY_DOWN)
            for _ in range(5):
                move(Keys.KEY_UP)
            move(Keys.KEY_UP)
        move(Keys.KEY_RIGHT)
        for _ in range(len(columns)):
            move(Keys.KEY_LEFT)
        assert position(mem.read_long(CURSOR))[0] == -1
        assert len(visited.intersection(tiles)) == sum(visible(i) for i in tiles), (
            len(visited.intersection(tiles)), sum(visible(i) for i in tiles)
        )
        if args.expect_natural_perfect:
            assert perfect_verified, 'Natural Perfect target was never tested'

        if locked_index is not None:
            for _ in range(4):
                move(Keys.KEY_UP)
            while position(mem.read_long(CURSOR))[0] < position(locked_index)[0]:
                move(Keys.KEY_RIGHT)
            assert mem.read_long(CURSOR) == locked_index
            sounds.clear()
            press(emu, Keys.KEY_A, hold=8, after=60)
            assert 0x36 in sounds and not mem.read_long(scene[0] + 0x118C), sounds
            print(f'locked_visible={locked_index} a=rejected sounds={sounds}')

        print(f'spatial_game_select=ok columns={columns} '
              f'tiles={len(visited.intersection(tiles))} '
              f'perfect_cues={perfect_verified} views={sorted(seen_views)}')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
