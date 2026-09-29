from __future__ import annotations

import argparse
from pathlib import Path
import struct

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN, Cs


def parse_int(value: str) -> int:
    return int(value, 0)


def overlay_data(rom: bytes, overlay_id: int) -> tuple[int, bytes]:
    fat_offset, fat_size = struct.unpack_from("<II", rom, 0x48)
    table_offset, table_size = struct.unpack_from("<II", rom, 0x50)
    for offset in range(table_offset, table_offset + table_size, 0x20):
        current_id, address, size = struct.unpack_from("<III", rom, offset)
        if current_id != overlay_id:
            continue
        file_id = struct.unpack_from("<I", rom, offset + 0x18)[0]
        if file_id * 8 >= fat_size:
            raise ValueError(f"Overlay {overlay_id} has invalid file ID {file_id}")
        start, end = struct.unpack_from("<II", rom, fat_offset + file_id * 8)
        data = rom[start:end]
        if len(data) < size:
            raise ValueError(
                f"Overlay {overlay_id} is compressed; use a runtime memory dump"
            )
        return address, data[:size]
    raise ValueError(f"Overlay {overlay_id} was not found")


def added_arm9_autoload(rom: bytes) -> tuple[int, bytes]:
    arm9_offset, arm9_address = struct.unpack_from('<IxxxxI', rom, 0x20)
    table_field = arm9_offset + 0x02000B9C - arm9_address
    table_start = struct.unpack_from('<I', rom, table_field)[0]
    entry_offset = arm9_offset + table_start - arm9_address + 0x18
    load_address, length, _ = struct.unpack_from('<III', rom, entry_offset)
    code_start = arm9_offset + table_start - arm9_address - length
    if not 0 < length < 0x100000 or not 0 <= code_start < len(rom) - length:
        raise ValueError('Invalid added ARM9 autoload entry')
    return load_address, rom[code_start:code_start + length]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--overlay", type=int)
    parser.add_argument("--start", type=parse_int, required=True)
    parser.add_argument("--end", type=parse_int, required=True)
    parser.add_argument('--added-autoload', action='store_true')
    args = parser.parse_args()

    rom = args.rom.read_bytes()
    if args.added_autoload:
        if args.overlay is not None:
            parser.error('--added-autoload and --overlay are mutually exclusive')
        base, data = added_arm9_autoload(rom)
    elif args.overlay is None:
        base = struct.unpack_from("<I", rom, 0x28)[0]
        rom_offset, size = struct.unpack_from("<II", rom, 0x20)
        data = rom[rom_offset : rom_offset + size]
    else:
        base, data = overlay_data(rom, args.overlay)

    if not base <= args.start < args.end <= base + len(data):
        raise ValueError(
            f"Range 0x{args.start:08x}-0x{args.end:08x} is outside "
            f"0x{base:08x}-0x{base + len(data):08x}"
        )

    code = data[args.start - base : args.end - base]
    disassembler = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    for instruction in disassembler.disasm(code, args.start):
        print(
            f"{instruction.address:08x}: {instruction.bytes.hex():8} "
            f"{instruction.mnemonic:8} {instruction.op_str}"
        )


if __name__ == "__main__":
    main()
