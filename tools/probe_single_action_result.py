from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from build_touchless_buttons import overlay_info
from probe_game_action_effects import perform
from test_button_flow import changed_pixels, run_frames


CASES = (
    ('idle', None),
    ('rub_touch', ('rub_touch', 'rub', None, 8)),
    ('x_four', ('x_four', 'repeated', (Keys.KEY_X, 18, 4, 4), 0)),
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare natural game results after one timed input or no input.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('start_state', type=Path)
    parser.add_argument('--offset', type=int, default=590)
    parser.add_argument('--duration', type=int, default=120)
    parser.add_argument('--frame-limit', type=int, default=8400)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--image-prefix', type=Path, required=True)
    args = parser.parse_args()
    if args.offset < 0 or args.duration < 84 or args.frame_limit < 1200:
        parser.error('Offset must be nonnegative; duration >= 84 and limit >= 1200')

    rom = args.rom.resolve()
    source = rom.read_bytes()
    _, score_base, _, _, score_start, _ = overlay_info(source, 20)
    signature = source[score_start : score_start + 64]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.image_prefix.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    results = []
    baseline = None
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def at_score() -> bool:
            return emu.memory.unsigned[score_base : score_base + 64] == signature

        for name, gesture in CASES:
            emu.savestate.load_file(str(args.start_state.resolve()))
            emu.volume_set(0)
            assert not at_score(), 'The input state is already on a score screen'
            run_frames(emu, args.offset)
            if gesture is None:
                run_frames(emu, args.duration)
            else:
                perform(emu, gesture, args.duration)
            elapsed = args.offset + args.duration
            while elapsed < args.frame_limit and not at_score():
                step = min(120, args.frame_limit - elapsed)
                run_frames(emu, step)
                elapsed += step
                assert emu.is_running(), 'Emulator stopped during {}'.format(name)
            if not at_score():
                raise AssertionError('No result for {} by frame {}'.format(
                    name, args.frame_limit
                ))
            run_frames(emu, 1200)
            assert at_score(), 'Score scene vanished during {}'.format(name)
            image = emu.screenshot().convert('RGB')
            if baseline is None:
                baseline = image
            difference = changed_pixels(image, baseline)
            destination = None
            if name == 'idle' or difference:
                destination = args.image_prefix.with_name(
                    args.image_prefix.name + '_' + name + '.png'
                )
                image.save(destination)
            record = {
                'action': name, 'frames_to_score': elapsed,
                'pixels_from_idle_result': difference,
                'image_sha256': hashlib.sha256(image.tobytes()).hexdigest(),
                'image': str(destination) if destination else None,
            }
            results.append(record)
            print('{} frames={} result_diff={}'.format(name, elapsed, difference),
                  flush=True)
        args.output.write_text(json.dumps(results, indent=2) + '\n',
                               encoding='utf-8')
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
