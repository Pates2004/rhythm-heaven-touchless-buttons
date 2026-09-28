from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME
from PIL import ImageChops

from test_button_flow import run_frames


SAVE_UPDATE = 0x02288290
ITEM_OFFSETS = {0: 0xBF4, 3: 0xC00, 4: 0xC24, 5: 0xC14, 6: 0xC1C}


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare a save item sprite with the original touch highlight.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--index', type=int, default=1)
    parser.add_argument('--touch-x', type=int)
    parser.add_argument('--touch-y', type=int, default=90)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    scene = [0]
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            SAVE_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )

        def load() -> tuple[int, int, int]:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 32)
            mode = word(emu, scene[0] + 0xBB4)
            item = word(emu, scene[0] + ITEM_OFFSETS[mode] + args.index * 4)
            sprite = word(emu, item + 0x70)
            assert all(0x02000000 <= pointer < 0x02400000
                       for pointer in (scene[0], item, sprite))
            return mode, item, sprite

        mode, item, sprite = load()
        idle = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        idle.save(output.with_name(output.name + '_idle.png'))
        previous = word(emu, sprite + 0x48)
        emu.memory.write_long(sprite + 0x48, previous + 8)
        run_frames(emu, 32)
        synthetic = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
        synthetic.save(output.with_name(output.name + '_synthetic.png'))
        print(
            f'mode={mode} item=0x{item:08x} sprite=0x{sprite:08x} '
            f'frame=0x{previous:08x} changed={ImageChops.difference(idle, synthetic).getbbox()}'
        )

        if args.touch_x is not None:
            load()
            emu.input.touch_set_pos(args.touch_x, args.touch_y)
            run_frames(emu, 32)
            physical = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
            physical.save(output.with_name(output.name + '_physical.png'))
            print(
                f'physical_frame=0x{word(emu, sprite + 0x48):08x} '
                f'physical_difference={ImageChops.difference(synthetic, physical).getbbox()}'
            )
            emu.input.touch_release()
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
