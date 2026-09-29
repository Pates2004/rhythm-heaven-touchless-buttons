from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from build_touchless_buttons import arm9_offset
from disasm_nds import added_arm9_autoload, overlay_data
from test_button_flow import identify_overlay, press, run_frames, touch


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check in-game text A, Touchless actions, and isolated pitch cues.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_select', type=Path)
    parser.add_argument('game_text', type=Path)
    parser.add_argument('--other-games', type=Path, nargs='*', default=[])
    parser.add_argument('--flick-start', type=Path)
    parser.add_argument('--practice-state', type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve()
    candidate = rom.read_bytes()
    base = (Path(__file__).resolve().parents[1] / 'Rhythm Heaven Touchless.nds').read_bytes()
    original_audio = slice(arm9_offset(0x02014520), arm9_offset(0x02014588))
    assert candidate[original_audio] == base[original_audio], (
        'Native game audio was changed'
    )
    assert overlay_data(candidate, 65)[1] == overlay_data(base, 65)[1], (
        'Built to Scale minigame code was changed'
    )
    extension_base, extension = added_arm9_autoload(candidate)
    audio_flag = extension_base + len(extension) - 4

    emu = DeSmuME()
    world = [0]
    select = [0]
    sounds: list[int] = []
    pitches: list[tuple[int, int, int]] = []
    native_arguments: list[tuple[int, int]] = []
    events: list[tuple[int, int, int, int]] = []
    touch_states: list[tuple[int, int, int, int]] = []
    capture_touch_state = [False]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        memory = emu.memory.unsigned

        def capture_world(_address: int, _size: int) -> None:
            world[0] = emu.memory.register_arm9.r0 & 0xffffffff

        def capture_select(_address: int, _size: int) -> None:
            select[0] = emu.memory.register_arm9.r0 & 0xffffffff

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xffffffff)

        def capture_pitch(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            handle = regs.r0 & 0xffffffff
            pitches.append((handle, regs.r1 & 0xffffffff,
                            memory.read_long(handle + 0x1c) if handle else 0))

        def capture_native(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            native_arguments.append((regs.r2 & 0xffffffff,
                                     memory.read_long(regs.r13 & 0xffffffff)))

        def capture_event(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            stack = regs.r13 & 0xffffffff
            events.append((regs.r0 & 0xffffffff, memory.read_short(stack),
                           memory.read_short(stack + 2), memory.read_short(stack + 4)))

        def capture_state(_address: int, _size: int) -> None:
            if capture_touch_state[0]:
                regs = emu.memory.register_arm9
                address = regs.r0 & 0xffffffff
                touch_states.append((regs.r1 & 0xffffffff,
                                     memory.read_long(address + 0x18),
                                     memory.read_short(address + 0x2c),
                                     memory.read_short(address + 0x2e)))

        emu.memory.register_exec(0x02280018, capture_world)
        emu.memory.register_exec(0x0228acac, capture_select)
        emu.memory.register_exec(0x0200c320, capture_sound)
        emu.memory.register_exec(0x0200c4d0, capture_pitch)
        emu.memory.register_exec(0x02014520, capture_native)
        emu.memory.register_exec(0x02006418, capture_event)
        emu.memory.register_exec(0x02005ebc, capture_state)

        def load(state: Path) -> None:
            world[0] = 0
            select[0] = 0
            emu.savestate.load_file(str(state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 8)
            sounds.clear()
            pitches.clear()
            events.clear()
            native_arguments.clear()

        def white_text() -> bool:
            return bool(world[0] and memory.read_long(world[0] + 0x138))

        load(args.game_text)
        assert white_text() and {4, 65}.issubset(
            {overlay for _, overlay in identify_overlay(emu, rom)[:3]}
        ), 'Expected the first white Built to Scale dialog'
        start = emu.screenshot().crop((190, 0, 256, 190))
        press(emu, Keys.KEY_A, Keys.KEY_B, hold=2, after=125)
        assert 0x2f not in sounds and white_text(), 'A+B must not advance dialog'
        sounds.clear()
        press(emu, Keys.KEY_B, hold=2, after=125)
        assert 0x2f not in sounds and white_text(), 'B must not advance dialog'

        load(args.game_text)
        button_text = []
        for index in range(3):
            sounds.clear()
            press(emu, Keys.KEY_A, hold=2, after=125)
            assert 0x2f in sounds and 0x30 in sounds, (
                'A missed a native dialog cue', index, sounds
            )
            button_text.append(emu.screenshot().crop((190, 0, 256, 190)))
            assert white_text() == (index < 2), (
                'Dialog did not stop before interactive practice', index
            )
        assert button_text[0].tobytes() != start.tobytes(), (
            'A did not visibly advance the first dialog'
        )
        sounds.clear()
        events.clear()
        press(emu, Keys.KEY_A, hold=2, after=60)
        assert (1, 128, 96, 1) in events, 'A stopped sending a gameplay tap'
        assert not white_text() and 0x2f not in sounds, (
            'A advanced dialog during interactive practice', sounds
        )
        print('built_to_scale_a=three_native_text_advances_then_gameplay_tap')

        load(args.game_text)
        for index, expected in enumerate(button_text):
            sounds.clear()
            touch(emu, 128, 96, hold=2, after=125)
            assert 0x2f in sounds and 0x30 in sounds
            assert emu.screenshot().crop((190, 0, 256, 190)).tobytes() == expected.tobytes(), (
                'A and touch rendered different dialog content', index
            )
        print('built_to_scale_original_touch=preserved')

        load(args.game_text)
        press(emu, Keys.KEY_L, Keys.KEY_R, hold=8, after=35)
        assert memory.read_long(0x0203812c) & 0x8000
        assert 0x23 in sounds and any(pitch - previous == 0x40
                                      for _, pitch, previous in pitches), (
            'Touch lock did not retain its raised cue', sounds, pitches
        )
        sounds.clear()
        touch(emu, 128, 96, hold=2, after=125)
        assert white_text() and 0x2f not in sounds, 'Touch lock leaked physical input'
        sounds.clear()
        press(emu, Keys.KEY_A, hold=2, after=125)
        assert white_text() and 0x2f in sounds, (
            'Touch lock also blocked the button dialog advance'
        )
        print('touch_lock=physical_touch_blocked_button_dialog_works')

        for state in args.other_games:
            load(state)
            assert white_text(), f'{state.stem} has no white dialog at its fixture frame'
            press(emu, Keys.KEY_A, hold=2, after=125)
            button_result = (memory.read_long(world[0] + 0x13c), list(sounds))
            load(state)
            touch(emu, 128, 96, hold=2, after=125)
            touch_result = (memory.read_long(world[0] + 0x13c), list(sounds))
            assert button_result == touch_result and 0x2f in sounds, (
                f'{state.stem} A did not match real text touch',
                button_result, touch_result
            )
            print(f'{state.stem}=native_dialog_by_button_and_touch')
        if args.flick_start:
            load(args.flick_start)
            for _ in range(3):
                if not white_text():
                    break
                press(emu, Keys.KEY_A, hold=2, after=125)
            assert not white_text(), 'Flick fixture did not reach interactive practice'
            assert memory.read_long(audio_flag) == 0, (
                'Game Select cursor sound substitution leaked into practice'
            )
            assert args.practice_state, 'Provide --practice-state for paired flick sampling'
            practice = args.practice_state.resolve()
            practice.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(practice))
            load(practice)
            touch_states.clear()
            capture_touch_state[0] = True
            run_frames(emu, 22)
            capture_touch_state[0] = False
            idle = list(touch_states)
            load(practice)
            sounds.clear()
            pitches.clear()
            events.clear()
            touch_states.clear()
            capture_touch_state[0] = True
            press(emu, Keys.KEY_X, hold=18, after=4)
            capture_touch_state[0] = False
            assert touch_states != idle, 'X did not change the native Touchless state'
            assert not any(pitch == 0x40 for _, pitch, _ in pitches), (
                'A Perfect cursor pitch leaked into practice flick', pitches
            )
            load(practice)
            press(emu, Keys.KEY_B, hold=8, after=60)
            assert 0x02 in sounds and all(pitch == 0 for _, pitch, _ in pitches), (
                'Practice B inherited the menu wrapper pitch', sounds, pitches
            )
            assert native_arguments and all(value == 0 for _, value in native_arguments), (
                'Practice B passed a nonzero stack pitch to the native player',
                native_arguments
            )
            print('built_to_scale_practice_flick=touch_state_changes_without_perfect_pitch')

        load(args.game_select)
        assert select[0], 'No Game Select scene'
        if memory.read_long(select[0] + 0x118c):
            press(emu, Keys.KEY_B, hold=8, after=240)
        sounds.clear()
        pitches.clear()
        native_arguments.clear()
        touch(emu, 64, 96, hold=8, after=60)
        assert 0x35 in sounds and 0x36 in sounds, (
            'Physical touch did not play the native game tile cues', sounds
        )
        assert native_arguments and all(value == 0 for _, value in native_arguments), (
            'Physical Game Select touch passed a nonzero stack pitch', native_arguments
        )
        assert pitches and all(pitch == 0 for _, pitch, _ in pitches), (
            'Physical Game Select touch raised its cues', pitches
        )
        print('game_select_physical_touch=native_pitch_preserved')

        load(args.game_select)
        if memory.read_long(select[0] + 0x118c):
            press(emu, Keys.KEY_B, hold=8, after=240)
        source = memory.read_long(0x0228f20c)
        target = source + 5
        tile = memory.read_long(select[0] + 0xbe8 + target * 4)
        assert tile and memory.read_long(tile + 8), 'No playable target below cursor'
        campaign = memory.read_long(0x0228f204)
        assert campaign
        emu.memory.write_byte(campaign + 0xb8, 3)
        emu.memory.write_byte(campaign + 0xb9, memory.read_long(tile + 0x9c))
        emu.memory.write_byte(campaign + 0xba, memory.read_long(tile + 0xa0))
        run_frames(emu, 100)
        sounds.clear()
        pitches.clear()
        press(emu, Keys.KEY_DOWN, hold=4, after=30)
        assert memory.read_long(0x0228f20c) == target
        assert 0x35 in sounds and any((pitch, previous) == (0x40, 0)
                                       for _, pitch, previous in pitches), (
            'Perfect must raise only the native cursor by one semitone', pitches
        )
        assert native_arguments and all(value == 0 for _, value in native_arguments), (
            'Perfect navigation changed the native stack pitch', native_arguments
        )
        sounds.clear()
        pitches.clear()
        press(emu, Keys.KEY_A, hold=8, after=180)
        assert 0x24 in sounds and not any(pitch != 0 for _, pitch, _ in pitches), (
            'Game confirmation inherited the Perfect pitch', sounds, pitches
        )
        sounds.clear()
        pitches.clear()
        press(emu, Keys.KEY_A, hold=8, after=20)
        assert 0x29 in sounds and 0x24 in sounds
        assert pitches and all(pitch == 0 for _, pitch, _ in pitches), (
            'Game entry changed native effect pitch', pitches
        )
        assert native_arguments and all(value == 0 for _, value in native_arguments), (
            'Game entry passed a nonzero stack pitch', native_arguments
        )
        run_frames(emu, 580)
        assert 18 not in {overlay for _, overlay in identify_overlay(emu, rom)[:2]}
        assert memory.read_long(audio_flag) == 0
        assert not any(pitch == 0x40 for _, pitch, _ in pitches), (
            'Minigame entry inherited the Perfect pitch', pitches
        )
        print('perfect=relative_cursor_pitch_only_confirmation_and_game_entry_native')

        load(args.game_text)
        press(emu, Keys.KEY_SELECT, hold=8, after=180)
        sounds.clear()
        pitches.clear()
        native_arguments.clear()
        press(emu, Keys.KEY_START, hold=8, after=30)
        assert memory.read_long(0x02264b54 + 0x54) & 2, 'Pause did not open'
        assert 0x31 in sounds and pitches and all(pitch == 0 for _, pitch, _ in pitches), (
            'Opening pause raised the native effect', sounds, pitches
        )
        assert native_arguments and all(value == 0 for _, value in native_arguments), (
            'Pause opening passed a nonzero stack pitch', native_arguments
        )
        sounds.clear()
        press(emu, Keys.KEY_RIGHT, hold=8, after=30)
        assert sounds == [0x29], ('Pause did not use the save cursor cue', sounds)
        print('pause_start=native_pitch pause_cursor=save_cue')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
