from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME
from PIL import ImageChops

from test_button_flow import run_frames


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scene = [0]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)

        def capture(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(0x02288290, capture)

        def load() -> int:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            run_frames(emu, 20)
            assert emu.memory.unsigned.read_long(scene[0] + 0xBB4) == 3
            return emu.memory.unsigned.read_long(scene[0] + 0xC04)

        load()
        run_frames(emu, 32)
        baseline = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        baseline.save(output.with_name(output.name + '_baseline.png'))

        obj = load()
        sprite = emu.memory.unsigned.read_long(obj + 0x70)
        current_frame = emu.memory.unsigned.read_long(sprite + 0x48)
        emu.memory.write_long(sprite + 0x48, current_frame + 8)
        run_frames(emu, 32)
        synthetic = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))

        load()
        emu.input.touch_set_pos(60, 50)
        run_frames(emu, 32)
        held = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        emu.input.touch_release()
        held.save(output.with_name(output.name + '_physical_touch.png'))
        diff = ImageChops.difference(synthetic, held)
        print(f'synthetic_vs_touch_bbox={diff.getbbox()}')

        for offsets in ((0x18,), (0x1C,), (0x48,), (0x18, 0x1C, 0x48)):
            obj = load()
            sprite = emu.memory.unsigned.read_long(obj + 0x70)
            assert 0x02000000 <= sprite < 0x02400000
            before = [emu.memory.unsigned.read_long(sprite + offset)
                      for offset in offsets]
            for offset, previous in zip(offsets, before):
                emu.memory.write_long(sprite + offset, previous + 8)
            run_frames(emu, 32)
            image = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
            image.save(output.with_name(
                output.name + '_sprite_' + '_'.join(f'{offset:x}' for offset in offsets)
                + '.png'
            ))
            bbox = ImageChops.difference(baseline, image).getbbox()
            print(f'sprite_offsets={offsets} before={before} '
                  f'changed={bbox} state={emu.memory.unsigned.read_long(scene[0] + 0xBB4)}')

        for offsets in ((0x38,), (0x60,), (0x8C,), (0x64,),
                        (0x38, 0x60, 0x8C)):
            obj = load()
            before = [emu.memory.unsigned.read_long(obj + offset) for offset in offsets]
            for offset in offsets:
                emu.memory.write_long(obj + offset, 0 if offset == 0x64 else 1)
            run_frames(emu, 32)
            image = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
            image.save(output.with_name(
                output.name + '_' + '_'.join(f'{offset:x}' for offset in offsets)
                + '.png'
            ))
            bbox = ImageChops.difference(baseline, image).getbbox()
            print(
                f'offsets={offsets} before={before} changed={bbox} '
                f'state={emu.memory.unsigned.read_long(scene[0] + 0xBB4)}'
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
