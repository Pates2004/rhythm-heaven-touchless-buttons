from __future__ import annotations

import argparse
import json
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME
from PIL import Image, ImageDraw

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


MASK = 0x0203812C
CASES = (('idle', (), False), ('L', (Keys.KEY_L,), False),
         ('R', (Keys.KEY_R,), False), ('L+R', (Keys.KEY_L, Keys.KEY_R), False))
NOTE_CASES = (
    ('A', (Keys.KEY_A,), False),
    ('A+L', (Keys.KEY_A, Keys.KEY_L), False),
    ('A+R', (Keys.KEY_A, Keys.KEY_R), False),
    ('touch', (), True),
    ('touch+L', (Keys.KEY_L,), True),
    ('touch+R', (Keys.KEY_R,), True),
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check standalone guitar shoulders versus the touch-lock chord.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('tutorial_state', type=Path)
    parser.add_argument('--offsets', nargs='+', type=int, default=[0, 300])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--note-hold', action='store_true',
                        help='Compare A and real touch held during L/R note bending.')
    parser.add_argument('--stagger-shoulder', action='store_true',
                        help='Press L/R eight frames after the note has been held.')
    parser.add_argument('--image-prefix', type=Path)
    args = parser.parse_args()
    if not args.offsets or min(args.offsets) < 0:
        parser.error('Offsets must be nonnegative')
    if args.stagger_shoulder and not args.note_hold:
        parser.error('Staggered shoulder input requires --note-hold')

    emu = DeSmuME()
    records = []
    actions = (*CASES, *NOTE_CASES) if args.note_hold else CASES
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        for offset in args.offsets:
            during = {}
            after = {}
            cases = {}
            for name, keys, physical_touch in actions:
                emu.savestate.load_file(str(args.tutorial_state.resolve()))
                emu.volume_set(0)
                press(emu, Keys.KEY_SELECT, hold=8, after=180)
                run_frames(emu, offset)
                before_mask = emu.memory.unsigned.read_long(MASK)
                mask = 0
                for key in keys:
                    mask |= keymask(key)
                if physical_touch:
                    emu.input.touch_set_pos(127, 95)
                shoulder = name in ('A+L', 'A+R', 'touch+L', 'touch+R')
                if shoulder and args.stagger_shoulder:
                    note_mask = mask & ~(keymask(Keys.KEY_L) | keymask(Keys.KEY_R))
                    if note_mask:
                        emu.input.keypad_update(note_mask)
                    run_frames(emu, 8)
                    emu.input.keypad_update(mask)
                    run_frames(emu, 8)
                else:
                    if mask:
                        emu.input.keypad_update(mask)
                    run_frames(emu, 16)
                during[name] = emu.screenshot().convert('RGB')
                run_frames(emu, 16)
                if physical_touch:
                    emu.input.touch_release()
                if mask:
                    emu.input.keypad_rm_key(mask)
                run_frames(emu, 88)
                after_mask = emu.memory.unsigned.read_long(MASK)
                assert emu.is_running()
                lock_expected = bool(before_mask & 0x8000) ^ (name == 'L+R')
                assert bool(after_mask & 0x8000) == lock_expected, (
                    'Standalone shoulder unexpectedly changed the touchscreen lock'
                )
                after[name] = emu.screenshot().convert('RGB')
                cases[name] = {'mask_before': before_mask, 'mask_after': after_mask,
                               'overlays': [i for _, i in identify_overlay(
                                   emu, args.rom.resolve()
                               )[:3]]}
            for name, _, _ in actions:
                if name == 'idle':
                    continue
                cases[name]['pixels_during_hold'] = changed_pixels(
                    during['idle'], during[name]
                )
                cases[name]['pixels_from_idle'] = changed_pixels(
                    after['idle'], after[name]
                )
            if args.note_hold:
                for button, touch in (('A', 'touch'), ('A+L', 'touch+L'),
                                      ('A+R', 'touch+R')):
                    cases[button]['button_touch_pixels_during'] = changed_pixels(
                        during[button], during[touch]
                    )
            if args.image_prefix is not None:
                width, height = after['idle'].size
                image = Image.new('RGB', (width * len(actions), 22 + 2 * height),
                                  'black')
                labels = ImageDraw.Draw(image)
                for column, (name, _, _) in enumerate(actions):
                    labels.text((column * width + 4, 4), name, fill='white')
                    image.paste(during[name], (column * width, 22))
                    image.paste(after[name], (column * width, 22 + height))
                args.image_prefix.parent.mkdir(parents=True, exist_ok=True)
                image.save(args.image_prefix.with_name(
                    args.image_prefix.stem + '_offset_' + str(offset) + '.png'
                ))
            records.append({'offset': offset, 'cases': cases})
            print('offset={} L={} R={} chord={} toggle={}'.format(
                offset, cases['L']['pixels_from_idle'],
                cases['R']['pixels_from_idle'], cases['L+R']['pixels_from_idle'],
                bool(cases['L+R']['mask_after'] & 0x8000),
            ))
            if args.note_hold:
                print('  A={} A+L={} A+R={} touch={} touch+L={} touch+R={}'.format(
                    *(cases[name]['pixels_during_hold'] for name in (
                        'A', 'A+L', 'A+R', 'touch', 'touch+L', 'touch+R'
                    ))
                ))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
