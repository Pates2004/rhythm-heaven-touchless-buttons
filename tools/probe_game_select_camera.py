from __future__ import annotations

import argparse
from pathlib import Path

from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import identify_overlay, run_frames


GAME_SELECT_UPDATE = 0x0228ACAC
SET_VIEW = 0x0228B00C
GAME_STATE_POINTER = 0x0228F204


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def half(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_short(address) & 0xFFFF


def restore_original_code(emu: DeSmuME, original_rom: Path) -> None:
    rom = original_rom.read_bytes()
    base, overlay = overlay_data(rom, 18)
    emu.memory.write(base, base + len(overlay), 1, overlay)

    arm9_offset = int.from_bytes(rom[0x20:0x24], "little")
    arm9_base = int.from_bytes(rom[0x28:0x2C], "little")
    for start, end in (
        (0x02005EA0, 0x02005EA4),
        (0x02006414, 0x02006418),
        (0x020380C0, 0x020382A4),
    ):
        source = arm9_offset + start - arm9_base
        emu.memory.write(start, end, 1, rom[source : source + end - start])
    emu.memory.write_long(0x0203812C, 0)


def drag(
    emu: DeSmuME,
    start: tuple[int, int],
    end: tuple[int, int],
) -> None:
    emu.input.touch_set_pos(*start)
    run_frames(emu, 2)
    emu.input.touch_set_pos(*end)
    run_frames(emu, 2)
    emu.input.touch_release()
    run_frames(emu, 240)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("original_rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rom = args.rom.resolve()
    original = args.original_rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    cases = {
        "left": ((208, 96), (48, 96)),
        "right": ((48, 96), (208, 96)),
        "up": ((128, 160), (128, 32)),
        "down": ((128, 32), (128, 160)),
    }

    emu = DeSmuME()
    scene = [0]
    view_calls: list[tuple[int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_view(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            view_calls.append(
                (registers.r1 & 0xFFFFFFFF, registers.r2 & 0xFFFFFFFF)
            )

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        emu.memory.register_exec(SET_VIEW, capture_view)

        for name, (start, end) in cases.items():
            emu.savestate.load_file(str(state))
            emu.volume_set(0)
            restore_original_code(emu, original)
            scene[0] = 0
            view_calls.clear()
            run_frames(emu, 4)
            game_state = word(emu, GAME_STATE_POINTER)
            before = (half(emu, game_state + 0xA6), half(emu, game_state + 0xA8))
            drag(emu, start, end)
            after = (half(emu, game_state + 0xA6), half(emu, game_state + 0xA8))
            emu.screenshot().save(output / f"{name}.png")
            print(
                f"{name}: scene=0x{scene[0]:08x} view={before}->{after} "
                f"calls={[tuple(hex(value) for value in call) for call in view_calls]} "
                f"overlays={identify_overlay(emu, rom)[:3]}"
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
