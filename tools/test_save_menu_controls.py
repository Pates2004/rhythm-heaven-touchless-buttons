from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import ImageChops

from test_button_flow import press, run_frames, touch


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C
SAVE_UPDATE = 0x02288290
SOUND_PLAY = 0x0200C320


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--visual-output", type=Path)
    parser.add_argument("--state-output", type=Path)
    parser.add_argument("--grid-state", type=Path)
    parser.add_argument("--confirmation-state", type=Path)
    parser.add_argument("--skip-visual-check", action="store_true")
    parser.add_argument("--allow-invisible-confirmation", action="store_true")
    args = parser.parse_args()

    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    updates = [0]
    sounds: list[tuple[int, int]] = []
    sound_callers: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            updates[0] += 1

        def capture_sound(_address: int, _size: int) -> None:
            regs = emu.memory.register_arm9
            sounds.append((regs.r0 & 0xFFFFFFFF, regs.r1 & 0xFFFFFFFF))
            sound_callers.append(regs.lr & 0xFFFFFFFF)

        emu.memory.register_exec(SAVE_UPDATE, capture_scene)
        emu.memory.register_exec(SOUND_PLAY, capture_sound)

        for _ in range(2400):
            emu.cycle(with_joystick=False)
            title = emu.memory.unsigned.read_long(TITLE_POINTER)
            if not 0x02000000 <= title < 0x02400000:
                title = TITLE
            if (
                emu.memory.unsigned.read_long(title + 0xBB4) == 1
                and emu.memory.unsigned.read_long(title + 0xC0C) != 0
            ):
                break
        else:
            raise RuntimeError("Title prompt did not become ready")

        run_frames(emu, 180)
        press(emu, Keys.KEY_A, Keys.KEY_B, after=360)
        assert emu.is_running(), "Emulator stopped while opening the save menu"
        assert 0x02000000 <= scene[0] < 0x02400000, "Save scene was not found"

        mem = emu.memory.unsigned
        assert not mem.read_long(0x0203812C) & 0x20000, (
            'The title-only chord suppression leaked into Save Select'
        )

        def state() -> int:
            return mem.read_long(scene[0] + 0xBB4)

        def slot_cursor() -> int:
            return mem.read_long(scene[0] + 0xC60)

        def item_cursor() -> int:
            return mem.read_long(scene[0] + 0xC84)

        assert state() == 0, f"Unexpected initial save-menu state: {state()}"

        def verify_focus(before, label: str) -> None:
            after = emu.screenshot().convert('RGB')
            lower = (0, 192, 256, 384)
            if args.visual_output:
                output = args.visual_output.resolve()
                output.parent.mkdir(parents=True, exist_ok=True)
                before.save(output.with_name(output.name + f'_{label}_before.png'))
                after.save(output.with_name(output.name + f'_{label}_after.png'))
            if not args.skip_visual_check and not (
                label == 'confirmation' and args.allow_invisible_confirmation
            ):
                assert ImageChops.difference(
                    before.convert('RGB').crop(lower), after.crop(lower)
                ).getbbox(), f'{label} does not show a visual change'

        if args.state_output:
            destination = args.state_output.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))

        slot_moves = (
            (Keys.KEY_UP, 0, False),
            (Keys.KEY_LEFT, 0, False),
            (Keys.KEY_DOWN, 1, True),
            (Keys.KEY_DOWN, 2, True),
            (Keys.KEY_RIGHT, 2, False),
            (Keys.KEY_UP, 1, True),
            (Keys.KEY_UP, 0, True),
        )
        for key, expected, moved in slot_moves:
            before_sounds = len(sounds)
            previous = emu.screenshot() if key == Keys.KEY_DOWN and moved else None
            press(emu, key)
            if previous is not None:
                verify_focus(previous, 'slot')
            assert slot_cursor() == expected
            assert ((0, 0x29) in sounds[before_sounds:]) == moved, (
                f'Slot boundary sound mismatch: {key}/{expected}/{moved}'
            )

        before_sounds = len(sounds)
        press(emu, Keys.KEY_A, after=180)
        assert state() == 4, f"A did not open the name grid: state={state()}"
        assert (0, 0x24) in sounds[before_sounds:], 'Missing save confirm cue'
        if args.grid_state:
            destination = args.grid_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))

        before_sounds = len(sounds)
        press(emu, Keys.KEY_B, after=240)
        assert state() == 0, f"B did not return to save slots: state={state()}"
        assert (0, 0x23) in sounds[before_sounds:], 'Missing save cancel cue'

        press(emu, Keys.KEY_A, after=180)
        assert state() == 4
        # Re-entering the native grid can restore position 1.
        assert item_cursor() in (0, 1), f'Grid entry cursor is {item_cursor()}'
        if item_cursor() == 1:
            before_sounds = len(sounds)
            press(emu, Keys.KEY_LEFT)
            assert item_cursor() == 0 and (0, 0x29) in sounds[before_sounds:]
        item_moves = (
            (Keys.KEY_LEFT, 0, False),
            (Keys.KEY_UP, 0, False),
            (Keys.KEY_RIGHT, 1, True),
            (Keys.KEY_DOWN, 4, True),
            (Keys.KEY_LEFT, 3, True),
            (Keys.KEY_UP, 0, True),
        )
        for key, expected, moved in item_moves:
            before_sounds = len(sounds)
            previous = emu.screenshot() if key == Keys.KEY_RIGHT and moved else None
            press(emu, key)
            if previous is not None:
                verify_focus(previous, 'grid')
            assert item_cursor() == expected
            assert ((0, 0x29) in sounds[before_sounds:]) == moved, (
                f'Name-grid boundary sound mismatch: {key}/{expected}/{moved}; '
                f'sounds={sounds[before_sounds:]} '
                f'callers={[hex(lr) for lr in sound_callers[before_sounds:]]}'
            )

        for _ in range(4):
            press(emu, Keys.KEY_DOWN)
        for _ in range(2):
            press(emu, Keys.KEY_RIGHT)
        assert item_cursor() == 14
        for key in (Keys.KEY_RIGHT, Keys.KEY_DOWN):
            before_sounds = len(sounds)
            press(emu, key)
            assert item_cursor() == 14
            assert (0, 0x29) not in sounds[before_sounds:]
        for _ in range(2):
            press(emu, Keys.KEY_LEFT)
        for _ in range(4):
            press(emu, Keys.KEY_UP)
        assert item_cursor() == 0

        press(emu, Keys.KEY_A, after=180)
        assert state() == 6, f"A did not open confirmation: state={state()}"
        if args.visual_output:
            output = args.visual_output.resolve()
            emu.screenshot().save(output.with_name(output.name + '_confirmation_idle.png'))
        if args.confirmation_state:
            destination = args.confirmation_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))

        before_updates = updates[0]
        press(emu, Keys.KEY_B, after=240)
        assert state() == 4, f"B did not cancel confirmation: state={state()}"
        assert updates[0] - before_updates > 200, (
            'Save scene stopped updating after cancelling confirmation'
        )
        if args.visual_output:
            output = args.visual_output.resolve()
            emu.screenshot().save(output.with_name(output.name + '_after_cancel.png'))

        press(emu, Keys.KEY_A, after=180)
        assert state() == 6, f'Confirmation did not reopen: state={state()}'
        previous = emu.screenshot()
        press(emu, Keys.KEY_LEFT)
        verify_focus(previous, 'confirmation')
        assert item_cursor() == 0, "Left did not select Yes"
        before_sounds = len(sounds)
        press(emu, Keys.KEY_LEFT)
        assert item_cursor() == 0 and (0, 0x29) not in sounds[before_sounds:]
        before_updates = updates[0]
        press(emu, Keys.KEY_B, after=240)
        assert state() == 4 and updates[0] - before_updates > 200, (
            'Save scene stopped after B with Yes selected'
        )
        press(emu, Keys.KEY_A, after=180)
        assert state() == 6, 'Confirmation did not reopen after B on Yes'
        press(emu, Keys.KEY_RIGHT)
        assert item_cursor() == 1, "Right did not select No"
        press(emu, Keys.KEY_LEFT)
        press(emu, Keys.KEY_A, after=600)
        assert emu.is_running(), "Emulator stopped after confirming the save"
        assert state() != 6, "A did not confirm the selected save option"

        print(
            "save_menu_controls=ok "
            f"scene=0x{scene[0]:08x} sounds={len(sounds)} final_state={state()}"
        )
        if args.state_output:
            emu.savestate.load_file(str(args.state_output.resolve()))
            emu.volume_set(0)
            run_frames(emu, 4)
            press(emu, Keys.KEY_DOWN, after=30)
            assert state() == 0 and slot_cursor() == 1
            touch(emu, 60, 90, hold=8, after=180)
            assert state() == 4, 'Physical touch did not select the third slot'
            press(emu, Keys.KEY_B, after=240)
            assert state() == 0
            press(emu, Keys.KEY_A, after=180)
            assert state() == 4, 'Buttons stopped working after physical touch'
            print('save_touch_and_buttons=ok', flush=True)
        if args.confirmation_state:
            emu.savestate.load_file(str(args.confirmation_state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 10)
            before_updates = updates[0]
            touch(emu, 48, 144, hold=8, after=240)
            assert state() == 4 and updates[0] - before_updates > 200, (
                'Touch No did not return to the name grid'
            )
            emu.savestate.load_file(str(args.confirmation_state.resolve()))
            emu.volume_set(0)
            run_frames(emu, 10)
            press(emu, Keys.KEY_LEFT, after=30)
            assert item_cursor() == 0
            touch(emu, 48, 58, hold=8, after=600)
            assert state() != 6 and emu.is_running(), (
                'Touch Yes did not create the save after D-pad focus'
            )
            print('confirmation_touch_no_yes=ok', flush=True)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
