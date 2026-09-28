from __future__ import annotations

import argparse
from itertools import zip_longest
from pathlib import Path
import struct

from build_touchless_buttons import overlay_info


def changed_bytes(left: bytes, right: bytes) -> int:
    return sum(a != b for a, b in zip_longest(left, right))


def overlay_ids(rom: bytes) -> set[int]:
    offset, size = struct.unpack_from('<II', rom, 0x50)
    return {struct.unpack_from('<I', rom, record)[0]
            for record in range(offset, offset + size, 0x20)}


def main() -> None:
    parser = argparse.ArgumentParser(
        description='List ROM overlay differences without extracting game assets.'
    )
    parser.add_argument('original', type=Path)
    parser.add_argument('touchless', type=Path)
    parser.add_argument('--built', type=Path)
    args = parser.parse_args()
    original, touchless = args.original.read_bytes(), args.touchless.read_bytes()
    ids = overlay_ids(original)
    assert ids == overlay_ids(touchless), 'Overlay ID sets differ'
    built = args.built.read_bytes() if args.built else None
    if built is not None:
        assert ids == overlay_ids(built), 'The built ROM has different overlays'
    for overlay_id in sorted(ids):
        _record, _base, _ram, _bss, start, end = overlay_info(original, overlay_id)
        _record, _base, _ram, _bss, patch_start, patch_end = overlay_info(
            touchless, overlay_id
        )
        base_blob, touchless_blob = original[start:end], touchless[patch_start:patch_end]
        original_delta = changed_bytes(base_blob, touchless_blob)
        built_delta = 0
        if built is not None:
            _record, _base, _ram, _bss, built_start, built_end = overlay_info(
                built, overlay_id
            )
            built_delta = changed_bytes(touchless_blob, built[built_start:built_end])
        if original_delta or built_delta:
            print('overlay={:03d} touchless_delta={} built_delta={}'.format(
                overlay_id, original_delta, built_delta
            ))


if __name__ == '__main__':
    main()
