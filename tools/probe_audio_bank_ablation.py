from __future__ import annotations

import argparse
from pathlib import Path
import struct

from build_touchless_buttons import ARM9_EXTENSION_RAM, assemble, sha1


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Build a diagnostic ROM without the injected UI bank switch.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()

    rom = bytearray(args.rom.read_bytes())
    arm9_offset, arm9_base = struct.unpack_from('<II', rom, 0x20)[0], (
        struct.unpack_from('<I', rom, 0x28)[0]
    )
    autoload_pointer = arm9_offset + 0x02000B9C - arm9_base
    autoload_start = struct.unpack_from('<I', rom, autoload_pointer)[0]
    autoload_offset = arm9_offset + autoload_start - arm9_base
    ext_base, ext_size = struct.unpack_from('<II', rom, autoload_offset + 0x18)
    assert ext_base == ARM9_EXTENSION_RAM
    ext_start = autoload_offset - ext_size
    signature = assemble(
        ARM9_EXTENSION_RAM, 'push {r3, r4, r5, lr}\nmov r5, r1'
    )
    extension = rom[ext_start : ext_start + ext_size]
    offset = extension.find(signature)
    if offset < 0 or extension.find(signature, offset + 4) >= 0:
        raise ValueError('UI sound helper signature was missing or ambiguous')
    address = ext_base + offset
    rom[ext_start + offset : ext_start + offset + 4] = assemble(
        address, 'b 0x0200c320'
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(rom)
    print(f'Aborted UI bank switch at 0x{address:08x}; SHA-1 {sha1(rom)}')


if __name__ == '__main__':
    main()
