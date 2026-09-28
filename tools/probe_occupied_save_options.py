from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME
from PIL import ImageChops

from test_button_flow import identify_overlay, run_frames, touch


SAVE_UPDATE = 0x02288290
OPTIONS = {
    'start': (130, 90),
    'label': (60, 50),
    'erase': (60, 135),
    'back': (13, 135),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--erase-state', action='store_true')
    parser.add_argument('--hold-sample', action='store_true')
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    events: list[tuple[str, int, int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture(name: str):
            def callback(_address: int, _size: int) -> None:
                regs = emu.memory.register_arm9
                if len(events) < 50:
                    events.append((name, regs.r0, regs.r1, regs.r2))
            return callback

        emu.memory.register_exec(SAVE_UPDATE, capture_scene)
        for addr, name in (
            (0x02288764, 'press'),
            (0x022888F0, 'release'),
            (0x02287CF4, 'tile_press'),
            (0x02287DB4, 'tile_release'),
        ):
            emu.memory.register_exec(addr, capture(name))

        options = {'yes': (48, 50), 'no': (48, 135)} if args.erase_state else OPTIONS
        for name, (x, y) in options.items():
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            run_frames(emu, 20)
            if not 0x02000000 <= scene[0] < 0x02400000:
                raise RuntimeError('Save scene not captured')
            mem = emu.memory.unsigned
            print(
                f'before={name} state={mem.read_long(scene[0] + 0xBB4)} '
                f'scene=0x{scene[0]:08x} cursor={mem.read_long(scene[0] + 0xC84)}'
            )
            if name == 'start' or name == 'yes':
                for offset in range(0xBF4, 0xC64, 4):
                    pointer = mem.read_long(scene[0] + offset)
                    if 0x02000000 <= pointer < 0x02400000:
                        print(
                            f'scene+0x{offset:03x}=0x{pointer:08x} '
                            f'vtable=0x{mem.read_long(pointer):08x} '
                            f'flag=0x{mem.read_long(pointer + 0x64):08x}'
                        )
            events.clear()
            if args.hold_sample and name == 'label':
                run_frames(emu, 8)
                idle = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
                pointers = {
                    offset: mem.read_long(scene[0] + offset)
                    for offset in (0xC00, 0xC04, 0xC08, 0xC0C)
                }
                before = {
                    offset: bytes(mem[pointer:pointer + 0xB0])
                    for offset, pointer in pointers.items()
                }
                label = pointers[0xC04]
                linked = {
                    offset: mem.read_long(label + offset)
                    for offset in range(0x68, 0x98, 4)
                    if 0x02000000 <= mem.read_long(label + offset) < 0x02400000
                }
                linked_before = {
                    offset: bytes(mem[pointer:pointer + 0xC0])
                    for offset, pointer in linked.items()
                }
                emu.input.touch_set_pos(x, y)
                run_frames(emu, 8)
                held = emu.screenshot().convert('RGB').crop((0, 192, 256, 384))
                print(
                    f'held={name} state={mem.read_long(scene[0] + 0xBB4)} '
                    f'visual_change={ImageChops.difference(idle, held).getbbox() is not None}'
                )
                for offset, pointer in pointers.items():
                    current = bytes(mem[pointer:pointer + 0xB0])
                    changed = [
                        (hex(i), hex(a), hex(b))
                        for i, (a, b) in enumerate(zip(before[offset], current))
                        if a != b
                    ]
                    print(f'held_object+0x{offset:03x} changes={changed[:70]}')
                for offset, pointer in linked.items():
                    current = bytes(mem[pointer:pointer + 0xC0])
                    changed = [
                        (hex(i), hex(a), hex(b))
                        for i, (a, b) in enumerate(zip(linked_before[offset], current))
                        if a != b
                    ]
                    print(f'linked+0x{offset:02x}=0x{pointer:08x} '
                          f'changes={changed[:45]}')
                if args.output:
                    held.save(args.output.resolve().with_name(
                        args.output.name + '_label_held.png'
                    ))
                emu.input.touch_release()
                emu.savestate.load_file(str(args.savestate.resolve()))
                emu.volume_set(0)
                run_frames(emu, 20)
            touch(emu, x, y, hold=8, after=360)
            print(
                f'after={name} state={mem.read_long(scene[0] + 0xBB4)} '
                f'overlays={identify_overlay(emu, rom)[:3]} events={events[:12]}'
            )
            if args.output:
                image = args.output.resolve().with_name(
                    args.output.name + f'_{name}.png'
                )
                image.parent.mkdir(parents=True, exist_ok=True)
                emu.screenshot().save(image)
                if name == 'erase':
                    emu.savestate.save_file(str(image.with_suffix('.dst')))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
