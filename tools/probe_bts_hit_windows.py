from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME
from PIL import Image, ImageDraw

from test_button_flow import changed_pixels, press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare early Built to Scale flicks at the same gameplay frame.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('start_state', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--snapshot', type=int, default=710)
    parser.add_argument(
        '--targets', type=int, nargs='+', default=[590, 596, 602, 608, 614, 620, 626]
    )
    args = parser.parse_args()
    if args.snapshot < max(args.targets) + 18 or min(args.targets) < 0:
        parser.error('Snapshot must be after all flicks')

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        montage = Image.new('RGB', (384 * 4, 256 * ((len(args.targets) + 4) // 4)))
        pen = ImageDraw.Draw(montage)
        baseline = None
        for index, target in enumerate([None, *args.targets]):
            emu.savestate.load_file(str(args.start_state.resolve()))
            emu.volume_set(0)
            if target is None:
                run_frames(emu, args.snapshot)
            else:
                run_frames(emu, target)
                press(emu, Keys.KEY_X, hold=18, after=args.snapshot - target - 18)
            screenshot = emu.screenshot().convert('RGB')
            assert emu.is_running(), f'Emulator stopped at target={target}'
            if baseline is None:
                baseline = screenshot
            diff = changed_pixels(baseline, screenshot)
            label = 'idle' if target is None else f'x@{target}'
            print(f'{label} changed_pixels_at_{args.snapshot}={diff}', flush=True)
            x, y = index % 4 * 384, index // 4 * 256
            rotated = screenshot.crop((0, 0, 256, 192)).rotate(90, expand=True)
            montage.paste(rotated, (x, y))
            pen.text((x + 4, y + 4), f'{label} diff={diff}', fill='red')
        montage.save(output)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
