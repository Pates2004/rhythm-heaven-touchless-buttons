from __future__ import annotations

import argparse
from pathlib import Path
import struct

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames, touch


def active_pauses(emu: DeSmuME) -> list[tuple[int, int, int, int]]:
    memory = emu.memory.unsigned
    base = 0x022A0000
    data = bytes(memory[base:0x022D0000])
    signature = struct.pack('<I', 0x022889B4)
    result = []
    offset = 0
    while (offset := data.find(signature, offset)) >= 0:
        pointer = base + offset
        if memory.read_long(pointer + 0x38):
            result.append((
                pointer,
                memory.read_long(pointer + 0x48),
                memory.read_long(pointer + 0x24),
                memory.read_long(pointer + 0x38),
            ))
        offset += 4
    return result


def pause_widget_chains(emu: DeSmuME) -> list[tuple[int, ...]]:
    memory = emu.memory.unsigned
    base = 0x022A0000
    data = bytes(memory[base:0x022D0000])
    result = []
    for offset in range(0, len(data) - 0x50, 4):
        vtable = struct.unpack_from('<I', data, offset)[0]
        if not (0x02287660 <= vtable < 0x022B0000
                or 0x02000000 <= vtable < 0x02050000):
            continue
        scene = base + offset
        if not memory.read_long(scene + 0x38):
            continue
        owner = memory.read_long(scene + 0x24)
        state = memory.read_long(scene + 0x48)
        if not (0x02000000 <= owner < 0x02400000
                and 0x02000000 <= state < 0x02400000):
            continue
        group = memory.read_long(owner + 8)
        if not 0x02000000 <= group < 0x02400000:
            continue
        continue_ref = memory.read_long(group + 0xC8)
        quit_ref = memory.read_long(group + 0xCC)
        if not (0x02000050 <= continue_ref < 0x02400000
                and 0x02000050 <= quit_ref < 0x02400000):
            continue
        if (memory.read_long(continue_ref - 0x50) == 0x0203DB34
                and memory.read_long(quit_ref - 0x50) == 0x0203DB34):
            result.append((scene, vtable, owner, state,
                           memory.read_long(state + 4), group,
                           continue_ref, quit_ref))
    return result


def widget_inventory(emu: DeSmuME) -> list[tuple[int, ...]]:
    memory = emu.memory.unsigned
    base = 0x02260000
    data = bytes(memory[base:0x022D0000])
    signature = struct.pack('<I', 0x0203DB34)
    result = []
    offset = 0
    while (offset := data.find(signature, offset)) >= 0:
        pointer = base + offset
        result.append((pointer, *(memory.read_long(pointer + delta)
                                  for delta in (0x2C, 0x50, 0x54, 0x68, 0x6C, 0x98))))
        offset += 4
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description='Diagnose pause buttons across games.')
    parser.add_argument('rom', type=Path)
    parser.add_argument('states', type=Path, nargs='+')
    parser.add_argument('--compare-widgets', action='store_true')
    args = parser.parse_args()
    rom = args.rom.resolve()
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        previous_widgets: dict[int, tuple[int, ...]] | None = None
        calls: dict[int, list[int]] = {0x02038150: [], 0x02006418: []}

        def record_call(address: int, _size: int) -> None:
            calls[address].append(emu.memory.register_arm9.r0 & 0xFFFFFFFF)

        for address in calls:
            emu.memory.register_exec(address, record_call)
        for state in args.states:
            for name in ('A', 'touch'):
                emu.savestate.load_file(str(state.resolve()))
                run_frames(emu, 30)
                before = emu.screenshot()
                pauses_before = active_pauses(emu)
                chains = pause_widget_chains(emu)
                widgets = widget_inventory(emu)
                if name == 'A' and args.compare_widgets:
                    current = {values[0]: values[1:] for values in widgets}
                    if previous_widgets is not None:
                        changes = [
                            (hex(pointer),
                             [hex(value) for value in previous_widgets[pointer]],
                             [hex(value) for value in values])
                            for pointer, values in current.items()
                            if pointer in previous_widgets
                            and previous_widgets[pointer] != values
                        ]
                        print(f'widget_changes={state.name} {changes[:50]}', flush=True)
                    previous_widgets = current
                overlays_before = identify_overlay(emu, rom)[:3]
                mask = emu.memory.unsigned.read_long(0x0203812C)
                guard = emu.memory.unsigned.read_long(0x0226403C)
                button_flags = tuple(
                    emu.memory.unsigned.read_long(pointer + 0x54)
                    for pointer in (0x0226498C, 0x02264A70)
                )
                group = 0x022A667C
                group_buttons = tuple(
                    emu.memory.unsigned.read_long(group + delta)
                    for delta in (0xC8, 0xCC)
                )
                for called in calls.values():
                    called.clear()
                if name == 'A':
                    press(emu, Keys.KEY_A, hold=8, after=120)
                else:
                    touch(emu, 120, 32, hold=8, after=120)
                print(
                    f'{state.name} input={name} '
                    f'fallback=0x{emu.memory.unsigned.read_long(0x022ABBD0):08x} '
                    f'chains={[[hex(v) for v in row] for row in chains]} '
                    f'widgets={[[hex(v) for v in row] for row in widgets[:12]]} '
                    f'widget_count={len(widgets)} '
                    f'hooks={{{", ".join(f"{address:x}: {len(values)}/{list(dict.fromkeys(values))[:5]}" for address, values in calls.items())}}} '
                    f'pauses={pauses_before}->{active_pauses(emu)} '
                    f'mask=0x{mask:08x} '
                    f'guard=0x{guard:08x} '
                    f'button_flags={[hex(flag) for flag in button_flags]} '
                    f'group_buttons={[hex(button) for button in group_buttons]} '
                    f'overlays={overlays_before}->{identify_overlay(emu, rom)[:3]} '
                    f'pixels={changed_pixels(before, emu.screenshot())} '
                    f'running={emu.is_running()}',
                    flush=True,
                )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
