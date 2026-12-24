from __future__ import annotations

import argparse
from pathlib import Path
import struct

from build_touchless_buttons import assemble, nitrofs_file_info, overlay_info
from disasm_nds import added_arm9_autoload, game_select_helper, game_select_state_addresses, overlay_data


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
    parser.add_argument('--check-pad-hook', action='store_true')
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    if args.check_pad_hook:
        # Cafe hover sets r1 to 1. Its caller must restore the real key edge
        # before dispatching A/B, including on the first frame after a return.
        extension_base, extension = added_arm9_autoload(rom)
        cafe = 0x02297344
        focus = assemble(cafe, 'push {r1, r2}; bl 0x02285fb8; pop {r1, r2}; tst r1, #2')
        offset = cafe - extension_base
        assert extension[offset:offset + len(focus)] == focus, 'Cafe hover clobbers input'
        print('cafe_hover_input=preserved')
        # The native early return keeps D-pad input from stalling Remix 1.
        arm9_file, _, arm9_ram, _ = struct.unpack_from('<4I', rom, 0x20)
        native_return = arm9_file + 0x0200F884 - arm9_ram
        assert struct.unpack_from('<I', rom, native_return)[0] == 0x128DD014, (
            'Pad event native early return changed'
        )
        # This literal used to overlap the touch-lock audio code. In melonDS
        # the overwritten pointer caused an ARM9 data abort during boot.
        instruction_address = 0x02038230
        instruction_offset = arm9_file + instruction_address - arm9_ram
        instruction = struct.unpack_from('<I', rom, instruction_offset)[0]
        assert instruction & 0xFFFFF000 == 0xE59F1000, (
            'D-pad key-state literal load changed', hex(instruction)
        )
        literal_address = instruction_address + 8 + (instruction & 0xFFF)
        assert 0x02038208 <= literal_address < 0x0203826C, (
            'D-pad literal overlaps touch-lock sound', hex(literal_address)
        )
        literal_offset = arm9_file + literal_address - arm9_ram
        assert struct.unpack_from('<I', rom, literal_offset)[0] == 0x02053610, (
            'D-pad key-state pointer was overwritten'
        )
        print(f'pad_hook_literal=ok address=0x{literal_address:08x}')
        game_base, game_data = overlay_data(rom, 18)
        helper_address, game_helper = game_select_helper(rom)
        row_mapping = ('rsbgt r2, r2, #10' if helper_address != 0x0228F220
                       else 'subgt r2, r2, #6')
        assert game_helper.count(assemble(0, row_mapping)) == 1, (
            'Second-page row normalization must skip the slider gap'
        )
        assert assemble(0, 'subgt r2, r2, #1') not in game_helper, (
            'Old slider row mapping can read tile 56 out of bounds'
        )
        if helper_address != 0x0228F220:
            assert game_base + len(game_data) == 0x0228F224, (
                'Game Select overlay must not overwrite outgoing save Tickflow')
            extension_base, extension = added_arm9_autoload(rom)
            assert extension_base <= helper_address < extension_base + len(extension)
            persistent, audio = game_select_state_addresses(rom)
            assert persistent + 8 <= helper_address and audio + 4 <= helper_address
            print(f'game_select_helper=resident address=0x{helper_address:08x}')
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
    for header in (0x50, 0x58):
        table, size = struct.unpack_from('<II', rom, header)
        assert table + size <= len(rom), 'Overlay table is outside the ROM'
        for start, end, file_id in entries:
            assert end <= table or start >= table + size, (
                f'Overlay table 0x{header:x} overlaps FAT file {file_id}'
            )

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
