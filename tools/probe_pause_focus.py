from __future__ import annotations

import argparse
from pathlib import Path
import struct

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames


def main() -> None:
    parser = argparse.ArgumentParser(description='Inspect native pause-button focus sprites.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('paused_state', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.paused_state.resolve()))
        run_frames(emu, 5)
        memory = emu.memory.unsigned
        base = 0x022A0000
        data = bytes(memory[base:0x022D0000])
        signature = struct.pack('<I', 0x022889B4)
        candidates = []
        offset = 0
        while (offset := data.find(signature, offset)) >= 0:
            pointer = base + offset
            if memory.read_long(pointer + 0x38):
                candidates.append(pointer)
            offset += 4
        assert candidates, 'No active pause scene was found'
        print(f'pause_candidates={[hex(item) for item in candidates]}', flush=True)
        scene = candidates[0]
        assert 0x02000000 <= scene < 0x02400000
        assert memory.read_long(scene) == 0x022889B4
        baseline: dict[int, tuple[int, ...]] = {}
        heap_base = 0x02260000
        heap = bytes(memory[heap_base:0x022D0000])
        for pointer in (0x0226498C, 0x02264A70):
            references = []
            for delta in range(0, 0xB0, 4):
                needle = struct.pack('<I', pointer + delta)
                offset = 0
                while (offset := heap.find(needle, offset)) >= 0:
                    references.append((hex(delta), hex(heap_base + offset)))
                    offset += 4
            print(f'button=0x{pointer:08x} references={references[:70]}', flush=True)
        print(f'pause_owner=0x{memory.read_long(scene + 0x24):08x} '
              f'widget_array={[hex(memory.read_long(0x022A6600 + delta)) for delta in (0, 4, 8, 12)]}',
              flush=True)
        owner = memory.read_long(scene + 0x24)
        owner_references = [(hex(delta), hex(value))
                            for delta in range(0, 0xC00, 4)
                            if 0x022A0000 <= (value := memory.read_long(owner + delta)) < 0x022B0000]
        print(f'owner_references={owner_references[:90]}', flush=True)
        for pointer in (0x022A6600, 0x022A6604, 0x022A6608):
            references = []
            needle = struct.pack('<I', pointer)
            offset = 0
            while (offset := heap.find(needle, offset)) >= 0:
                references.append(hex(heap_base + offset))
                offset += 4
            print(f'array_address=0x{pointer:08x} references={references[:35]}', flush=True)
        for address in (0x022649E0, 0x02264AC4):
            matches = []
            needle = struct.pack('<I', address)
            for offset in range(0, len(data)):
                if data[offset:offset + 4] == needle:
                    matches.append(hex(base + offset))
            print(f'widget=0x{address:08x} references={matches[:20]}', flush=True)
            nearby = [(hex(address + delta), hex(memory.read_long(address + delta)))
                      for delta in range(-0x60, 0x20, 4)]
            print(f'widget_nearby={nearby}', flush=True)

        def describe(label: str) -> None:
            objects = [memory.read_long(scene + offset) for offset in (0x48, 0x4C, 0x50)]
            frames = [memory.read_long(item + 0x48) for item in objects]
            print(f'{label}: scene=0x{scene:08x} objects={[hex(item) for item in objects]} '
                  f'frames={[hex(frame) for frame in frames]}', flush=True)
            for address, length in ((scene, 0x60), *((item, 0xC0) for item in objects)):
                values = tuple(memory.read_long(address + index) for index in range(0, length, 4))
                if label == 'idle':
                    baseline[address] = values
                else:
                    changes = [(hex(index * 4), hex(old), hex(new))
                               for index, (old, new) in enumerate(zip(baseline[address], values))
                               if old != new]
                    print(f'  object=0x{address:08x} changes={changes[:40]}', flush=True)
            emu.screenshot().save(output.with_name(output.name + f'_{label}.png'))

        describe('idle')
        press(emu, Keys.KEY_RIGHT, hold=8, after=20)
        describe('right')
        emu.input.touch_set_pos(120, 32)
        run_frames(emu, 10)
        describe('continue_touch')
        emu.input.touch_release()
        run_frames(emu, 20)
        emu.savestate.load_file(str(args.paused_state.resolve()))
        run_frames(emu, 5)
        emu.input.touch_set_pos(120, 128)
        run_frames(emu, 10)
        describe('quit_touch')
        emu.input.touch_release()

        def snapshot() -> dict[int, bytes]:
            return {base: bytes(memory[base:base + length])
                    for base, length in ((0x02260000, 0x8000), (0x022B0000, 0x10000))}

        emu.savestate.load_file(str(args.paused_state.resolve()))
        run_frames(emu, 15)
        neutral = snapshot()
        for label, y in (('continue', 32), ('quit', 128)):
            emu.savestate.load_file(str(args.paused_state.resolve()))
            run_frames(emu, 5)
            emu.input.touch_set_pos(120, y)
            run_frames(emu, 10)
            for base, data in snapshot().items():
                changes = [(hex(base + index), old.hex(), data[index:index + 4].hex())
                           for index in range(0, len(data), 4)
                           if (old := neutral[base][index:index + 4]) != data[index:index + 4]]
                print(f'{label} region=0x{base:08x} changed={len(changes)} '
                      f'samples={changes[:90]}', flush=True)
            emu.input.touch_release()

        emu.savestate.load_file(str(args.paused_state.resolve()))
        run_frames(emu, 15)
        for label, address in (('continue', 0x022649E0), ('quit', 0x02264AC4)):
            emu.memory.write_long(address, memory.read_long(address) | 0x40)
            run_frames(emu, 10)
            emu.screenshot().save(output.with_name(output.name + f'_{label}_memory.png'))
            print(f'{label} manual flag=0x{memory.read_long(address):08x}', flush=True)
            emu.savestate.load_file(str(args.paused_state.resolve()))
            run_frames(emu, 15)
        for label, button in (('continue', 0x0226498C), ('quit', 0x02264A70)):
            emu.memory.write_long(button + 0x54, memory.read_long(button + 0x54) | 0x40)
            for delta in (0x68, 0x6C, 0x98):
                emu.memory.write_long(button + delta, memory.read_long(button + delta) + 8)
            run_frames(emu, 10)
            emu.screenshot().save(output.with_name(output.name + f'_{label}_full_memory.png'))
            emu.savestate.load_file(str(args.paused_state.resolve()))
            run_frames(emu, 15)
        for label, button in (('continue', 0x0226498C), ('quit', 0x02264A70)):
            for delta in (0x68, 0x6C, 0x98):
                emu.memory.write_long(button + delta, memory.read_long(button + delta) + 8)
            run_frames(emu, 10)
            emu.screenshot().save(output.with_name(output.name + f'_{label}_visual_only.png'))
            print(f'{label} visual-only flag=0x{memory.read_long(button + 0x54):08x}', flush=True)
            emu.savestate.load_file(str(args.paused_state.resolve()))
            run_frames(emu, 15)
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
