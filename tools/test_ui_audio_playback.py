from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Verify actual UI sequence playback, not just sound API calls.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('occupied_save', type=Path)
    parser.add_argument('--occupied-options', type=Path)
    parser.add_argument('--empty-save', type=Path)
    parser.add_argument('--game-select', type=Path)
    parser.add_argument('--medal-menu', type=Path)
    parser.add_argument('--medal-list', type=Path, action='append')
    parser.add_argument('--reading-menu', type=Path)
    parser.add_argument('--music-menu', type=Path)
    parser.add_argument('--minigame', type=Path)
    parser.add_argument('--check-title', action='store_true')
    args = parser.parse_args()

    emu = DeSmuME()
    events: list[dict[str, int]] = []
    pitches: list[tuple[int, int, int]] = []
    game_scene = [0]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            0x0228acac,
            lambda _address, _size: game_scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xffffffff
            ),
        )

        def play(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            events.append({'id': regs.r1 & 0xffffffff, 'bank': 0,
                           'started': 0, 'handle': 0})

        def bank(_address: int, _size: int) -> None:
            if events:
                events[-1]['bank'] = emu.memory.register_arm9.r0 & 0xffffffff

        def start(_address: int, _size: int) -> None:
            if events:
                events[-1]['started'] += 1

        def returned(_address: int, _size: int) -> None:
            if events:
                events[-1]['handle'] = emu.memory.register_arm9.r4 & 0xffffffff

        def pitch_written(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            handle = regs.r0 & 0xffffffff
            if 0x02000000 <= handle < 0x02400000:
                pitches.append((handle, regs.r1 & 0xffffffff,
                                emu.memory.unsigned.read_long(handle + 0x1c)))

        emu.memory.register_exec(0x0200c320, play)
        emu.memory.register_exec(0x02029f58, bank)
        emu.memory.register_exec(0x0202a14c, start)
        emu.memory.register_exec(0x0200c340, returned)
        emu.memory.register_exec(0x0200c4d8, pitch_written)

        def load(state: Path) -> None:
            emu.savestate.load_file(str(state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 25)
            events.clear()
            pitches.clear()

        def audible(sound_id: int) -> dict[str, int]:
            matching = [event for event in events if event['id'] == sound_id]
            assert matching, f'No sound API call for 0x{sound_id:02x}'
            played = [event for event in matching
                      if event['bank'] != 0 and event['started'] != 0]
            assert played, f'Silent 0x{sound_id:02x} call: {matching}'
            return played[0]

        if args.check_title:
            for _ in range(2400):
                emu.cycle(with_joystick=False)
                title = emu.memory.unsigned.read_long(0x0205320c)
                if (0x02000000 <= title < 0x02400000
                        and emu.memory.unsigned.read_long(title + 0xbb4) == 1
                        and emu.memory.unsigned.read_long(title + 0xc0c)):
                    break
            else:
                raise AssertionError('Title prompt did not become ready')
            run_frames(emu, 180)
            events.clear()
            press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=120)
            audible(0x3b)
            print('title_ab=slide_cue_played')

        if args.empty_save:
            load(args.empty_save)
            press(emu, Keys.KEY_DOWN, hold=8, after=40)
            audible(0x29)
            events.clear()
            press(emu, Keys.KEY_A, hold=8, after=180)
            audible(0x24)
            events.clear()
            press(emu, Keys.KEY_RIGHT, hold=8, after=40)
            audible(0x29)
            print('empty_save_slots_and_name_grid=played')

        save_state = args.occupied_save
        for key, sound_id in ((Keys.KEY_DOWN, 0x29), (Keys.KEY_A, 0x24),
                              (Keys.KEY_B, 0x23)):
            load(args.occupied_options if key == Keys.KEY_B
                 and args.occupied_options else save_state)
            manager = emu.memory.unsigned.read_long(0x022786b0)
            press(emu, key, hold=8, after=40)
            result = audible(sound_id)
            assert emu.memory.unsigned.read_long(0x022786b0) == manager, (
                'UI sound did not restore the previous audio manager'
            )
            print(f'save_{key}=played id=0x{sound_id:02x} '
                  f'bank=0x{result["bank"]:08x}')

        load(save_state)
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=30)
        assert emu.memory.unsigned.read_long(0x0203812c) & 0x8000
        locked = audible(0x23)
        assert (locked['handle'], 0x40, 0x40) in pitches, (
            f'Lock sound pitch was not raised by one semitone: {pitches}'
        )
        print('touch_lock=played pitch=+0x40')

        events.clear()
        pitches.clear()
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=30)
        assert not emu.memory.unsigned.read_long(0x0203812c) & 0x8000
        unlocked = audible(0x23)
        assert not any(handle == unlocked['handle'] and pitch == 0x40
                       for handle, pitch, _ in pitches), (
            'Unlock must keep the original pitch'
        )
        print('touch_unlock=played original_pitch')

        if args.game_select:
            load(args.game_select)
            assert game_scene[0], 'Game Select scene is not loaded'
            if emu.memory.unsigned.read_long(game_scene[0] + 0x118c):
                press(emu, Keys.KEY_B, hold=8, after=240)
            events.clear()
            press(emu, Keys.KEY_RIGHT, hold=8, after=40)
            cursor = next((event for event in events
                           if event['id'] == 0x35
                           and event['bank'] and event['started']), None)
            assert cursor is not None, f'No Game Select movement cue: {events}'
            assert [event['id'] for event in events] == [0x35], (
                f'Game Select played duplicate or unrelated cues: {events}'
            )
            print('game_select=movement_cursor_played_without_duplicate')
            press(emu, Keys.KEY_LEFT, hold=8, after=40)
            events.clear()
            press(emu, Keys.KEY_LEFT, hold=8, after=40)
            audible(0x29)
            assert [event['id'] for event in events] == [0x29], (
                f'Extras played duplicate or unrelated cues: {events}'
            )
            print('game_select_extras=distinct_cursor_played_without_duplicate')
            press(emu, Keys.KEY_RIGHT, hold=8, after=40)
            events.clear()
            press(emu, Keys.KEY_A, hold=8, after=180)
            audible(0x24)
            print('game_select_confirmation=played')

        if args.medal_menu:
            load(args.medal_menu)
            press(emu, Keys.KEY_DOWN, hold=8, after=120)
            audible(0x29)
            print('medal_corner_cursor=played')

        for name, state, cue in (('reading', args.reading_menu, 0x29),
                                 ('music', args.music_menu, 0x29)):
            if state:
                load(state)
                press(emu, Keys.KEY_DOWN, hold=8, after=60)
                audible(cue)
                assert 0x35 not in (event['id'] for event in events), events
                print(f'{name}_list_cursor=played')
        for index, state in enumerate(args.medal_list or []):
            load(state)
            press(emu, Keys.KEY_DOWN, hold=8, after=60)
            audible(0x35)
            assert 0x29 not in (event['id'] for event in events), events
            print(f'medal_list_{index}_cursor=game_cue_played')

        if args.minigame:
            load(args.minigame)
            press(emu, Keys.KEY_SELECT, hold=8, after=180)
            press(emu, Keys.KEY_START, hold=8, after=30)
            assert emu.memory.unsigned.read_long(0x02264b54 + 0x54) & 2, (
                'Native pause screen did not open'
            )
            events.clear()
            press(emu, Keys.KEY_RIGHT, hold=8, after=30)
            audible(0x29)
            assert [event['id'] for event in events] == [0x29], (
                'Pause navigation played an extra Game Select cue', events
            )
            print('pause_cursor=save_style_played')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
