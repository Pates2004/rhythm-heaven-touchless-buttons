from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import Image, ImageChops

from build_touchless_buttons import overlay_info
from test_button_flow import changed_pixels, flick_touch, identify_overlay, press, run_frames


def has_try_again_letters(image: Image.Image) -> bool:
    return sum(
        image.getpixel((x, y)) == (0, 0, 248)
        for y in range(120, 175) for x in range(24, 60)
    ) >= 100


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Test a real Built to Scale result with buttons or control touch.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('tutorial_state', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--periods', nargs='+', type=int, default=[0, 24, 32, 40, 48])
    parser.add_argument(
        '--button', choices=('a', 'b', 'x', 'y', 'left', 'right', 'touch'), default='x'
    )
    parser.add_argument('--phase', type=int, default=0)
    parser.add_argument('--skip-settle', type=int, default=180)
    parser.add_argument('--start-state', type=Path)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--expected-result', type=Path)
    parser.add_argument('--require-clear', action='store_true')
    parser.add_argument('--hold', type=int, default=18)
    parser.add_argument('--frame-limit', type=int, default=8400)
    args = parser.parse_args()
    if (
        args.hold <= 0 or args.frame_limit <= 1200
        or not 0 <= args.phase < args.frame_limit or args.skip_settle < 0
    ):
        parser.error('Hold and frame limit must be positive')
    if not args.periods or (not args.baseline and args.periods[0] != 0) or any(
        period and period <= args.hold for period in args.periods
    ):
        parser.error('Supply a baseline or test no input first; periods must exceed hold')

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = rom.read_bytes()
    _, overlay_base, _, _, overlay_start, _ = overlay_info(source, 20)
    score_signature = source[overlay_start : overlay_start + 64]

    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        if args.start_state:
            start_state = args.start_state.resolve()
        else:
            emu.savestate.load_file(str(args.tutorial_state.resolve()))
            run_frames(emu, 4)
            assert 4 in {overlay for _, overlay in identify_overlay(emu, rom)}
            press(emu, Keys.KEY_SELECT, hold=8, after=args.skip_settle)
            assert 4 in {overlay for _, overlay in identify_overlay(emu, rom)}
            start_state = output.with_name(output.name + '_start.dst')
            emu.savestate.save_file(str(start_state))
        baseline = Image.open(args.baseline).convert('RGB') if args.baseline else None
        if baseline is not None:
            assert has_try_again_letters(baseline), 'Baseline must show Try Again'
        expected = (
            Image.open(args.expected_result).convert('RGB')
            if args.expected_result else None
        )
        button = {
            'a': Keys.KEY_A, 'b': Keys.KEY_B, 'x': Keys.KEY_X,
            'y': Keys.KEY_Y, 'left': Keys.KEY_LEFT, 'right': Keys.KEY_RIGHT,
            'touch': None,
        }[args.button]

        for period in args.periods:
            emu.savestate.load_file(str(start_state))
            emu.volume_set(0)
            assert 4 in {overlay for _, overlay in identify_overlay(emu, rom)}
            elapsed = 0

            def at_score() -> bool:
                return (
                    emu.memory.unsigned[overlay_base : overlay_base + 64]
                    == score_signature
                )

            while elapsed < args.frame_limit and not at_score():
                step = min(period or 240, args.frame_limit - elapsed)
                if period:
                    if elapsed == 0 and args.phase:
                        run_frames(emu, args.phase)
                        elapsed += args.phase
                        continue
                    if button is None:
                        flick_touch(emu, 128, 209, 96, after=max(0, step - 4))
                    elif step < args.hold:
                        run_frames(emu, step)
                    else:
                        press(emu, button, hold=args.hold, after=max(0, step - args.hold))
                else:
                    run_frames(emu, step)
                elapsed += step
                assert emu.is_running(), f'Emulator stopped at frame {elapsed}'

            assert at_score(), f'No score for period={period} at {elapsed} frames'
            run_frames(emu, 1200)
            assert at_score(), f'Result left the screen with period={period}'
            screenshot = emu.screenshot().convert('RGB')
            name = 'idle' if period == 0 else f'{args.button}_every_{period}_phase_{args.phase}'
            if baseline is None:
                baseline = screenshot
                assert has_try_again_letters(baseline), 'Idle result must show Try Again'
            difference = changed_pixels(baseline, screenshot)
            # Compare the fixed Try Again lettering, not variable score comments.
            try_again = not changed_pixels(
                baseline.crop((24, 120, 60, 175)),
                screenshot.crop((24, 120, 60, 175)),
            )
            mismatch = expected is not None and bool(
                ImageChops.difference(expected, screenshot).getbbox()
            )
            if mismatch or (expected is None and (difference or period == 0)):
                screenshot.save(output.with_name(output.name + f'_{name}.png'))
            if expected is not None:
                assert not mismatch, f'{name}: touch and button results differ'
            if args.require_clear and period:
                assert not try_again, f'{name}: actual result is Try Again'
            print(
                f'case={name} input_frames={elapsed} '
                f'difference_from_idle={difference} try_again={try_again} '
                f'overlay={identify_overlay(emu, rom)[:2]}',
                flush=True,
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
