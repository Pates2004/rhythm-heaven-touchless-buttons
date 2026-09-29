from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import identify_overlay, press, run_frames, touch


SIDE_OVERLAYS = {25: 47, 26: 51, 27: 60, 28: 57}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('rom', type=Path)
    parser.add_argument('savestate', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--state-prefix', type=Path)
    parser.add_argument('--index', type=int, choices=SIDE_OVERLAYS)
    parser.add_argument('--after', type=int, default=360)
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    callbacks: list[tuple[int, int, int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_sound(_address: int, _size: int) -> None:
            sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(0x0228ACAC, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        for address in (0x02287CF4, 0x02287DB4, 0x02287FEC):
            emu.memory.register_exec(
                address,
                lambda called, _size: callbacks.append(
                    (
                        called,
                        emu.memory.register_arm9.r0 & 0xFFFFFFFF,
                        emu.memory.unsigned.read_long(
                            (emu.memory.register_arm9.r0 & 0xFFFFFFFF) + 0x64
                        ),
                        emu.memory.unsigned.read_long(
                            (emu.memory.register_arm9.r0 & 0xFFFFFFFF) + 0x74
                        ),
                    )
                ),
            )
        mem = emu.memory.unsigned
        def select_side(index: int) -> tuple[int, int]:
            emu.savestate.load_file(str(args.savestate.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 4)
            assert scene[0] and 18 in {i for _, i in identify_overlay(emu, rom)}
            if mem.read_long(scene[0] + 0x118C):
                press(emu, Keys.KEY_B, hold=8, after=240)
                assert mem.read_long(scene[0] + 0x118C) == 0
            for _ in range(10):
                if mem.read_long(0x0228F20C) == 25:
                    break
                press(emu, Keys.KEY_LEFT, hold=4, after=24)
            else:
                raise AssertionError('Side menu was not reachable from the game grid')
            for _ in range(index - 25):
                press(emu, Keys.KEY_DOWN, hold=4, after=24)
            selected = mem.read_long(0x0228F20C)
            assert selected == index, f'Expected side item {index}, got {selected}'
            side = mem.read_long(scene[0] + 0xF08 + (index - 25) * 4)
            assert side == mem.read_long(0x0228F208)
            return side, mem.read_long(0x0228F204)

        for index in ([args.index] if args.index is not None else SIDE_OVERLAYS):
            if index == 26:
                select_side(index)
                touch(emu, 62, 33, hold=8, after=360)
                assert 51 in {i for _, i in identify_overlay(emu, rom)}, (
                    'Original touch did not open Medal Corner'
                )
            side, view_state = select_side(index)
            enabled = mem.read_long(side + 8)
            vtable = mem.read_long(side)
            view_before = tuple(mem.read_short(view_state + offset) for offset in (0xA6, 0xA8))
            callbacks.clear()
            before = len(sounds)
            # The Guitar Lessons tutorial loads well after its overlay appears.
            press(emu, Keys.KEY_A, hold=8, after=max(args.after, 1800) if index == 27 else args.after)
            overlays = identify_overlay(emu, rom)[:4]
            assert emu.is_running(), f'Emulator stopped at side item {index}'
            assert enabled == 1, f'Side item {index} was unavailable'
            assert SIDE_OVERLAYS[index] in {i for _, i in overlays}, (
                f'Button did not open side item {index}: {overlays}'
            )
            assert any(a == 0x02287DB4 and p == side and flag == 0
                       for a, p, flag, _mode in callbacks), (
                f'Side item {index} did not release with its activation flag clear'
            )
            if index == 27:
                assert emu.screenshot().convert('RGB').getbbox(), (
                    'Guitar Lessons tutorial remained blank after loading'
                )
            print(
                f'natural_side={index} overlays={overlays} '
                f'enabled={enabled} vtable=0x{vtable:08x} '
                f'view={view_before}->{tuple(mem.read_short(view_state + offset) for offset in (0xA6, 0xA8))} '
                f'calls={[(hex(a), flag, mode) for a, p, flag, mode in callbacks if p == side][:4]} '
                f'sounds={sounds[before:][:12]}'
            )
            if args.output:
                output = args.output.resolve()
                output.parent.mkdir(parents=True, exist_ok=True)
                emu.screenshot().save(output.with_name(
                    output.name + f'_{index}.png'
                ))
            if args.state_prefix:
                destination = args.state_prefix.resolve().with_name(
                    args.state_prefix.name + f'_{index}.dst'
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                emu.savestate.save_file(str(destination))
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
