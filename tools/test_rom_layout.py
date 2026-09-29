from __future__ import annotations

import argparse
from pathlib import Path
import struct

from build_touchless_buttons import nitrofs_file_info, overlay_info


def overlay_file_ids(rom: bytes) -> set[int]:
    ids = set()
    for header in (0x50, 0x58):
        table, size = struct.unpack_from('<II', rom, header)
        for offset in range(table, table + size, 0x20):
            ids.add(struct.unpack_from('<I', rom, offset + 0x18)[0])
    return ids


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Check that an expanded ARM9 does not corrupt ROM files.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('--touchless-base', type=Path)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    arm9_start, arm9_size = struct.unpack_from('<II', rom, 0x20)[0], (
        struct.unpack_from('<I', rom, 0x2c)[0]
    )
    arm9_end = arm9_start + arm9_size
    fat_start, fat_size = struct.unpack_from('<II', rom, 0x48)
    assert fat_start + fat_size <= len(rom)
    entries = []
    for file_id, offset in enumerate(range(fat_start, fat_start + fat_size, 8)):
        start, end = struct.unpack_from('<II', rom, offset)
        if start == end:
            continue
        assert 0 <= start < end <= len(rom), (file_id, start, end)
        assert start >= arm9_end or end <= arm9_start, (
            f'ARM9 overlaps FAT file {file_id}: '
            f'arm9=0x{arm9_start:x}..0x{arm9_end:x} '
            f'file=0x{start:x}..0x{end:x}'
        )
        entries.append((start, end, file_id))
    for left, right in zip(sorted(entries), sorted(entries)[1:]):
        assert left[1] <= right[0], f'FAT files {left[2]} and {right[2]} overlap'

    _, _, _, _, overlay_start, overlay_end = overlay_info(rom, 0)
    if args.touchless_base:
        base = args.touchless_base.read_bytes()
        _, _, _, _, original_start, original_end = overlay_info(base, 0)
        assert rom[overlay_start : overlay_start + 8] == (
            base[original_start : original_start + 8]
        ), 'The first ARM instructions of overlay 0 were corrupted'
        assert overlay_end - overlay_start == original_end - original_start
        base_fat, base_fat_size = struct.unpack_from('<II', base, 0x48)
        assert fat_size == base_fat_size, 'File count changed'
        title_files = {
            nitrofs_file_info(base, name)[0]
            for name in (
                'grapharc/title/title_bg.NCGR_LZ',
                'grapharc/title/title_bg.NSCR_LZ',
                'grapharc/title/title_bg.NCLR',
            )
        }
        excluded_files = title_files | overlay_file_ids(base)
        game_assets = 0
        for file_id, offset in enumerate(range(fat_start, fat_start + fat_size, 8)):
            if file_id in excluded_files:
                continue
            start, end = struct.unpack_from('<II', rom, offset)
            original_file = struct.unpack_from('<II', base, base_fat + file_id * 8)
            assert rom[start:end] == base[original_file[0]:original_file[1]], (
                'Game asset differs from Touchless', file_id
            )
            game_assets += 1
        print(f'touchless_game_assets=identical files={game_assets}')
    print(f'rom_layout=ok files={len(entries)} arm9_end=0x{arm9_end:x} '
          f'overlay0_start=0x{overlay_start:x}')


if __name__ == '__main__':
    main()
