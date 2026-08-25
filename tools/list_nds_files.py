from __future__ import annotations

import argparse
from pathlib import Path
import struct


def directory_files(rom: bytes) -> list[tuple[int, str, int, int]]:
    fnt_offset, fnt_size = struct.unpack_from("<II", rom, 0x40)
    fat_offset, fat_size = struct.unpack_from("<II", rom, 0x48)
    fnt = rom[fnt_offset : fnt_offset + fnt_size]
    directory_count = struct.unpack_from("<H", fnt, 6)[0]

    entries: dict[int, tuple[int, int]] = {}
    for index in range(directory_count):
        subtable, first_file, _parent = struct.unpack_from("<IHH", fnt, index * 8)
        entries[0xF000 + index] = (subtable, first_file)

    files: list[tuple[int, str, int, int]] = []

    def walk(directory_id: int, prefix: str) -> None:
        position, file_id = entries[directory_id]
        while position < len(fnt):
            name_length = fnt[position]
            position += 1
            if name_length == 0:
                return
            is_directory = bool(name_length & 0x80)
            name_length &= 0x7F
            name = fnt[position : position + name_length].decode(
                "ascii", errors="replace"
            )
            position += name_length
            if is_directory:
                child_id = struct.unpack_from("<H", fnt, position)[0]
                position += 2
                walk(child_id, f"{prefix}{name}/")
                continue

            if file_id * 8 + 8 > fat_size:
                raise ValueError(f"Invalid FAT file ID {file_id}")
            start, end = struct.unpack_from("<II", rom, fat_offset + file_id * 8)
            files.append((file_id, f"{prefix}{name}", start, end))
            file_id += 1

    walk(0xF000, "")
    return sorted(files)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--match", default="")
    args = parser.parse_args()

    rom = args.rom.read_bytes()
    needle = args.match.casefold()
    for file_id, name, start, end in directory_files(rom):
        if needle and needle not in name.casefold():
            continue
        magic = rom[start : start + 4].decode("ascii", errors="replace")
        print(
            f"{file_id:5d}  0x{start:08x}-0x{end:08x}  "
            f"{end - start:8d}  {magic!r:8}  {name}"
        )


if __name__ == "__main__":
    main()
