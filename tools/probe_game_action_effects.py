from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import Image, ImageDraw

from test_button_flow import changed_pixels, identify_overlay, press, run_frames


EVENT_DISPATCH = 0x02006418
SOUND_DISPATCH = 0x0200C320
ACTION_MASK = 0x0203812C
GESTURES = (
    ('tap_a', 'button', Keys.KEY_A, 2),
    ('tap_b', 'button', Keys.KEY_B, 2),
    ('tap_touch', 'touch', (127, 95), 2),
    ('hold_a', 'button', Keys.KEY_A, 32),
    ('hold_b', 'button', Keys.KEY_B, 32),
    ('hold_touch', 'touch', (127, 95), 32),
    ('flick_x', 'button', Keys.KEY_X, 18),
    ('flick_y', 'button', Keys.KEY_Y, 18),
    ('pad_left', 'button', Keys.KEY_LEFT, 18),
    ('pad_right', 'button', Keys.KEY_RIGHT, 18),
    ('pad_up', 'button', Keys.KEY_UP, 18),
    ('pad_down', 'button', Keys.KEY_DOWN, 18),
    ('flick_touch_fast_right', 'fast_flick', (208, 96), 4),
    ('flick_touch_right', 'flick', (209, 97), 18),
    ('flick_touch_left', 'flick', (47, 97), 18),
    ('flick_touch_up', 'flick', (128, 32), 18),
    ('flick_touch_down', 'flick', (128, 160), 18),
    ('rub_touch', 'rub', None, 8),
)
PAIRS = (
    ('tap_a', 'tap_touch'), ('tap_b', 'tap_touch'),
    ('hold_a', 'hold_touch'), ('hold_b', 'hold_touch'),
    ('flick_x', 'flick_touch_fast_right'),
    ('flick_y', 'flick_touch_fast_right'),
)
REPEATED_GESTURES = (
    ('rub_touch', 'rub', None, 8),
    ('x_twice', 'repeated', (Keys.KEY_X, 18, 4, 2), 0),
    ('x_three', 'repeated', (Keys.KEY_X, 18, 4, 3), 0),
    ('x_four', 'repeated', (Keys.KEY_X, 18, 4, 4), 0),
    ('x_quick_twice', 'repeated', (Keys.KEY_X, 8, 4, 2), 0),
    ('y_three', 'repeated', (Keys.KEY_Y, 18, 4, 3), 0),
    ('a_four', 'repeated', (Keys.KEY_A, 2, 8, 4), 0),
)


def perform(emu: DeSmuME, gesture: tuple, duration: int) -> None:
    _, kind, value, hold = gesture
    if kind == 'button':
        press(emu, value, hold=hold, after=duration - hold)
    elif kind == 'touch':
        emu.input.touch_set_pos(*value)
        run_frames(emu, hold)
        emu.input.touch_release()
        run_frames(emu, duration - hold)
    elif kind == 'fast_flick':
        emu.input.touch_set_pos(127, 96)
        run_frames(emu, 2)
        emu.input.touch_set_pos(*value)
        run_frames(emu, 2)
        emu.input.touch_release()
        run_frames(emu, duration - 4)
    elif kind == 'flick':
        x, y = value
        for step in range(hold):
            emu.input.touch_set_pos(
                128 + (x - 128) * step // (hold - 1),
                97 + (y - 97) * step // (hold - 1),
            )
            run_frames(emu, 1)
        emu.input.touch_release()
        run_frames(emu, duration - hold)
    elif kind == 'rub':
        for x in (128, 176, 80, 176):
            emu.input.touch_set_pos(x, 96)
            run_frames(emu, 2)
        emu.input.touch_release()
        run_frames(emu, duration - 8)
    elif kind == 'repeated':
        key, held, pause, count = value
        spent = count * held + (count - 1) * pause
        if spent > duration:
            raise ValueError('Repeated presses exceed the sample duration')
        for index in range(count):
            press(emu, key, hold=held,
                  after=pause if index < count - 1 else duration - spent)
    else:
        raise ValueError('Unknown action kind: {}'.format(kind))


def audit_state(
    emu: DeSmuME, rom: Path, state: Path, offset: int, duration: int,
    prepared_state: Path | None = None,
    image_prefix: Path | None = None,
    gestures: tuple = GESTURES,
    comparisons: tuple = PAIRS,
    image_cases: tuple[str, ...] | None = None,
) -> dict:
    if offset < 0 or duration < 48:
        raise ValueError('The offset must be nonnegative and duration at least 48')

    images: dict[str, Image.Image] = {}
    results: dict[str, dict] = {}
    overlays: list[int] = []
    source = state
    if offset and prepared_state is not None:
        if prepared_state.resolve() == state.resolve():
            raise ValueError('Prepared state must not overwrite the input state')
        emu.savestate.load_file(str(state.resolve()))
        emu.volume_set(0)
        run_frames(emu, offset)
        overlays = [item for _, item in identify_overlay(emu, rom)[:3]]
        emu.savestate.save_file(str(prepared_state.resolve()))
        source = prepared_state
    for name, *gesture in [('idle', 'idle', None, 0), *gestures]:
        emu.savestate.load_file(str(source.resolve()))
        emu.volume_set(0)
        if emu.memory.unsigned.read_long(ACTION_MASK) & 0x8000:
            raise AssertionError('Physical touchscreen is locked in the test state')
        if source == state:
            run_frames(emu, offset)
        if not overlays:
            overlays = [item for _, item in identify_overlay(emu, rom)[:3]]

        events: Counter[tuple[int, int, int, int]] = Counter()
        sounds: Counter[int] = Counter()

        def capture_event(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            stack = registers.r13 & 0xFFFFFFFF
            memory = emu.memory.unsigned
            events[(registers.r0 & 0xFFFFFFFF,
                    memory.read_short(stack), memory.read_short(stack + 2),
                    memory.read_short(stack + 4))] += 1

        def capture_sound(_address: int, _size: int) -> None:
            sounds[emu.memory.register_arm9.r1 & 0xFFFFFFFF] += 1

        emu.memory.register_exec(EVENT_DISPATCH, capture_event)
        emu.memory.register_exec(SOUND_DISPATCH, capture_sound)
        if name == 'idle':
            run_frames(emu, duration)
        else:
            perform(emu, (name, *gesture), duration)
        assert emu.is_running(), f'Emulator stopped during {name}'
        images[name] = emu.screenshot().convert('RGB')
        results[name] = {
            'press_events': sum(count for (_, _, _, pressed), count in events.items()
                                if pressed),
            'release_events': sum(count for (_, _, _, pressed), count in events.items()
                                  if not pressed),
            'event_samples': [[result, x, y, pressed, count]
                              for (result, x, y, pressed), count in events.most_common(24)],
            'sounds': dict(sounds),
        }

    idle = images['idle']
    idle_sounds = Counter(results['idle']['sounds'])
    for name, image in images.items():
        results[name]['pixels_from_idle'] = changed_pixels(image, idle)
        sound_counts = Counter(results[name]['sounds'])
        results[name]['sounds_added'] = dict(sound_counts - idle_sounds)
        results[name]['sounds_removed'] = dict(idle_sounds - sound_counts)

    pairs = {}
    for button, touch in comparisons:
        pairs[button] = {
            'touch_case': touch,
            'button_touch_pixel_diff': changed_pixels(images[button], images[touch]),
            'touch_response_pixels': results[touch]['pixels_from_idle'],
            'button_response_pixels': results[button]['pixels_from_idle'],
            'same_sound_counts': results[button]['sounds'] == results[touch]['sounds'],
        }
    if image_prefix is not None:
        names = image_cases or (
            'idle', 'tap_a', 'tap_touch', 'flick_x',
            'flick_touch_fast_right', 'flick_touch_left',
            'pad_left', 'pad_right', 'rub_touch',
        )
        width, height = images['idle'].size
        montage = Image.new('RGB', (width * len(names), height + 22), 'black')
        labels = ImageDraw.Draw(montage)
        for column, name in enumerate(names):
            montage.paste(images[name], (column * width, 22))
            labels.text((column * width + 4, 4), name, fill='white')
        image_prefix.parent.mkdir(parents=True, exist_ok=True)
        montage.save(image_prefix.with_name(
            image_prefix.stem + '_offset_' + str(offset) + '.png'
        ))
    return {'offset': offset, 'duration': duration, 'overlays': overlays,
            'cases': results, 'pairs': pairs}


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare DS actions with physical touch at the same game frame.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('game_state', type=Path)
    parser.add_argument('--offsets', type=int, nargs='+', default=[0, 410])
    parser.add_argument('--duration', type=int, default=120)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--image-prefix', type=Path,
                        help='Save one labeled comparison image per offset.')
    parser.add_argument('--repeat-sweep', action='store_true',
                        help='Compare repeated button patterns with a physical rub.')
    args = parser.parse_args()
    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        observations = [
            audit_state(emu, rom, args.game_state, offset, args.duration,
                        image_prefix=args.image_prefix,
                        gestures=REPEATED_GESTURES if args.repeat_sweep else GESTURES,
                        comparisons=() if args.repeat_sweep else PAIRS,
                        image_cases=(('idle', *(g[0] for g in REPEATED_GESTURES))
                                     if args.repeat_sweep else None))
            for offset in args.offsets
        ]
        output.write_text(json.dumps(observations, indent=2) + '\n', encoding='utf-8')
        for entry in observations:
            print('offset={} overlays={}'.format(entry['offset'], entry['overlays']))
            for name, pair in entry['pairs'].items():
                print(
                    '  {} physical={} button={} difference={} sound_equal={}'.format(
                        name, pair['touch_response_pixels'],
                        pair['button_response_pixels'],
                        pair['button_touch_pixel_diff'], pair['same_sound_counts'],
                    )
                )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
