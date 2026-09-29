from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct

from keystone import KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_LITTLE_ENDIAN, Ks


ROOT = Path(__file__).resolve().parents[1]
CLEAN_ROM = ROOT / "Rhythm Heaven (USA).nds"
TOUCHLESS_ROM = ROOT / "Rhythm Heaven Touchless.nds"
PPF_PATCH = ROOT / "research" / "rhtl_patch" / "ROM Patch" / "RHTL_GPSI.ppf"
OUT_ROM = ROOT / "installfiles" / "Rhythm Heaven Touchless Buttons.nds"

CLEAN_SHA1 = "1a941fb6d518a0f74ade8a119bf632851c3d800a"
TOUCHLESS_SHA1 = "0f48f2560f48aa0b341325b6a723fbb9455b183b"
ARM9_ROM_OFFSET = 0x4000
ARM9_RAM_BASE = 0x02000000
OV0_ROM_OFFSET = 0x59200
OV0_RAM_BASE = 0x0227CB20
OV1_ROM_OFFSET = 0x63E00
OV1_RAM_BASE = 0x02287660
OV45_ROM_OFFSET = 0xA9600
OV45_RAM_BASE = 0x02287660
OV46_ROM_OFFSET = 0xABC00
OV46_RAM_BASE = 0x02287660
ARM9_EXTENSION_RAM = 0x02296F80
ARM9_ARENA_HIGH = 0x023E0000


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def arm9_offset(addr: int) -> int:
    return ARM9_ROM_OFFSET + (addr - ARM9_RAM_BASE)


def write_arm9(rom: bytearray, addr: int, data: bytes) -> None:
    off = arm9_offset(addr)
    rom[off : off + len(data)] = data


def ov0_offset(addr: int) -> int:
    return OV0_ROM_OFFSET + (addr - OV0_RAM_BASE)


def write_ov0(rom: bytearray, addr: int, data: bytes) -> None:
    off = ov0_offset(addr)
    rom[off : off + len(data)] = data


def ov1_offset(addr: int) -> int:
    return OV1_ROM_OFFSET + (addr - OV1_RAM_BASE)


def write_ov1(rom: bytearray, addr: int, data: bytes) -> None:
    off = ov1_offset(addr)
    rom[off : off + len(data)] = data


def ov45_offset(addr: int) -> int:
    return OV45_ROM_OFFSET + (addr - OV45_RAM_BASE)


def write_ov45(rom: bytearray, addr: int, data: bytes) -> None:
    off = ov45_offset(addr)
    rom[off : off + len(data)] = data


def ov46_offset(addr: int) -> int:
    return OV46_ROM_OFFSET + (addr - OV46_RAM_BASE)


def write_ov46(rom: bytearray, addr: int, data: bytes) -> None:
    off = ov46_offset(addr)
    rom[off : off + len(data)] = data


def overlay_info(
    rom: bytes | bytearray, overlay_id: int
) -> tuple[int, int, int, int, int, int]:
    fat_offset, fat_size = int.from_bytes(rom[0x48:0x4C], "little"), int.from_bytes(
        rom[0x4C:0x50], "little"
    )
    table_offset = int.from_bytes(rom[0x50:0x54], "little")
    table_size = int.from_bytes(rom[0x54:0x58], "little")
    for record in range(table_offset, table_offset + table_size, 0x20):
        current_id = int.from_bytes(rom[record : record + 4], "little")
        if current_id != overlay_id:
            continue
        ram_address = int.from_bytes(rom[record + 4 : record + 8], "little")
        ram_size = int.from_bytes(rom[record + 8 : record + 12], "little")
        bss_size = int.from_bytes(rom[record + 12 : record + 16], "little")
        file_id = int.from_bytes(rom[record + 24 : record + 28], "little")
        if file_id * 8 >= fat_size:
            raise ValueError(f"Overlay {overlay_id} has invalid file ID {file_id}")
        fat_record = fat_offset + file_id * 8
        file_start = int.from_bytes(rom[fat_record : fat_record + 4], "little")
        file_end = int.from_bytes(rom[fat_record + 4 : fat_record + 8], "little")
        return record, ram_address, ram_size, bss_size, file_start, file_end
    raise ValueError(f"Overlay {overlay_id} was not found")


def write_overlay(
    rom: bytearray, overlay_id: int, addr: int, data: bytes
) -> None:
    _, ram_address, ram_size, _, file_start, file_end = overlay_info(rom, overlay_id)
    if not ram_address <= addr <= addr + len(data) <= ram_address + ram_size:
        raise ValueError(f"Write is outside overlay {overlay_id}: 0x{addr:08x}")
    offset = file_start + addr - ram_address
    if offset + len(data) > file_end:
        raise ValueError(f"Overlay {overlay_id} is compressed or truncated")
    rom[offset : offset + len(data)] = data


def relocate_overlay_with_code(
    rom: bytearray, overlay_id: int, code: bytes
) -> int:
    record, ram_address, ram_size, bss_size, file_start, file_end = overlay_info(
        rom, overlay_id
    )
    if file_end - file_start != ram_size:
        raise ValueError(f"Overlay {overlay_id} is compressed")

    fat_offset = int.from_bytes(rom[0x48:0x4C], "little")
    fat_size = int.from_bytes(rom[0x4C:0x50], "little")
    used_end = max(
        int.from_bytes(rom[offset + 4 : offset + 8], "little")
        for offset in range(fat_offset, fat_offset + fat_size, 8)
    )
    new_start = (used_end + 0x1FF) & ~0x1FF
    new_data = bytes(rom[file_start:file_end]) + bytes(bss_size) + code
    new_end = new_start + len(new_data)
    if new_end > len(rom):
        raise ValueError("Not enough unused ROM space for expanded overlay")

    file_id = int.from_bytes(rom[record + 24 : record + 28], "little")
    fat_record = fat_offset + file_id * 8
    rom[new_start:new_end] = new_data
    rom[fat_record : fat_record + 4] = new_start.to_bytes(4, "little")
    rom[fat_record + 4 : fat_record + 8] = new_end.to_bytes(4, "little")
    rom[record + 8 : record + 12] = len(new_data).to_bytes(4, "little")
    rom[record + 12 : record + 16] = (0).to_bytes(4, "little")
    used_rom_size = max(int.from_bytes(rom[0x80:0x84], "little"), new_end)
    rom[0x80:0x84] = used_rom_size.to_bytes(4, "little")
    rom[0x15E:0x160] = crc16(rom[:0x15E]).to_bytes(2, "little")
    return ram_address + ram_size + bss_size


def crc16(data: bytes | bytearray) -> int:
    value = 0xFFFF
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0xA001 if value & 1 else 0)
    return value & 0xFFFF


def lz10_decompress(data: bytes) -> bytes:
    if not data or data[0] != 0x10:
        return data
    output_size = int.from_bytes(data[1:4], "little")
    output = bytearray()
    position = 4
    while len(output) < output_size:
        flags = data[position]
        position += 1
        for bit in range(7, -1, -1):
            if len(output) >= output_size:
                break
            if not flags & (1 << bit):
                output.append(data[position])
                position += 1
                continue
            pair = int.from_bytes(data[position : position + 2], "big")
            position += 2
            length = (pair >> 12) + 3
            distance = (pair & 0xFFF) + 1
            for _ in range(length):
                output.append(output[-distance])
                if len(output) >= output_size:
                    break
    return bytes(output)


def lz10_compress(data: bytes | bytearray) -> bytes:
    source = bytes(data)
    source_size = len(source)
    match_lengths = bytearray(source_size)
    match_distances = [0] * source_size
    history: dict[bytes, list[int]] = {}
    for position in range(source_size - 2):
        key = source[position : position + 3]
        candidates = history.setdefault(key, [])
        attempts = 0
        maximum = min(18, source_size - position)
        for source_position in reversed(candidates):
            distance = position - source_position
            if distance > 0x1000:
                break
            length = 3
            while (
                length < maximum
                and source[source_position + length] == source[position + length]
            ):
                length += 1
            if length > match_lengths[position]:
                match_lengths[position] = length
                match_distances[position] = distance
                if length == maximum:
                    break
            attempts += 1
            if attempts >= 256:
                break
        candidates.append(position)

    costs = [[0] * 8 for _ in range(source_size + 1)]
    choices = bytearray(source_size * 8)
    for position in range(source_size - 1, -1, -1):
        for group_position in range(8):
            next_group_position = (group_position + 1) & 7
            best_cost = 1 + costs[position + 1][next_group_position]
            best_length = 1
            for length in range(3, match_lengths[position] + 1):
                cost = 2 + costs[position + length][next_group_position]
                if cost < best_cost:
                    best_cost = cost
                    best_length = length
            costs[position][group_position] = best_cost + (
                1 if group_position == 0 else 0
            )
            choices[position * 8 + group_position] = best_length

    output = bytearray((0x10,))
    output.extend(source_size.to_bytes(3, "little"))
    position = 0
    group_position = 0
    while position < source_size:
        flag_position = len(output)
        output.append(0)
        flags = 0
        for bit in range(7, -1, -1):
            if position >= source_size:
                break
            length = choices[position * 8 + group_position]
            if length >= 3:
                flags |= 1 << bit
                displacement = match_distances[position] - 1
                output.append(((length - 3) << 4) | (displacement >> 8))
                output.append(displacement & 0xFF)
                position += length
            else:
                output.append(source[position])
                position += 1
            group_position = (group_position + 1) & 7
        output[flag_position] = flags
    while len(output) % 4:
        output.append(0)
    return bytes(output)


def nitrofs_file_info(
    rom: bytes | bytearray, wanted_name: str
) -> tuple[int, int, int]:
    fnt_offset, fnt_size = struct.unpack_from("<II", rom, 0x40)
    fat_offset, fat_size = struct.unpack_from("<II", rom, 0x48)
    fnt = rom[fnt_offset : fnt_offset + fnt_size]
    directory_count = struct.unpack_from("<H", fnt, 6)[0]
    directories = {}
    for index in range(directory_count):
        directories[0xF000 + index] = struct.unpack_from(
            "<IHH", fnt, index * 8
        )[:2]

    def walk(directory_id: int, prefix: str) -> tuple[int, int, int] | None:
        position, file_id = directories[directory_id]
        while position < len(fnt):
            name_length = fnt[position]
            position += 1
            if name_length == 0:
                return None
            is_directory = bool(name_length & 0x80)
            name_length &= 0x7F
            name = fnt[position : position + name_length].decode("ascii")
            position += name_length
            if is_directory:
                child_id = struct.unpack_from("<H", fnt, position)[0]
                position += 2
                found = walk(child_id, f"{prefix}{name}/")
                if found:
                    return found
                continue
            current_name = f"{prefix}{name}"
            if current_name == wanted_name:
                if file_id * 8 + 8 > fat_size:
                    raise ValueError(f"Invalid NitroFS file ID {file_id}")
                start, end = struct.unpack_from(
                    "<II", rom, fat_offset + file_id * 8
                )
                return file_id, start, end
            file_id += 1
        return None

    result = walk(0xF000, "")
    if not result:
        raise ValueError(f"NitroFS file not found: {wanted_name}")
    return result


def replace_nitrofs_file(
    rom: bytearray, name: str, replacement: bytes
) -> None:
    file_id, start, end = nitrofs_file_info(rom, name)
    if len(replacement) <= end - start:
        rom[start : start + len(replacement)] = replacement
        rom[start + len(replacement) : end] = bytes(end - start - len(replacement))
        return

    fat_offset, fat_size = struct.unpack_from("<II", rom, 0x48)
    used_end = max(
        struct.unpack_from("<I", rom, offset + 4)[0]
        for offset in range(fat_offset, fat_offset + fat_size, 8)
    )
    new_start = (used_end + 0x1FF) & ~0x1FF
    new_end = new_start + len(replacement)
    if new_end > len(rom):
        raise ValueError(f"Not enough ROM space to relocate {name}")
    rom[new_start:new_end] = replacement
    fat_record = fat_offset + file_id * 8
    struct.pack_into("<II", rom, fat_record, new_start, new_end)
    rom[0x80:0x84] = max(
        struct.unpack_from("<I", rom, 0x80)[0], new_end
    ).to_bytes(4, "little")


def apply_title_prompt_patch(rom: bytearray) -> None:
    graphics_name = "grapharc/title/title_bg.NCGR_LZ"
    screen_name = "grapharc/title/title_bg.NSCR_LZ"
    palette_name = "grapharc/title/title_bg.NCLR"

    graphics_id, graphics_start, graphics_end = nitrofs_file_info(
        rom, graphics_name
    )
    graphics = bytearray(lz10_decompress(rom[graphics_start:graphics_end]))
    screen_id, screen_start, screen_end = nitrofs_file_info(rom, screen_name)
    screen = bytearray(lz10_decompress(rom[screen_start:screen_end]))
    palette_id, palette_start, palette_end = nitrofs_file_info(rom, palette_name)
    palette = bytearray(rom[palette_start:palette_end])

    if graphics[:4] != b"RGCN" or graphics[0x10:0x14] != b"RAHC":
        raise ValueError("Unsupported title NCGR")
    if screen[:4] != b"RCSN" or screen[0x10:0x14] != b"NRCS":
        raise ValueError("Unsupported title NSCR")
    if palette[:4] != b"RLCN" or palette[0x10:0x14] != b"TTLP":
        raise ValueError("Unsupported title NCLR")
    if struct.unpack_from("<I", graphics, 0x1C)[0] != 3:
        raise ValueError("Title background is not 4bpp")

    graphics_data_offset = struct.unpack_from("<I", graphics, 0x2C)[0] + 0x18
    graphics_data_size = struct.unpack_from("<I", graphics, 0x28)[0]
    tile_data = bytearray(
        graphics[
            graphics_data_offset : graphics_data_offset + graphics_data_size
        ]
    )
    screen_data_offset = 0x24
    screen_width, screen_height = struct.unpack_from("<HH", screen, 0x18)
    if (screen_width, screen_height) != (256, 256):
        raise ValueError("Unexpected title screen dimensions")

    def tile_pixel(tile_index: int, x: int, y: int) -> int:
        value = tile_data[tile_index * 32 + y * 4 + x // 2]
        return value >> 4 if x & 1 else value & 0xF

    def background_pixel(x: int, y: int) -> int:
        map_x, map_y = x // 8, y // 8
        entry = struct.unpack_from(
            "<H", screen, screen_data_offset + (map_y * 32 + map_x) * 2
        )[0]
        pixel_x, pixel_y = x & 7, y & 7
        if entry & 0x400:
            pixel_x = 7 - pixel_x
        if entry & 0x800:
            pixel_y = 7 - pixel_y
        return tile_pixel(entry & 0x3FF, pixel_x, pixel_y)

    banner_width, banner_height = 48, 8
    banner: list[list[int | None]] = [
        [None] * banner_width for _ in range(banner_height)
    ]

    def inside_rounded_rect(
        x: int, y: int, left: int, top: int, width: int, height: int, radius: int
    ) -> bool:
        right = left + width - 1
        bottom = top + height - 1
        nearest_x = min(max(x, left + radius), right - radius)
        nearest_y = min(max(y, top + radius), bottom - radius)
        dx, dy = x - nearest_x, y - nearest_y
        return dx * dx + dy * dy <= radius * radius

    def rounded_rect(
        left: int,
        top: int,
        width: int,
        height: int,
        radius: int,
        color: int,
    ) -> None:
        for y in range(max(0, top), min(banner_height, top + height)):
            for x in range(max(0, left), min(banner_width, left + width)):
                if inside_rounded_rect(x, y, left, top, width, height, radius):
                    banner[y][x] = color

    for y in range(banner_height):
        for x in range(banner_width):
            banner[y][x] = 11 if y < banner_height - 1 else 9

    glyphs = {
        "A": ("010", "101", "111", "101", "101"),
        "B": ("110", "101", "110", "101", "110"),
        "D": ("110", "101", "101", "101", "110"),
        "E": ("111", "100", "110", "100", "111"),
        "I": ("111", "010", "010", "010", "111"),
        "L": ("100", "100", "100", "100", "111"),
        "O": ("010", "101", "101", "101", "010"),
        "R": ("110", "101", "110", "101", "101"),
        "S": ("011", "100", "010", "001", "110"),
        "+": ("010", "010", "111", "010", "010"),
        " ": ("000",) * 5,
    }
    label = "A+B OR SLIDE"
    scale = 1
    spacing = 1
    label_width = sum(len(glyphs[character][0]) * scale for character in label)
    label_width += spacing * (len(label) - 1)
    text_x = (banner_width - label_width) // 2
    text_y = 1
    for character in label:
        glyph = glyphs[character]
        for glyph_y, row in enumerate(glyph):
            for glyph_x, value in enumerate(row):
                if value != "1":
                    continue
                for offset_y in range(scale):
                    for offset_x in range(scale):
                        banner[text_y + glyph_y * scale + offset_y][
                            text_x + glyph_x * scale + offset_x
                        ] = 12
        text_x += len(glyph[0]) * scale + spacing

    rotated: list[list[int | None]] = [
        [None] * banner_height for _ in range(banner_width)
    ]
    for y in range(banner_height):
        for x in range(banner_width):
            rotated[x][banner_height - 1 - y] = banner[y][x]

    destination_x, destination_y = 176, 72
    first_tile = 6
    next_tile = first_tile
    for tile_y in range(banner_width // 8):
        for tile_x in range(banner_height // 8):
            pixels = []
            for pixel_y in range(8):
                for pixel_x in range(8):
                    global_x = destination_x + tile_x * 8 + pixel_x
                    global_y = destination_y + tile_y * 8 + pixel_y
                    value = background_pixel(global_x, global_y)
                    overlay = rotated[tile_y * 8 + pixel_y][
                        tile_x * 8 + pixel_x
                    ]
                    pixels.append(value if overlay is None else overlay)
            packed = bytearray()
            for pixel in range(0, 64, 2):
                packed.append(pixels[pixel] | (pixels[pixel + 1] << 4))
            offset = next_tile * 32
            tile_data[offset : offset + 32] = packed
            map_offset = screen_data_offset + (
                (destination_y // 8 + tile_y) * 32
                + destination_x // 8
                + tile_x
            ) * 2
            struct.pack_into("<H", screen, map_offset, next_tile)
            next_tile += 1

    graphics[
        graphics_data_offset : graphics_data_offset + graphics_data_size
    ] = tile_data

    palette_data_offset = struct.unpack_from("<I", palette, 0x24)[0] + 0x18

    def rgb15(red: int, green: int, blue: int) -> int:
        return (red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10)

    struct.pack_into("<H", palette, palette_data_offset + 11 * 2, rgb15(255, 255, 255))
    struct.pack_into("<H", palette, palette_data_offset + 12 * 2, rgb15(0, 72, 80))

    compressed_graphics = lz10_compress(graphics)
    compressed_screen = lz10_compress(screen)
    if lz10_decompress(compressed_graphics) != graphics:
        raise ValueError("Title NCGR compression verification failed")
    if lz10_decompress(compressed_screen) != screen:
        raise ValueError("Title NSCR compression verification failed")
    _, next_file_start, _ = nitrofs_file_info(
        rom, "grapharc/title/title_bg_M.NSCR_LZ"
    )
    new_screen_end = screen_start + len(compressed_screen)
    if (
        graphics_start + len(compressed_graphics) > palette_start
        or new_screen_end > next_file_start
    ):
        raise ValueError("Modified title assets do not fit their original block")

    rom[graphics_start:palette_start] = bytes(palette_start - graphics_start)
    rom[
        graphics_start : graphics_start + len(compressed_graphics)
    ] = compressed_graphics
    rom[palette_start:palette_end] = palette
    rom[screen_start:next_file_start] = bytes(next_file_start - screen_start)
    rom[screen_start:new_screen_end] = compressed_screen
    fat_offset = struct.unpack_from("<I", rom, 0x48)[0]
    struct.pack_into(
        "<II",
        rom,
        fat_offset + graphics_id * 8,
        graphics_start,
        graphics_start + len(compressed_graphics),
    )
    struct.pack_into(
        "<II",
        rom,
        fat_offset + palette_id * 8,
        palette_start,
        palette_end,
    )
    struct.pack_into(
        "<II", rom, fat_offset + screen_id * 8, screen_start, new_screen_end
    )
    rom[0x15E:0x160] = crc16(rom[:0x15E]).to_bytes(2, "little")


def install_arm9_extension(rom: bytearray, code: bytes) -> int:
    arm9_offset = int.from_bytes(rom[0x20:0x24], "little")
    arm9_address = int.from_bytes(rom[0x28:0x2C], "little")
    arm9_size = int.from_bytes(rom[0x2C:0x30], "little")
    old_arm9_end = arm9_address + arm9_size

    autoload_start_field = arm9_offset + 0x02000B9C - arm9_address
    autoload_end_field = arm9_offset + 0x02000BA0 - arm9_address
    autoload_start = int.from_bytes(
        rom[autoload_start_field : autoload_start_field + 4], "little"
    )
    autoload_end = int.from_bytes(
        rom[autoload_end_field : autoload_end_field + 4], "little"
    )
    if autoload_end != old_arm9_end or autoload_end - autoload_start != 0x18:
        raise ValueError("Unexpected ARM9 autoload layout")

    extension_end = ARM9_EXTENSION_RAM + len(code)
    arena_low = (extension_end + 0x1F) & ~0x1F
    if arena_low >= ARM9_ARENA_HIGH:
        raise ValueError("ARM9 extension does not fit below ArenaHi")

    source_offset = arm9_offset + autoload_start - arm9_address
    old_autoload = bytes(rom[source_offset : source_offset + 0x18])
    new_autoload_offset = source_offset + len(code)
    new_autoload_start = autoload_start + len(code)
    new_autoload_end = new_autoload_start + 0x24
    new_arm9_size = arm9_size + len(code) + 0x0C

    table_offset = int.from_bytes(rom[0x50:0x54], "little")
    table_size = int.from_bytes(rom[0x54:0x58], "little")
    new_arm9_file_end = arm9_offset + new_arm9_size
    if not source_offset < table_offset < new_arm9_file_end:
        raise ValueError("ARM9 extension does not overlap the overlay table as expected")

    fat_offset = int.from_bytes(rom[0x48:0x4C], "little")
    fat_size = int.from_bytes(rom[0x4C:0x50], "little")
    used_end = max(
        int.from_bytes(rom[offset + 4 : offset + 8], "little")
        for offset in range(fat_offset, fat_offset + fat_size, 8)
    )
    for record in range(fat_offset, fat_offset + fat_size, 8):
        file_start, file_end = struct.unpack_from('<II', rom, record)
        if file_start >= new_arm9_file_end or file_end <= source_offset:
            continue
        if file_start < source_offset or file_end <= file_start:
            raise ValueError('Unexpected file overlap with ARM9 extension')
        new_start = (max(used_end, new_arm9_file_end) + 0x1FF) & ~0x1FF
        new_end = new_start + file_end - file_start
        if new_end > len(rom):
            raise ValueError('Not enough ROM space to relocate an overlapping file')
        rom[new_start:new_end] = bytes(rom[file_start:file_end])
        struct.pack_into('<II', rom, record, new_start, new_end)
        used_end = new_end

    new_table_offset = (max(used_end, new_arm9_file_end) + 0x1FF) & ~0x1FF
    new_table_end = new_table_offset + table_size
    if new_table_end > len(rom):
        raise ValueError("Not enough unused ROM space for the overlay table")

    rom[new_table_offset:new_table_end] = rom[table_offset : table_offset + table_size]
    rom[0x50:0x54] = new_table_offset.to_bytes(4, "little")
    rom[source_offset : source_offset + len(code)] = code
    rom[new_autoload_offset : new_autoload_offset + 0x18] = old_autoload
    struct.pack_into(
        "<III",
        rom,
        new_autoload_offset + 0x18,
        ARM9_EXTENSION_RAM,
        len(code),
        0,
    )
    rom[autoload_start_field : autoload_start_field + 4] = (
        new_autoload_start.to_bytes(4, "little")
    )
    rom[autoload_end_field : autoload_end_field + 4] = new_autoload_end.to_bytes(
        4, "little"
    )
    write_arm9(rom, 0x020313B0, arena_low.to_bytes(4, "little"))
    rom[0x2C:0x30] = new_arm9_size.to_bytes(4, "little")
    used_rom_size = max(
        int.from_bytes(rom[0x80:0x84], "little"), new_table_end
    )
    rom[0x80:0x84] = used_rom_size.to_bytes(4, "little")
    rom[0x15E:0x160] = crc16(rom[:0x15E]).to_bytes(2, "little")
    return ARM9_EXTENSION_RAM


def assemble(addr: int, source: str) -> bytes:
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM + KS_MODE_LITTLE_ENDIAN)
    encoded, _ = ks.asm(source, addr=addr)
    return bytes(encoded)


def route_ui_sound_calls(address: int, code: bytes, ui_sound_address: int) -> bytes:
    patched = bytearray(code)
    for offset in range(0, len(patched), 4):
        instruction = int.from_bytes(patched[offset : offset + 4], 'little')
        if instruction >> 24 != 0xEB:
            continue
        displacement = instruction & 0xFFFFFF
        if displacement & 0x800000:
            displacement -= 0x1000000
        site = address + offset
        if site + 8 + displacement * 4 == 0x0200C320:
            patched[offset : offset + 4] = assemble(
                site, f'bl 0x{ui_sound_address:08x}'
            )
    return bytes(patched)


def apply_ppf3(rom: bytearray, patch: bytes) -> int:
    if patch[:5] != b"PPF30":
        raise ValueError("Expected a PPF3.0 patch")

    changed = 0
    for offset, data in iter_ppf3_records(patch):
        rom[offset : offset + len(data)] = data
        changed += len(data)

    return changed


def iter_ppf3_records(patch: bytes):
    if patch[:5] != b"PPF30":
        raise ValueError("Expected a PPF3.0 patch")

    pos = 0x3C
    while pos < len(patch):
        if pos + 9 > len(patch):
            raise ValueError(f"Truncated PPF record at 0x{pos:x}")

        offset = int.from_bytes(patch[pos : pos + 8], "little")
        pos += 8
        size = patch[pos]
        pos += 1
        data = patch[pos : pos + size]
        pos += size

        if len(data) != size:
            raise ValueError(f"Truncated PPF payload at 0x{pos:x}")
        yield offset, data


def verify_ppf3_applied(rom: bytes, patch: bytes) -> int:
    matched = 0
    for offset, data in iter_ppf3_records(patch):
        if rom[offset : offset + len(data)] != data:
            raise ValueError(f"Touchless PPF record is not applied at 0x{offset:x}")
        matched += len(data)
    return matched


def apply_button_menu_patch(rom: bytearray) -> None:
    restore_original_guard = assemble(0x02038070, "bne 0x020380a4")
    write_arm9(rom, 0x02038070, restore_original_guard)

    hook_touch_event = assemble(
        0x020380C0,
        """
        ldr r1, guard_state
        ldr r1, [r1]
        cmp r1, #0
        bne done

        ldr r1, key_state
        ldrh r2, [r1]
        tst r2, #4
        bne 0x02053154

        ldr r0, touch_state
        ldrh r3, [r0]
        cmp r3, #0x80
        nop
        cmp r3, #0
        moveq r3, #0x80
        ldr r1, action_mask
        ands r1, r2, r1
        mov r1, #1
        strhne r1, [sp, #4]
        strhne r3, [sp]
        ldrh r3, [r0, #2]
        strhne r3, [sp, #2]

    done:
        ldrh r0, [sp, #4]
        b 0x02006418

    guard_state:
        .word 0x0226403c
    key_state:
        .word 0x02053610
    touch_state:
        .word 0x0205358c
    alignment:
        .word 0
    action_mask:
        .word 0x00000c03
        """,
    )
    if len(hook_touch_event) > 0x80:
        raise ValueError(f"touch event hook too large: {len(hook_touch_event)}")
    write_arm9(rom, 0x020380C0, hook_touch_event)

    touch_event_dispatch_branch = assemble(0x02006414, "b 0x02296f88")
    write_arm9(rom, 0x02006414, touch_event_dispatch_branch)

    title_touch_read_branch = assemble(0x020063FC, "bl 0x02005f98")
    write_arm9(rom, 0x020063FC, title_touch_read_branch)

    branch_to_touch_state = assemble(0x02005EA0, "b 0x02038140")
    write_arm9(rom, 0x02005EA0, branch_to_touch_state)

    hook_touch_state = assemble(
        0x02038140,
        """
        ldr r3, key_state
        ldrh r1, [r3]
        tst r1, #4
        bne 0x02038288
        ldr r12, [pc, #-0x2c]

        ldrh r2, [r3, #2]
        and r2, r2, #0x300
        cmp r2, #0x300
        subeq r2, pc, #0x3c
        eoreq r12, r12, #0x8000
        beq 0x0203826c

    combo_done:
        ldrh r1, [r3, #2]
        ands r1, r1, r12
        beq check_suppression
        tst r12, #0x2000
        bne check_lock
        b 0x02053148

    check_suppression:
        tst r12, #0x2000
        bne check_lock

    check_guard:
        ldr r2, guard_state
        ldr r2, [r2]
        cmp r2, #0
        bne check_lock

        mov r2, #0x80
        ldrh r1, [r3]
        tst r1, #0x1100
        movne r2, #0xc0
        bne set_touch

        ands r1, r1, r12
        bne held_action

    check_lock:
        tst r12, #0x8000
        beq original
        mov r1, #0
        str r1, [r0, #0x18]
        strh r1, [r0, #0x30]
        b 0x02005ebc

    held_action:
        b 0x0205317c
        nop

    set_touch:
        mov r1, #1
        str r1, [r0, #0x18]

    set_coordinates:
        strh r2, [r0, #0x2c]
        mov r2, #0x60
        strh r2, [r0, #0x2e]
        b 0x02005ebc

    original:
        mov r1, #0
        b 0x02005ea4

    key_state:
        .word 0x02053610
    guard_state:
        .word 0x0226403c
        """,
    )
    if len(hook_touch_state) > 0xC8:
        raise ValueError(f"touch state hook too large: {len(hook_touch_state)}")
    write_arm9(rom, 0x02038140, hook_touch_state)

    physical_button_touch_address = 0x02053168
    physical_button_touch_branch = assemble(
        0x02053148, f"b 0x{physical_button_touch_address:08x}"
    )
    write_arm9(rom, 0x02053148, physical_button_touch_branch)
    physical_button_touch = assemble(
        physical_button_touch_address,
        """
        ldrh r1, [r3, #2]
        mov r2, #0x80
        mov r1, #1
        strh r1, [r0, #0x30]
        b 0x020381e0
        """,
    )
    if len(physical_button_touch) > 0x34:
        raise ValueError(
            f"physical button touch helper too large: {len(physical_button_touch)}"
        )
    write_arm9(rom, physical_button_touch_address, physical_button_touch)

    select_event_helper = assemble(
        0x02053154,
        """
        mov r3, #0xf1
        add r0, pc, #4
        cmp r3, #0
        b 0x02038100
        .word 0x002200f1
        """,
    )
    write_arm9(rom, 0x02053154, select_event_helper)

    branch_to_pad_code_fallback = assemble(0x0200F85C, "b 0x02038208")
    write_arm9(rom, 0x0200F85C, branch_to_pad_code_fallback)

    branch_to_pad_event_fallback = assemble(0x0200F884, "bne 0x02038214")
    write_arm9(rom, 0x0200F884, branch_to_pad_event_fallback)

    pad_input_fallback = assemble(
        0x02038208,
        """
    pad_code_return:
        cmp r0, #0
        bleq 0x02038230

    pad_code_done:
        pop {r4, pc}

    pad_event_return:
        bl get_pad_code
        cmp r0, #0
        strne r0, [r5]
        movne r0, #0
        moveq r0, #1
        add sp, sp, #0x14
        pop {r3, r4, r5, r6, pc}

    get_pad_code:
        ldr r1, key_state
        ldrh r0, [r1, #2]
        ands r0, r0, #0xf0
        bne dpad_found

        ldrh r0, [r1, #6]
        ands r0, r0, #0xf0
        moveq r0, #0
        bxeq lr

    dpad_found:
        mov r1, #1

    find_bit:
        rsb r2, r0, #0
        and r0, r0, r2
        clz r2, r0
        rsb r2, r2, #31
        add r0, r1, r2
        bx lr

    key_state:
        .word 0x02053610
        """,
    )
    if len(pad_input_fallback) > 0x80:
        raise ValueError(f"pad input fallback hook too large: {len(pad_input_fallback)}")
    write_arm9(rom, 0x02038208, pad_input_fallback)

    # The touch reader is a leaf routine: keep its LR when branching to sound.
    touch_lock_sound = assemble(
        0x0203826C,
        """
        push {r0, r1, r2, r3, r12, lr}
        str r12, [r2]
        mov r0, #0
        mov r1, #0x23
        nop
        bl 0x0200c320
        pop {r0, r1, r2, r3, r12, lr}
        """,
    )
    if len(touch_lock_sound) > 0x1C:
        raise ValueError(f"touch lock sound helper too large: {len(touch_lock_sound)}")
    write_arm9(rom, 0x0203826C, touch_lock_sound)

    select_touch_handler = assemble(
        0x02038288,
        """
        ldr r2, coordinates
        mov r1, #1
        str r1, [r0, #0x18]
        str r1, [r0, #0x30]
        str r2, [r0, #0x2c]
        bx lr

    coordinates:
        .word 0x002200f1
        """,
    )
    if len(select_touch_handler) > 0x1C:
        raise ValueError(
            f"select touch handler too large: {len(select_touch_handler)}"
        )
    write_arm9(rom, 0x02038288, select_touch_handler)

    title_main_loop_filter = assemble(
        0x020531D4,
        """
        b 0x02053184
        and r2, r1, #3
        cmp r2, #3
        bne original_touch_update
        ldr r2, title_obj
        ldr r3, [r2, #0xbb4]
        cmp r3, #1
        bne original_touch_update
        mov r3, #0
        str r3, [r0]
        mov r3, #1
        str r3, [r2, #0xc3c]
        b 0x02005ec8

    original_touch_update:
        b 0x02005ec8

    title_obj:
        .word 0
        """,
    )
    if len(title_main_loop_filter) > 0x48:
        raise ValueError(
            f"title main loop filter too large: {len(title_main_loop_filter)}"
        )
    write_arm9(rom, 0x020531D4, title_main_loop_filter)

    save_menu_heartbeat = assemble(
        0x02053184,
        """
        ldr r1, [pc, #0x84]
        ldr r2, [r1]
        tst r2, #0x4000
        bicne r2, r2, #0x4000
        biceq r2, r2, #0x2000
        b 0x0205313c
        """,
    )
    if len(save_menu_heartbeat) > 0x18:
        raise ValueError(
            f"save menu heartbeat too large: {len(save_menu_heartbeat)}"
        )
    write_arm9(rom, 0x02053184, save_menu_heartbeat)

    title_pointer_capture = assemble(
        0x02053120,
        """
        ldr r2, title_pointer
        str r4, [r2]
        ldr r1, [r4, #0xc14]
        bx lr

    title_pointer:
        .word 0x0205320c
        """,
    )
    if len(title_pointer_capture) > 0x1C:
        raise ValueError(
            f"title pointer capture too large: {len(title_pointer_capture)}"
        )
    write_arm9(rom, 0x02053120, title_pointer_capture)

    save_menu_heartbeat_finish = assemble(
        0x0205313C,
        """
        str r2, [r1]
        ldr r1, [r0]
        b 0x020531d8
        """,
    )
    if len(save_menu_heartbeat_finish) > 0x0C:
        raise ValueError(
            "save menu heartbeat finish too large: "
            f"{len(save_menu_heartbeat_finish)}"
        )
    write_arm9(rom, 0x0205313C, save_menu_heartbeat_finish)
    write_arm9(rom, 0x02053210, (0x0203812C).to_bytes(4, "little"))

    write_arm9(rom, 0x020380B8, bytes(8))

    restore_perfect_sound_call = assemble(0x02284FC8, "mov r2, r6")
    write_ov0(rom, 0x02284FC8, restore_perfect_sound_call)

    restore_ov1_noop = assemble(0x02287D7C, "bl 0x02288638")
    write_ov1(rom, 0x02287D7C, restore_ov1_noop)

    title_main_loop_filter_branch = assemble(0x02000F00, "bl 0x020531d4")
    write_arm9(rom, 0x02000F00, title_main_loop_filter_branch)

    save_menu_input_helper = assemble(
        0x0205304C,
        """
        mov r4, r0
        ldr r2, [r4, #0xbb4]
        ldr r3, action_mask_address
        ldr r0, [r3]
        orr r0, r0, #0x4000
        orr r0, r0, #0x2000
        str r0, [r3]
        b 0x020530c0

    action_mask_address:
        .word 0x0203812c
        """,
    )
    if len(save_menu_input_helper) > 0x28:
        raise ValueError(
            f"save menu input helper too large: {len(save_menu_input_helper)}"
        )
    write_arm9(rom, 0x0205304C, save_menu_input_helper)

    save_menu_action_helper = assemble(
        0x020530C0,
        """
        ldr r0, key_state
        ldrh r1, [r0, #2]
        cmp r2, #0
        beq 0x02287140
        cmp r2, #4
        beq 0x02289b9c
        cmp r2, #6
        bne done
        ands r3, r1, #0xf3
        bne 0x022872a8
    done:
        bx lr

    key_state:
        .word 0x02053610
        """,
    )
    if len(save_menu_action_helper) > 0x36:
        raise ValueError(
            f"save menu action helper too large: {len(save_menu_action_helper)}"
        )
    write_arm9(rom, 0x020530C0, save_menu_action_helper)

    write_arm9(rom, 0x02053070, bytes(4))

    title_pointer_capture_call = assemble(0x02287EB8, "bl 0x02053120")
    write_ov45(rom, 0x02287EB8, title_pointer_capture_call)

    save_menu_input_dispatcher = assemble(
        0x02289AF8,
        """
        b 0x0205304c
        """,
    )
    if len(save_menu_input_dispatcher) > 0x08:
        raise ValueError(
            f"save menu input dispatcher too large: {len(save_menu_input_dispatcher)}"
        )

    save_menu_click_helper = assemble(
        0x02289A9C,
        """
        push {r1, lr}
        mov r0, r4
        bl 0x02288764
        pop {r1, lr}
        mov r0, r4
        b 0x022888f0
        """,
    )
    if len(save_menu_click_helper) > 0x18:
        raise ValueError(
            f"save menu click helper too large: {len(save_menu_click_helper)}"
        )

    save_cursor_sound_helper = assemble(
        0x02289C28,
        """
        push {r0, r1, lr}
        mov r0, #0
        mov r1, #0x35
        bl 0x0200c320
        pop {r0, r1, pc}
        """,
    )
    if len(save_cursor_sound_helper) > 0x18:
        raise ValueError(
            f"save cursor sound helper too large: {len(save_cursor_sound_helper)}"
        )

    save_slot_input_helper = assemble(
        0x02287140,
        """
        tst r1, #1
        bne 0x022870e8
        ands r1, r1, #0xf0
        bxeq lr

    navigate:
        ldr r2, [r4, #0xc60]
        tst r1, #0x60
        addeq r2, r2, #1
        addne r2, r2, #2
        b 0x02287108
        """,
    )
    if len(save_slot_input_helper) > 0x24:
        raise ValueError(
            f"save slot input helper too large: {len(save_slot_input_helper)}"
        )

    save_slot_navigation_finish = assemble(
        0x02287108,
        """
        cmp r2, #3
        subge r2, r2, #3
        str r2, [r4, #0xc60]
        b 0x02289c28
        """,
    )
    if len(save_slot_navigation_finish) > 0x14:
        raise ValueError(
            "save slot navigation finish too large: "
            f"{len(save_slot_navigation_finish)}"
        )

    save_slot_select = assemble(
        0x022870E8,
        """
        ldr r1, [r4, #0xc60]
        add r1, r4, r1, lsl #2
        ldr r1, [r1, #0xbf4]
        mov r0, r4
        b 0x02288764
        """,
    )
    if len(save_slot_select) > 0x14:
        raise ValueError(
            f"save slot select too large: {len(save_slot_select)}"
        )

    save_grid_action_helper = assemble(
        0x02287248,
        """
        tst r1, #2
        ldrne r1, [r4, #0xc10]
        bne 0x02289a9c
        mov r0, #0
        str r0, [r4, #0xc84]
        add r1, r4, r0, lsl #2
        ldr r1, [r1, #0xc24]
        b 0x02287374
        """,
    )
    if len(save_grid_action_helper) > 0x20:
        raise ValueError(
            f"save grid action helper too large: {len(save_grid_action_helper)}"
        )

    save_grid_action_finish = assemble(
        0x02287374,
        """
        mov r0, r4
        b 0x02289a9c
        """,
    )
    if len(save_grid_action_finish) > 0x10:
        raise ValueError(
            "save grid action finish too large: "
            f"{len(save_grid_action_finish)}"
        )

    save_grid_navigation_helper = assemble(
        0x02289B9C,
        """
        ldr r2, [r4, #0xc84]
        tst r1, #3
        bne 0x02287248
        ands r1, r1, #0xf0
        bxeq lr
        tst r1, #0x60
        addeq r2, r2, #1
        addne r2, r2, #14
        cmp r2, #15
        subge r2, r2, #15
        str r2, [r4, #0xc84]
        b 0x02289c28
        """,
    )
    if len(save_grid_navigation_helper) > 0x34:
        raise ValueError(
            f"save grid navigation helper too large: {len(save_grid_navigation_helper)}"
        )

    save_menu_confirmation_helper = assemble(
        0x022872A8,
        """
        tst r1, #2
        bne 0x022874d0
        tst r1, #1
        bne 0x022873e8
        b 0x0228730c
        """,
    )
    if len(save_menu_confirmation_helper) > 0x18:
        raise ValueError(
            "save menu confirmation helper too large: "
            f"{len(save_menu_confirmation_helper)}"
        )

    save_confirmation_navigation = assemble(
        0x0228730C,
        """
        tst r1, #0x60
        movne r2, #0
        moveq r2, #1
        str r2, [r4, #0xc84]
        b 0x02289c28
        """,
    )
    if len(save_confirmation_navigation) > 0x18:
        raise ValueError(
            "save confirmation navigation too large: "
            f"{len(save_confirmation_navigation)}"
        )

    save_confirmation_activate = assemble(
        0x022873E8,
        """
        ldr r2, [r4, #0xc84]
        cmp r2, #0
        beq 0x0228745c
        b 0x022874d0
        """,
    )
    if len(save_confirmation_activate) > 0x10:
        raise ValueError(
            "save confirmation activate too large: "
            f"{len(save_confirmation_activate)}"
        )

    save_confirmation_yes = assemble(
        0x0228745C,
        """
        ldr r1, [r4, #0xc1c]
        b 0x02289a9c
        """,
    )
    if len(save_confirmation_yes) > 0x10:
        raise ValueError(
            f"save confirmation yes too large: {len(save_confirmation_yes)}"
        )

    save_confirmation_no = assemble(
        0x022874D0,
        """
        ldr r1, [r4, #0xc20]
        b 0x02289a9c
        """,
    )
    if len(save_confirmation_no) > 0x10:
        raise ValueError(
            f"save confirmation no too large: {len(save_confirmation_no)}"
        )

    restore_save_menu_release = assemble(0x022888F4, "mov r6, r0")
    write_ov46(rom, 0x022888F4, restore_save_menu_release)


def apply_game_select_patch(rom: bytearray) -> None:
    helper_address = 0x0228F220
    helper = assemble(
        helper_address,
        """
        push {r3, r4, r5, lr}
        push {r6, r7, r8, r9}
        mov r4, r0

        ldr r1, action_mask
        ldr r2, [r1]
        bic r2, r2, #0x10000
        orr r2, r2, #0x6000
        str r2, [r1]

        ldr r5, cursor_state
        ldr r6, [r5, #12]
        cmp r6, #0
        beq update_ready
        ldr r0, key_state
        ldrh r0, [r0]
        tst r0, #1
        bne done
        mov r0, #0
        str r0, [r5, #12]
        mov r0, r6
        bl 0x02287db4
        b return_from_update

    update_ready:
        add r0, r4, #0x1000
        ldr r0, [r0, #0x18c]
        cmp r0, #1
        beq selected_description

        mov r0, r4
        bl 0x0228bbd0
        cmp r0, #0
        bne done

        ldr r5, cursor_state
        ldr r9, [r5]
        cmp r9, #0
        beq find_first
        ldr r8, [r5, #4]
        cmp r8, #0x19
        blt validate_tile_cursor
        cmp r8, #0x1d
        bge validate_tile_cursor
        add r2, r4, #0xf00
        sub r1, r8, #0x17
        ldr r2, [r2, r1, lsl #2]
        cmp r9, r2
        bne reset_cursor
        b have_cursor

    validate_tile_cursor:
        ldr r2, [r9]
        ldr r1, tile_vtable
        cmp r2, r1
        bne reset_cursor
        ldr r2, [r9, #8]
        cmp r2, #0
        bne tile_cursor_visible
        ldr r2, [r9, #0x90]
        cmp r2, #0
        beq reset_cursor
    tile_cursor_visible:
        ldr r2, [r9, #0x94]
        cmp r2, #2
        beq selected_mode
        b have_cursor

    reset_cursor:
        mov r0, #0
        str r0, [r5]
        str r0, [r5, #4]
        str r0, [r5, #12]

    find_first:
        add r6, r4, #0xb00
        add r6, r6, #0xe8
        mov r8, #0

    first_loop:
        ldr r7, [r6, r8, lsl #2]
        cmp r7, #0
        beq first_next
        ldr r2, [r7]
        ldr r1, tile_vtable
        cmp r2, r1
        bne first_next
        ldr r2, [r7, #8]
        cmp r2, #0
        beq first_next
        mov r0, r7
        bl is_playable
        cmp r0, #0
        bne first_found

    first_next:
        add r8, r8, #1
        cmp r8, #0x37
        blt first_loop
        b done

    first_found:
        str r7, [r5]
        str r8, [r5, #4]
        mov r9, r7
        mov r0, r7
        mov r1, #1
        bl 0x02288e7c

    have_cursor:
        adr r0, pending_direction
        ldr r1, [r0]
        cmp r1, #0
        beq read_direction
        mov r2, #0
        str r2, [r0]
        mov r0, r1
        b navigate

    read_direction:
        ldr r0, key_state
        ldrh r0, [r0, #2]
        and r1, r0, #3
        cmp r1, #3
        beq done

    navigate:
        ands r1, r0, #0xf0
        beq check_accept
        ldr r5, cursor_state
        ldr r8, [r5, #4]
        tst r0, #0x10
        bne move_right
        tst r0, #0x20
        bne move_left
        tst r0, #0x40
        bne move_up
        tst r0, #0x80
        bne move_down
        b done

    move_right:
        mov r5, #1
        b move_horizontal

    move_left:
        mvn r5, #0
        b move_horizontal

    move_horizontal:
        cmp r8, #0x19
        blt horizontal_tile
        cmp r8, #0x1d
        bge horizontal_tile
        sub r2, r8, #0x19
        mvn r6, #0
        b horizontal_next

    horizontal_tile:
        ldr r2, [r9, #0xa0]
        cmp r2, #5
        subgt r2, r2, #1
        ldr r6, [r9, #0x9c]
        cmp r8, #0x1e
        addge r6, r6, #5

    horizontal_next:
        add r6, r6, r5
        cmn r6, #1
        blt done
        beq horizontal_side
        cmp r6, #10
        bge done
        mov r1, #0
        mov r3, r2

    horizontal_row:
        add r8, r3, r3, lsl #2
        add r8, r8, r6
        cmp r6, #5
        addge r8, r8, #25
        bl visible_tile
        cmp r0, #0
        bne set_cursor
        cmp r3, r2
        bne horizontal_advance
        cmp r1, #0
        bne horizontal_advance
        mov r1, #1
        mov r3, #0
        b horizontal_row

    horizontal_advance:
        add r3, r3, #1
        cmp r3, #5
        blt horizontal_row
        b horizontal_next

    horizontal_side:
        cmp r5, #0
        bge done
        cmp r2, #3
        movgt r2, #3
        add r8, r2, #0x19
        b navigation_side

    move_up:
        cmp r8, #0x19
        blt up_tile
        cmp r8, #0x1d
        bge up_tile
        cmp r8, #0x19
        beq done
        sub r8, r8, #1
        b navigation_side

    up_tile:
        cmp r8, #0x1e
        movlt r6, #0
        movge r6, #0x1e
    up_next:
        sub r8, r8, #5
        cmp r8, r6
        blt done
        bl visible_tile
        cmp r0, #0
        beq up_next
        b set_cursor

    move_down:
        cmp r8, #0x19
        blt down_tile
        cmp r8, #0x1d
        bge down_tile
        cmp r8, #0x1c
        beq done
        add r8, r8, #1
        b navigation_side

    down_tile:
        cmp r8, #0x1e
        movlt r6, #0x19
        movge r6, #0x37
    down_next:
        add r8, r8, #5
        cmp r8, r6
        bge done
        bl visible_tile
        cmp r0, #0
        beq down_next
        b set_cursor

    navigation_side:
        add r0, r4, #0xf00
        sub r1, r8, #0x17
        ldr r7, [r0, r1, lsl #2]
        cmp r7, #0
        beq done
        b set_cursor

    set_cursor:
        cmp r7, r9
        beq done
        ldr r0, cursor_sound_flag
        mov r1, #1
        str r1, [r0]
        ldr r5, cursor_state
        ldr r6, [r5, #4]
        cmp r6, #0x19
        blt clear_tile_cursor
        cmp r6, #0x1d
        bge clear_tile_cursor
        mov r0, r9
        bl 0x02287f20
        b store_cursor

    clear_tile_cursor:
        mov r0, r9
        mov r1, #0
        bl 0x02288e7c

    store_cursor:
        ldr r5, cursor_state
        str r7, [r5]
        str r8, [r5, #4]
        cmp r8, #0x19
        blt set_tile_cursor
        cmp r8, #0x1d
        bge set_tile_cursor
        ldr r3, game_state
        ldr r3, [r3]
        mov r0, #1
        strh r0, [r3, #0xa6]
        mov r0, #4
        strh r0, [r3, #0xa8]
        mov r0, r4
        mov r1, #0
        mov r2, #0x2b
        bl 0x0228b00c
        mov r0, r7
        bl 0x02287f78
        b done

    set_tile_cursor:
        mov r0, r7
        mov r1, #1
        bl 0x02288e7c

        ldr r0, [r7, #0x9c]
        cmp r0, #0
        moveq r1, #2
        mvneq r2, #0x3f
        beq store_view_column
        cmp r0, #4
        moveq r1, #0
        moveq r2, #0x40
        movne r1, #1
        movne r2, #0

    store_view_column:
        ldr r3, game_state
        ldr r3, [r3]
        strh r1, [r3, #0xa6]
        ldr r0, [r7, #0xa0]
        cmp r0, #5
        movle r0, #0
        subgt r0, r0, #5
        rsb r1, r0, #5
        strh r1, [r3, #0xa8]
        mov r1, #0x2b
        mul r1, r0, r1
        mov r0, r4
        mov r3, r2
        mov r2, r1
        mov r1, r3
        bl 0x0228b00c

        mov r0, r7
        mov r1, r4
        bl play_cursor_sound
        b done

    check_accept:
        ldr r0, key_state
        ldrh r0, [r0, #2]
        tst r0, #1
        beq done
        ldr r5, cursor_state
        ldr r8, [r5, #4]
        cmp r8, #0x19
        blt accept_tile
        cmp r8, #0x1d
        bge accept_tile
        mov r0, #0
        str r0, [r9, #0x64]
        mov r0, r9
        bl 0x02287cf4
        ldr r5, cursor_state
        str r9, [r5, #12]
        b done

    accept_tile:
        mov r0, r9
        bl is_playable
        cmp r0, #0
        beq locked_accept
        mov r0, r9
        mov r1, #0
        bl 0x022888d0
        mov r0, #0
        mov r1, #0x24
        bl 0x0200c320
        b done

    locked_accept:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320
        b done

    selected_description:
        ldr r0, key_state
        ldrh r0, [r0, #2]
        and r1, r0, #3
        cmp r1, #3
        beq done
        tst r0, #3
        beq description_direction
        mov r8, r0
        add r0, r4, #0x1000
        ldr r5, [r0, #0x190]
        ldr r6, [r0, #0x194]
        add r9, r4, #0xb00
        add r9, r9, #0xe8
        mov r3, #0x37

    selected_search:
        ldr r7, [r9], #4
        cmp r7, #0
        beq selected_next
        ldr r0, [r7]
        ldr r1, tile_vtable
        cmp r0, r1
        bne selected_next
        ldr r0, [r7, #0x94]
        cmp r0, #2
        bne selected_next
        ldr r0, [r7, #0x9c]
        cmp r0, r5
        bne selected_next
        ldr r0, [r7, #0xa0]
        cmp r0, r6
        bne selected_next
        tst r8, #1
        beq cancel_description
        sub r0, r7, #0x94
        mov r1, #0
        str r1, [r0, #0x64]
        bl 0x02287cf4
        ldr r5, cursor_state
        sub r0, r7, #0x94
        str r0, [r5, #12]
        b done

    selected_next:
        subs r3, r3, #1
        bne selected_search
        b done

    description_direction:
        ands r1, r0, #0xf0
        beq done
        adr r2, pending_direction
        str r1, [r2]
        mov r0, r4
        bl 0x0228aea0
        b done

    cancel_description:
        adr r0, pending_direction
        mov r1, #0
        str r1, [r0]
        mov r0, r4
        bl 0x0228aea0
        b done

    selected_mode:
        ldr r0, key_state
        ldrh r0, [r0, #2]
        and r1, r0, #3
        cmp r1, #3
        beq done
        tst r0, #1
        bne confirm_selected
        tst r0, #2
        beq done
        mov r0, r4
        bl 0x0228aea0
        b done

    confirm_selected:
        sub r0, r9, #0x94
        bl 0x02287fec
        b return_from_update

    done:
        ldr r0, cursor_sound_flag
        mov r1, #0
        str r1, [r0]
        pop {r6, r7, r8, r9}
        mov r0, r4
        b 0x0228acb0

    return_from_update:
        pop {r6, r7, r8, r9}
        pop {r3, r4, r5, pc}

    visible_tile:
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r7, [r0, r8, lsl #2]
        cmp r7, #0
        beq tile_unavailable
        ldr r0, [r7]
        ldr r12, tile_vtable
        cmp r0, r12
        bne tile_unavailable
        ldr r0, [r7, #8]
        cmp r0, #0
        bxne lr
        ldr r0, [r7, #0x90]
        bx lr

    tile_unavailable:
        mov r0, #0
        bx lr

    is_playable:
        ldr r0, [r0, #8]
        bx lr

    play_cursor_sound:
        push {r4, r5, r6, lr}
        mov r4, r0
        ldr r0, [r1, #8]
        cmp r0, #0
        beq cursor_sound_done
        ldr r5, [r0, #0x5c]
        cmp r5, #0
        beq cursor_sound_done
        ldr r0, audio_address_low
        cmp r5, r0
        blo cursor_sound_done
        ldr r0, audio_address_high
        cmp r5, r0
        bhs cursor_sound_done
        ldr r0, [r4, #8]
        cmp r0, #0
        bne check_perfect
        mov r0, r5
        ldr r1, [r5, #0x1c]
        sub r1, r1, #0x40
        bl 0x0200c4d0
        b cursor_sound_done

    check_perfect:
        ldr r0, game_state
        ldr r0, [r0]
        ldr r1, [r4, #0x9c]
        ldr r2, [r4, #0xa0]
        bl 0x0201598c
        cmp r0, #0
        beq cursor_sound_done
        mov r0, r5
        ldr r1, [r5, #0x1c]
        add r1, r1, #0x40
        bl 0x0200c4d0

    cursor_sound_done:
        pop {r4, r5, r6, pc}

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
    cursor_state:
        .word 0x0228f208
    cursor_sound_flag:
        .word 0x0228f218
    pending_direction:
        .word 0
    tile_vtable:
        .word 0x0228d3e0
    game_state:
        .word 0x0228f204
    audio_address_low:
        .word 0x02000000
    audio_address_high:
        .word 0x02400000
        """,
    )

    expected_address = relocate_overlay_with_code(rom, 18, helper)
    if expected_address != helper_address:
        raise ValueError(
            f"Unexpected overlay 18 helper address: 0x{expected_address:08x}"
        )
    game_select_update_hook = assemble(0x0228ACAC, f"b 0x{helper_address:08x}")
    write_overlay(rom, 18, 0x0228ACAC, game_select_update_hook)


def apply_extra_menu_patches(rom: bytearray, native_event_tail: bytes) -> None:
    extension_address = ARM9_EXTENSION_RAM
    cursor_flag_placeholder = (0x0228F218).to_bytes(4, 'little')
    shared_state = bytes(8)
    touch_event_dispatch_address = extension_address + len(shared_state)
    if touch_event_dispatch_address != 0x02296F88:
        raise ValueError(
            "Unexpected virtual touch event dispatcher address: "
            f"0x{touch_event_dispatch_address:08x}"
        )
    touch_event_dispatch = assemble(
        touch_event_dispatch_address,
        """
        ldr r1, control_state
        ldr r1, [r1]
        ldrh r0, [sp, #4]
        cmp r0, #0
        beq no_physical_touch
        tst r1, #0x8000
        bne block_physical_touch
        b 0x02006418

    no_physical_touch:
        tst r1, #0x2000
        beq original
        ldr r2, virtual_touch_state
        ldr r1, [r2]
        cmp r1, #0
        beq suppress_generic_buttons
        cmp r1, #0x100
        beq suppress_virtual_buttons
        subs r1, r1, #1
        moveq r1, #0x100
        str r1, [r2]
        beq virtual_release
        ldr r1, [r2, #4]
        str r1, [sp]
        mov r0, #1
        strh r0, [sp, #4]
        b 0x02006418

    suppress_virtual_buttons:
        ldr r3, key_state
        ldrh r1, [r3]
        tst r1, #3
        bne virtual_release
        mov r1, #0
        str r1, [r2]

    suppress_generic_buttons:
        b 0x02006418

    virtual_release:
        mov r0, #0
        strh r0, [sp, #4]
        b 0x02006418

    block_physical_touch:
        mov r0, #0
        strh r0, [sp, #4]
        b 0x02006418

    original:
        b 0x020380c0

    control_state:
        .word 0x0203812c
    key_state:
        .word 0x02053610
    virtual_touch_state:
        .word 0x02296f80
        """,
    )
    medal_helper_address = touch_event_dispatch_address + len(touch_event_dispatch)
    medal_helper = assemble(
        medal_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, lr}
        mov r4, r0
        ldr r0, action_mask
        ldr r1, [r0]
        orr r1, r1, #0x6000
        str r1, [r0]
        ldr r6, cursor_state
        ldr r0, scene_state
        ldr r1, [r0]
        cmp r1, r4
        beq scene_ready
        str r4, [r0]
        mvn r1, #0
        str r1, [r6]

    scene_ready:
        ldr r5, [r6]
        cmp r5, #4
        bls have_cursor
        mov r5, #0
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r0, [r0]
        cmp r0, #0
        beq input_done
        str r5, [r6]
        bl 0x02285fb8

    have_cursor:
        ldr r0, key_state
        ldrh r1, [r0, #2]
        and r2, r1, #3
        cmp r2, #3
        beq input_done
        tst r1, #2
        bne activate_back
        tst r1, #1
        bne activate_current
        ands r2, r1, #0xc0
        beq input_done

        mov r2, #1
        tst r1, #0x40
        mvnne r2, #0
        add r3, r5, r2
        cmp r3, #5
        bge input_done
        cmp r3, #0
        blt input_done

        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r0, [r0, r5, lsl #2]
        bl 0x02285fa0
        mov r5, r3
        str r5, [r6]
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r0, [r0, r5, lsl #2]
        bl 0x02285fb8
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
        b input_done

    activate_back:
        mov r5, #4

    activate_current:
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r5, [r0, r5, lsl #2]
        ldr r0, [r5, #8]
        cmp r0, #0
        beq locked
        mov r0, r5
        bl 0x02285ebc
        mov r0, r5
        bl 0x02285f24
        b input_done

    locked:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320

    input_done:
        pop {r0, r1, r2, r3, r4, r5, r6, lr}
        push {r4, lr}
        b 0x02287a68

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
    cursor_state:
        .word cursor_value
    scene_state:
        .word scene_value
    cursor_value:
        .word 0xffffffff
    scene_value:
        .word 0
        """,
    )

    battle_helper_address = medal_helper_address + len(medal_helper)
    battle_helper = assemble(
        battle_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, lr}
        mov r4, r0
        ldr r6, cursor_state
        ldr r0, scene_state
        ldr r1, [r0]
        cmp r1, r4
        beq scene_ready
        str r4, [r0]
        mvn r1, #0
        str r1, [r6]

    scene_ready:
        ldr r0, key_state
        ldrh r1, [r0, #2]
        and r2, r1, #3
        cmp r2, #3
        beq input_done
        add r0, r4, #0xc00
        ldr r5, [r0, #8]
        cmp r5, #0
        beq menu_input
        ldr r0, [r5, #8]
        cmp r0, #0
        beq menu_input
        tst r1, #3
        beq input_done
        mov r0, r5
        bl 0x02286644
        mov r0, r5
        bl 0x02285f24
        b input_done

    menu_input:
        ldr r5, [r6]
        cmp r5, #4
        bls have_cursor
        mov r5, #0
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0]
        cmp r0, #0
        beq input_done
        str r5, [r6]
        bl 0x02285fb8

    have_cursor:
        tst r1, #2
        bne activate_back
        tst r1, #1
        bne activate_current
        ands r2, r1, #0xc0
        beq input_done

        mov r2, #1
        tst r1, #0x40
        mvnne r2, #0
        add r3, r5, r2
        cmp r3, #5
        bge input_done
        cmp r3, #0
        blt input_done

        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0, r5, lsl #2]
        cmp r0, #0
        beq set_new_cursor
        bl 0x02285fa0

    set_new_cursor:
        mov r5, r3
        str r5, [r6]
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0, r5, lsl #2]
        cmp r0, #0
        beq play_cursor_sound
        bl 0x02285fb8

    play_cursor_sound:
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
        b input_done

    activate_back:
        mov r5, #4

    activate_current:
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r5, [r0, r5, lsl #2]
        cmp r5, #0
        beq locked
        ldr r0, [r5, #8]
        cmp r0, #0
        beq locked
        mov r0, r5
        bl 0x02285ebc
        mov r0, r5
        bl 0x02285f24
        b input_done

    locked:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320

    input_done:
        pop {r0, r1, r2, r3, r4, r5, r6, lr}
        push {r4, lr}
        b 0x02287f5c

    key_state:
        .word 0x02053610
    cursor_state:
        .word cursor_value
    scene_state:
        .word scene_value
    cursor_value:
        .word 0xffffffff
    scene_value:
        .word 0
        """,
    )

    signup_helper_address = battle_helper_address + len(battle_helper)
    signup_helper = assemble(
        signup_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, lr}
        mov r4, r0
        ldr r0, action_mask
        ldr r1, [r0]
        orr r1, r1, #0x6000
        str r1, [r0]

        ldr r6, cursor_state
        ldr r0, scene_state
        ldr r1, [r0]
        cmp r1, r4
        beq scene_ready
        str r4, [r0]
        mvn r1, #0
        str r1, [r6]

    scene_ready:
        ldr r5, [r6]
        cmp r5, #1
        bls have_cursor
        mov r5, #0
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0]
        cmp r0, #0
        beq input_done
        str r5, [r6]
        bl 0x02285fb8

    have_cursor:
        ldr r0, key_state
        ldrh r1, [r0, #2]
        and r2, r1, #3
        cmp r2, #3
        beq input_done
        tst r1, #2
        bne activate_back
        tst r1, #1
        bne activate_current
        ands r2, r1, #0xc0
        beq input_done

        mov r2, #1
        tst r1, #0x40
        movne r2, #0
        cmp r2, r5
        beq input_done

        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0, r5, lsl #2]
        cmp r0, #0
        beq set_new_cursor
        bl 0x02285fa0

    set_new_cursor:
        eor r5, r5, #1
        str r5, [r6]
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r0, [r0, r5, lsl #2]
        cmp r0, #0
        beq play_cursor_sound
        bl 0x02285fb8

    play_cursor_sound:
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
        b input_done

    activate_back:
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r5, [r0]
        b activate_object

    activate_current:
        add r0, r4, #0xb00
        add r0, r0, #0xec
        ldr r5, [r0, r5, lsl #2]

    activate_object:
        cmp r5, #0
        beq locked
        ldr r0, [r5, #8]
        cmp r0, #0
        beq locked
        mov r0, r5
        bl 0x02285ebc
        mov r0, r5
        bl 0x02285f24
        b input_done

    locked:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320

    input_done:
        pop {r0, r1, r2, r3, r4, r5, r6, lr}
        push {r3, r4, r5, lr}
        b 0x02287dd8

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
    cursor_state:
        .word cursor_value
    scene_state:
        .word scene_value
    cursor_value:
        .word 0xffffffff
    scene_value:
        .word 0
        """,
    )

    medal_list_helper_address = signup_helper_address + len(signup_helper)
    medal_list_helper = assemble(
        medal_list_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, r7, r8, lr}
        mov r4, r0
        ldr r0, action_mask
        ldr r1, [r0]
        orr r1, r1, #0x6000
        str r1, [r0]

        ldr r0, [r4, #0xbdc]
        cmp r0, #0
        beq input_done
        ldr r6, [r4, #0xbb4]
        cmp r6, #0
        beq input_done
        ldr r7, [r6]
        cmp r7, #0
        beq input_done

        ldr r5, [r4, #0xd2c]
        cmp r5, #0
        bge have_cursor
        mov r5, #0
        mov r8, r7
        b find_available

    have_cursor:
        ldr r0, key_state
        ldrh r1, [r0, #2]
        and r2, r1, #3
        cmp r2, #3
        beq input_done
        tst r1, #2
        bne activate_back
        tst r1, #1
        bne activate_current
        ands r2, r1, #0xc0
        beq input_done

        mov r2, #1
        tst r1, #0x40
        mvnne r2, #0
        add r5, r5, r2
        cmp r5, r7
        bge input_done
        cmp r5, #0
        blt input_done
        mov r8, r7

    find_available:
        ldr r0, [r6, #4]
        mov r1, #0x18
        mla r0, r5, r1, r0
        ldr r0, [r0, #0x10]
        cmp r0, #0
        bne set_cursor
        ldr r0, key_state
        ldrh r0, [r0, #2]
        mov r2, #1
        tst r0, #0x40
        mvnne r2, #0
        add r5, r5, r2
        cmp r5, r7
        bge input_done
        cmp r5, #0
        blt input_done
        subs r8, r8, #1
        bne find_available
        b input_done

    set_cursor:
        mov r0, r4
        mov r1, r5
        mov r2, #0
        bl 0x02289208
        ldr r0, key_state
        ldrh r0, [r0, #2]
        ands r0, r0, #0xf0
        beq input_done
        mov r0, #0
        mov r1, #0x35
        bl 0x0200c320
        b input_done

    activate_back:
        ldr r1, [r4, #0xcb0]
        b activate_event

    activate_current:
        cmp r5, #0
        blt locked
        ldr r1, [r4, #0xcac]

    activate_event:
        cmp r1, #0
        beq locked
        mov r0, r4
        bl 0x02288c04
        b input_done

    locked:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320

    input_done:
        pop {r0, r1, r2, r3, r4, r5, r6, r7, r8, lr}
        push {r4, lr}
        b 0x022887f4

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
        """,
    )

    music_list_helper_address = medal_list_helper_address + len(medal_list_helper)
    music_list_helper = assemble(
        music_list_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, r7, r8, lr}
        mov r4, r0
        ldr r0, [r4, #4]
        cmp r0, #1
        beq mode_ready
        cmp r0, #0
        bne input_done

    mode_ready:
        ldr r0, [r4, #4]
        cmp r0, #0
        beq reading_ready

        ldr r0, action_mask
        ldr r1, [r0]
        orr r1, r1, #0x6000
        str r1, [r0]

    reading_ready:
        ldr r7, [r4, #0xbb4]
        cmp r7, #0
        beq input_done
        add r8, r7, #3
        ldr r0, [r4, #4]
        cmp r0, #0
        addeq r8, r7, #1
        ldr r6, cursor_state
        ldr r0, scene_state
        ldr r1, [r0]
        cmp r1, r4
        beq scene_ready
        str r4, [r0]
        ldr r5, [r4, #0xd50]
        cmp r5, #0
        movlt r5, #0
        cmp r5, r7
        movge r5, #0
        str r5, [r6]

    scene_ready:
        ldr r5, [r6]
        cmp r5, r8
        movge r5, #0
        ldr r0, key_state
        ldrh r1, [r0, #2]
        cmp r1, #0
        bne have_input
        cmp r5, r7
        bge input_done
        ldr r0, [r4, #4]
        cmp r0, #0
        beq input_done
        ldr r0, [r4, #0xd50]
        cmp r0, #0
        blt input_done
        cmp r0, r7
        strlt r0, [r6]
        b input_done

    have_input:
        and r0, r1, #3
        cmp r0, #3
        beq input_done
        tst r1, #2
        bne activate_back
        tst r1, #1
        bne activate_current
        ands r0, r1, #0xc0
        beq input_done

        mov r2, #1
        tst r1, #0x40
        mvnne r2, #0
        mov r3, r8

    find_next:
        add r5, r5, r2
        cmp r5, r8
        bge input_done
        cmp r5, #0
        blt input_done
        cmp r5, r7
        bge set_cursor
        ldr r0, [r4, #0xbbc]
        cmp r0, #0
        beq set_cursor
        mov r1, r0
        mov r0, r5
        push {r2, r3}
        blx r1
        pop {r2, r3}
        cmp r0, #0
        bne set_cursor
        subs r3, r3, #1
        bne find_next
        b input_done

    set_cursor:
        str r5, [r6]
        cmp r5, r7
        bge hover_special
        ldr r0, [r4, #4]
        cmp r0, #0
        beq scroll_reading
        mov r0, r4
        mov r1, r5
        mov r2, #1
        bl 0x02288ddc
        b cursor_sound

    scroll_reading:
        ldr r2, [r4, #0xbc0]
        mov r3, r2
        cmp r5, r2
        movlt r2, r5
        add r0, r2, #5
        cmp r5, r0
        subge r2, r5, #4
        cmp r2, r3
        beq cursor_sound
        str r2, [r4, #0xbc0]
        mov r0, r4
        add r1, r4, #0xb00
        add r1, r1, #0xb4
        mov r3, #0
        bl 0x0228937c
        mov r0, r4
        mov r1, #1
        add r2, r4, #0xb00
        add r2, r2, #0xb4
        ldr r3, [r4, #0xbc0]
        bl 0x02288cbc
        b cursor_sound

    hover_special:
        mov r0, r4
        mov r1, r5
        bl get_special
        cmp r0, #0
        beq cursor_sound
        bl 0x02285fb8

    cursor_sound:
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
        b input_done

    activate_back:
        add r5, r7, #2

    activate_current:
        cmp r5, r7
        bge activate_special
        ldr r0, [r4, #4]
        cmp r0, #0
        beq activate_reading
        mov r0, r4
        mov r1, r5
        mov r2, #1
        bl 0x02288ddc
        b input_done

    activate_reading:
        ldr r2, [r4, #0xbc0]
        sub r1, r5, r2
        add r1, r1, #2
        add r0, r4, #0xd00
        add r0, r0, #0xc
        ldr r5, [r0, r1, lsl #2]
        b activate_reading_object

    activate_reading_back:
        ldr r5, [r4, #0xd08]

    activate_reading_object:
        mov r0, r5
        bl 0x02285ebc
        mov r0, r5
        bl 0x02285f24
        b input_done

    activate_special:
        ldr r0, [r4, #4]
        cmp r0, #0
        beq activate_reading_back
        mov r0, r4
        mov r1, r5
        bl get_special
        cmp r0, #0
        beq locked
        mov r1, r0
        add r0, r7, #2
        cmp r5, r0
        mov r0, r4
        bleq 0x02288970
        blne 0x0228876c
        b input_done

    locked:
        mov r0, #0
        mov r1, #0x36
        bl 0x0200c320
        b input_done

    get_special:
        ldr r2, [r0, #4]
        cmp r2, #0
        ldreq r0, [r0, #0xd08]
        bxeq lr
        cmp r1, r7
        ldreq r0, [r0, #0xd30]
        bxeq lr
        add r2, r7, #1
        cmp r1, r2
        ldreq r0, [r0, #0xd34]
        bxeq lr
        ldr r0, [r0, #0xd08]
        bx lr

    input_done:
        pop {r0, r1, r2, r3, r4, r5, r6, r7, r8, lr}
        push {r4, lr}
        b 0x022884b4

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
    cursor_state:
        .word cursor_value
    scene_state:
        .word scene_value
    cursor_value:
        .word 0xffffffff
    scene_value:
        .word 0
        """,
    )

    # The original save-menu prototype used RTTI/string locations in overlays
    # as scratch trampolines. Keep those resources intact and handle the menu
    # from the persistent ARM9 extension instead.
    reading_detail_helper_address = music_list_helper_address + len(music_list_helper)
    reading_detail_helper = assemble(
        reading_detail_helper_address,
        '''
        push {r0, r1, r2, r3, r4, lr}
        mov r4, r0
        ldr r0, action_mask
        ldr r1, [r0]
        orr r1, r1, #0x6000
        str r1, [r0]

        ldr r0, key_state
        ldrh r1, [r0, #2]
        and r2, r1, #3
        cmp r2, #3
        beq input_done
        tst r1, #2
        bne back
        tst r1, #1
        bne next_page
        tst r1, #0x10
        bne next_page
        tst r1, #0x20
        beq input_done
        ldr r1, [r4, #0xc20]
        b activate

    next_page:
        ldr r1, [r4, #0xc24]
        b activate

    back:
        ldr r1, [r4, #0xc28]
        mov r0, r4
        bl 0x02287d64
        ldr r1, [r4, #0xc28]

    activate:
        ldr r0, [r1, #8]
        cmp r0, #0
        beq input_done
        mov r0, r4
        bl 0x02287c74

    input_done:
        pop {r0, r1, r2, r3, r4, lr}
        push {r4, lr}
        b 0x02287bac

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
        ''',
    )

    ui_sound_helper_address = reading_detail_helper_address + len(reading_detail_helper)
    ui_sound_helper = assemble(
        ui_sound_helper_address,
        '''
        push {r3, r4, r5, lr}
        mov r5, r1
        ldr r0, ui_manager
        ldr r0, [r0]
        cmp r0, #0
        beq play_without_manager
        bl 0x02028b54
        mov r4, r0
        mov r0, #0
        mov r1, r5
        bl 0x0200c320
        mov r5, r0
        mov r0, r4
        bl 0x02028b54
        mov r0, r5
        pop {r3, r4, r5, pc}

    play_without_manager:
        mov r0, #0
        mov r1, r5
        bl 0x0200c320
        pop {r3, r4, r5, pc}

    ui_manager:
        .word 0x0228764c
        ''',
    )
    save_menu_helper_address = ui_sound_helper_address + len(ui_sound_helper)
    save_menu_helper = assemble(
        save_menu_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, r7, lr}
        mov r5, r0, lsr #20
        cmp r5, #0x22
        bne done
        mov r4, r0

        ldr r5, action_mask
        ldr r6, [r5]
        orr r6, r6, #0x6000
        str r6, [r5]

        ldr r0, [r4, #0xbb4]
        cmp r0, #0
        ldreq r6, [r5]
        biceq r6, r6, #0x10000
        biceq r6, r6, #0x20000
        streq r6, [r5]
        ldr r5, last_state
        ldr r2, [r5]
        cmp r0, r2
        beq state_ready
        str r0, [r5]
        cmp r0, #3
        moveq r2, #0
        streq r2, [r4, #0xc84]
        cmp r0, #5
        moveq r2, #1
        streq r2, [r4, #0xc84]

    state_ready:
        ldr r5, key_state
        ldrh r1, [r5, #2]
        cmp r0, #6
        bne check_key_change
        tst r1, #1
        beq check_key_change
        ldr r2, [r4, #0xc84]
        cmp r2, #0
        bne check_key_change
        ldr r5, action_mask
        ldr r2, [r5]
        orr r2, r2, #0x10000
        str r2, [r5]

    check_key_change:
        ldr r6, last_key
        ldrh r7, [r6]
        cmp r1, r7
        beq done
        strh r1, [r6]
        cmp r1, #0
        beq done
        and r3, r1, #3
        cmp r3, #3
        beq done

        cmp r0, #0
        beq slots
        cmp r0, #3
        beq occupied_options
        cmp r0, #4
        beq game_grid
        cmp r0, #5
        beq erase_confirmation
        cmp r0, #6
        beq confirmation
        b done

    slots:
        tst r1, #1
        bne slot_activate
        ands r2, r1, #0xc0
        beq done
        ldr r2, [r4, #0xc60]
        tst r1, #0x40
        addeq r2, r2, #1
        subne r2, r2, #1
        cmp r2, #0
        blt done
        cmp r2, #3
        bge done
        str r2, [r4, #0xc60]
        b cursor_sound

    slot_activate:
        ldr r2, [r4, #0xc60]
        add r1, r4, r2, lsl #2
        ldr r1, [r1, #0xbf4]
        b click_item

    occupied_options:
        tst r1, #2
        bne options_back
        tst r1, #1
        bne options_activate
        ands r3, r1, #0xf0
        beq done
        ldr r2, [r4, #0xc84]
        mov r3, r2
        tst r1, #0x10
        bne options_right
        tst r1, #0x20
        bne options_left
        tst r1, #0x40
        bne options_up
        tst r1, #0x80
        beq done
        cmp r2, #0
        moveq r3, #1
        cmp r2, #2
        moveq r3, #3
        b options_move

    options_right:
        cmp r2, #0
        moveq r3, #2
        cmp r2, #1
        moveq r3, #2
        b options_move

    options_left:
        cmp r2, #2
        moveq r3, #1
        b options_move

    options_up:
        cmp r2, #1
        moveq r3, #0
        cmp r2, #2
        moveq r3, #0
        cmp r2, #3
        moveq r3, #2

    options_move:
        cmp r2, r3
        beq done
        str r3, [r4, #0xc84]
        b cursor_sound

    options_back:
        ldr r1, [r4, #0xc0c]
        b click_item

    options_activate:
        ldr r2, [r4, #0xc84]
        add r1, r4, r2, lsl #2
        ldr r1, [r1, #0xc00]
        b click_item

    game_grid:
        tst r1, #2
        bne grid_back
        tst r1, #1
        bne grid_activate
        ands r2, r1, #0xf0
        beq done
        ldr r2, [r4, #0xc84]
        tst r1, #0x40
        bne grid_up
        tst r1, #0x80
        bne grid_down
        mov r3, r2
    grid_column:
        cmp r3, #3
        subge r3, r3, #3
        bge grid_column
        tst r1, #0x20
        bne grid_left
        cmp r3, #2
        beq done
        add r2, r2, #1
        b grid_move

    grid_left:
        cmp r3, #0
        beq done
        sub r2, r2, #1
        b grid_move

    grid_up:
        cmp r2, #3
        blt done
        sub r2, r2, #3
        b grid_move

    grid_down:
        cmp r2, #12
        bge done
        add r2, r2, #3

    grid_move:
        str r2, [r4, #0xc84]
        b cursor_sound

    grid_back:
        ldr r1, [r4, #0xc10]
        b click_item

    grid_activate:
        ldr r2, [r4, #0xc84]
        add r1, r4, r2, lsl #2
        ldr r1, [r1, #0xc24]
        cmp r1, #0
        beq locked_sound
        b click_item

    erase_confirmation:
        tst r1, #2
        bne erase_no
        tst r1, #1
        bne erase_activate
        ands r3, r1, #0x30
        beq done
        tst r1, #0x20
        movne r2, #0
        moveq r2, #1
        ldr r3, [r4, #0xc84]
        cmp r2, r3
        beq done
        str r2, [r4, #0xc84]
        b cursor_sound

    erase_activate:
        ldr r2, [r4, #0xc84]
        add r1, r4, r2, lsl #2
        ldr r1, [r1, #0xc14]
        b click_item

    erase_no:
        ldr r1, [r4, #0xc18]
        b click_item

    confirmation:
        tst r1, #0x30
        beq confirmation_activate
        tst r1, #0x20
        movne r2, #0
        moveq r2, #1
        ldr r3, [r4, #0xc84]
        cmp r2, r3
        beq done
        str r2, [r4, #0xc84]
        b cursor_sound

    confirmation_activate:
        tst r1, #2
        bne confirmation_no
        tst r1, #1
        beq done
        ldr r2, [r4, #0xc84]
        cmp r2, #0
        ldreq r1, [r4, #0xc1c]
        ldrne r1, [r4, #0xc20]
        b click_item

    confirmation_no:
        ldr r1, [r4, #0xc20]
        b click_item

    click_item:
        ldr r0, [r4, #0xbb4]
        cmp r0, #4
        bne click_dispatch
        ldr r5, focus_cache
        ldr r6, [r5]
        ldr r3, [r1, #0x70]
        cmp r6, r3
        bne click_dispatch
        ldr r2, [r5, #4]
        ldr r0, [r3, #0x48]
        add r7, r2, #8
        cmp r0, r7
        streq r2, [r3, #0x48]
        mov r0, #0
        str r0, [r5]

    click_dispatch:
        push {r1, lr}
        mov r0, r4
        bl 0x02288764
        pop {r1, lr}
        mov r0, r4
        bl 0x022888f0
        ldr r2, key_state
        ldrh r2, [r2, #2]
        tst r2, #2
        movne r1, #0x23
        moveq r1, #0x24
        mov r0, #0
        bl MENU_SOUND
        b done

    cursor_sound:
        mov r0, #0
        mov r1, #0x29
        bl MENU_SOUND
        b done

    locked_sound:
        mov r0, #0
        mov r1, #0x36
        bl MENU_SOUND

    done:
        bl update_focus
        pop {r0, r1, r2, r3, r4, r5, r6, r7, lr}
        mov r4, r0
        bx lr

    update_focus:
        push {lr}
        ldr r1, [r4, #0xbb4]
        mov r7, #0
        cmp r1, #0
        beq focus_slots
        cmp r1, #3
        beq focus_options
        cmp r1, #4
        beq focus_grid
        cmp r1, #5
        beq focus_erase
        cmp r1, #6
        beq focus_confirmation
        b focus_previous

    focus_confirmation:
        ldr r2, [r4, #0xc84]
        cmp r2, #1
        bhi focus_previous
        add r2, r4, r2, lsl #2
        ldr r2, [r2, #0xc1c]
        b focus_object

    focus_erase:
        ldr r2, [r4, #0xc84]
        cmp r2, #1
        bhi focus_previous
        add r2, r4, r2, lsl #2
        ldr r2, [r2, #0xc14]
        b focus_object

    focus_options:
        ldr r2, [r4, #0xc84]
        cmp r2, #3
        bhi focus_previous
        add r2, r4, r2, lsl #2
        ldr r2, [r2, #0xc00]
        b focus_object

    focus_slots:
        ldr r2, [r4, #0xc60]
        cmp r2, #2
        bhi focus_previous
        add r2, r4, r2, lsl #2
        ldr r2, [r2, #0xbf4]
        b focus_object

    focus_grid:
        ldr r2, [r4, #0xc84]
        cmp r2, #14
        bhi focus_previous
        add r2, r4, r2, lsl #2
        ldr r2, [r2, #0xc24]
        b focus_object

    focus_object:
        mov r3, r2, lsr #20
        cmp r3, #0x20
        blo focus_previous
        cmp r3, #0x23
        bhi focus_previous
        ldr r7, [r2, #0x70]
        mov r3, r7, lsr #20
        cmp r3, #0x20
        blo focus_clear_desired
        cmp r3, #0x23
        bhi focus_clear_desired
        ldr r2, physical_touch
        ldrh r2, [r2, #4]
        cmp r2, #0
        beq focus_previous

    focus_clear_desired:
        mov r7, #0

    focus_previous:
        ldr r5, focus_cache
        ldr r6, [r5]
        cmp r6, #0
        beq focus_install
        ldr r2, [r5, #8]
        cmp r2, r4
        bne focus_discard
        ldr r2, [r5, #12]
        cmp r2, r1
        bne focus_discard
        cmp r6, r7
        beq focus_done
        ldr r3, [r5, #4]
        ldr r0, [r6, #0x48]
        add r2, r3, #8
        cmp r0, r2
        streq r3, [r6, #0x48]

    focus_discard:
        mov r0, #0
        str r0, [r5]

    focus_install:
        cmp r7, #0
        beq focus_done
        ldr r3, [r7, #0x48]
        str r7, [r5]
        str r3, [r5, #4]
        str r4, [r5, #8]
        str r1, [r5, #12]
        add r3, r3, #8
        str r3, [r7, #0x48]

    focus_done:
        pop {pc}

    action_mask:
        .word 0x0203812c
    key_state:
        .word 0x02053610
    physical_touch:
        .word 0x0205358c
    focus_cache:
        .word focus_cache_value
    focus_cache_value:
        .word 0
        .word 0
        .word 0
        .word 0
    last_key:
        .word last_key_value
    last_key_value:
        .hword 0
        .hword 0
    last_state:
        .word last_state_value
    last_state_value:
        .word -1
        """.replace('MENU_SOUND', f'0x{ui_sound_helper_address:08x}'),
    )

    pause_capture_address = save_menu_helper_address + len(save_menu_helper)
    pause_capture = assemble(
        pause_capture_address,
        """
        mov r5, r0
        push {r1, r2}
        ldr r1, pause_pointer
        str r0, [r1]
        mov r2, #0
        str r2, [r1, #4]
        str r2, [r1, #8]
        str r2, [r1, #12]
        pop {r1, r2}
        bx lr

    pause_pointer:
        .word 0
        """,
    )

    pause_helper_address = pause_capture_address + len(pause_capture)
    # The native pause banner hides on Continue; the button widget flags do not.
    pause_helper = assemble(
        pause_helper_address,
        """
        push {r0, r1, r2, r3, r4, r5, r6, r7, lr}
        ldr r7, pause_state_pointer
        ldr r4, button_vtable
        ldr r6, pause_banner_widget
        ldr r2, [r6]
        cmp r2, r4
        bne no_pause
        ldr r2, [r6, #0x54]
        tst r2, #2
        beq no_pause
        ldr r6, continue_widget
        ldr r2, [r6]
        cmp r2, r4
        bne no_pause
        ldr r2, [r6, #0x54]
        tst r2, #0x8000
        beq no_pause
        ldr r6, quit_widget
        ldr r2, [r6]
        cmp r2, r4
        bne no_pause
        ldr r2, [r6, #0x54]
        tst r2, #0x8000
        beq no_pause

        ldr r5, action_mask
        ldr r6, [r5]
        orr r6, r6, #0x2000
        str r6, [r5]

        bl update_focus
        ldr r0, [sp]

        ldr r5, key_state
        ldrh r6, [r5]
        tst r6, #4
        moveq r6, #0
        strheq r6, [r7, #6]
        ldrh r1, [r5, #2]
        ldrh r6, [r7, #4]
        cmp r1, r6
        beq finish
        strh r1, [r7, #4]
        cmp r1, #0
        beq finish
        and r2, r1, #3
        cmp r2, #3
        beq finish

        ands r2, r1, #0x30
        beq check_buttons
        ldr r2, [r7, #8]
        tst r1, #0x20
        moveq r3, #1
        movne r3, #0
        cmp r2, r3
        beq finish
        mov r2, r3
        str r2, [r7, #8]
        mov r0, #0
        mov r1, #0x29
        bl 0x0200c320
        b finish

    check_buttons:
        tst r1, #2
        bne continue_game
        tst r1, #1
        beq finish
        ldr r2, [r7, #8]
        cmp r2, #0
        ldreq r1, continue_position
        ldrne r1, quit_position
        b activate

    continue_game:
        ldr r1, continue_position

    activate:
        mov r2, #1
        str r2, [r0, #0x18]
        str r2, [r0, #0x30]
        str r1, [r0, #0x2c]
        b finish_direct

    finish_direct:
        pop {r0, r1, r2, r3, r4, r5, r6, r7, lr}
        bx lr

    no_pause:
        mov r6, #0
        str r6, [r7, #4]
        str r6, [r7, #8]
        str r6, [r7, #12]
        ldr r5, action_mask
        ldr r6, [r5]
        tst r6, #0x4000
        bne finish
        bic r6, r6, #0x2000
        str r6, [r5]

    finish:
        pop {r0, r1, r2, r3, r4, r5, r6, r7, lr}
        ldr r12, action_mask
        ldr r12, [r12]
        b 0x02038154

    update_focus:
        push {lr}
        mov r6, #0
        ldr r5, key_state
        ldrh r5, [r5, #2]
        tst r5, #3
        bne remove_focus
        ldr r5, physical_touch
        ldrh r5, [r5]
        cmp r5, #0
        bne remove_focus

        ldr r6, [r7, #8]
        cmp r6, #0
        ldreq r6, continue_widget
        ldrne r6, quit_widget
        cmp r6, #0
        beq remove_focus
        ldr r5, [r6]
        ldr r2, button_vtable
        cmp r5, r2
        movne r6, #0
        cmp r6, #0
        beq remove_focus
        ldr r5, [r7, #12]
        cmp r5, r6
        beq focus_done

    remove_focus:
        ldr r5, [r7, #12]
        cmp r5, #0
        beq install_focus
        ldr r1, [r7, #16]
        ldr r2, [r5, #0x68]
        add r3, r1, #8
        cmp r2, r3
        streq r1, [r5, #0x68]
        ldr r1, [r7, #20]
        ldr r2, [r5, #0x6c]
        add r3, r1, #8
        cmp r2, r3
        streq r1, [r5, #0x6c]
        ldr r1, [r7, #24]
        ldr r2, [r5, #0x98]
        add r3, r1, #8
        cmp r2, r3
        streq r1, [r5, #0x98]
        mov r1, #0
        str r1, [r7, #12]

    install_focus:
        cmp r6, #0
        beq focus_done
        ldr r1, [r6, #0x54]
        tst r1, #0x40
        bne focus_done
        ldr r1, [r6, #0x68]
        str r1, [r7, #16]
        add r1, r1, #8
        str r1, [r6, #0x68]
        ldr r1, [r6, #0x6c]
        str r1, [r7, #20]
        add r1, r1, #8
        str r1, [r6, #0x6c]
        ldr r1, [r6, #0x98]
        str r1, [r7, #24]
        add r1, r1, #8
        str r1, [r6, #0x98]
        str r6, [r7, #12]

    focus_done:
        pop {pc}

    action_mask:
        .word 0x0203812c
    key_state:
        .word 0x02053610
    physical_touch:
        .word 0x0205358c
    pause_state_pointer:
        .word pause_state
    pause_banner_widget:
        .word 0x02264b54
    continue_widget:
        .word 0x0226498c
    quit_widget:
        .word 0x02264a70
    button_vtable:
        .word 0x0203db34
    continue_position:
        .word 0x00200078
    quit_position:
        .word 0x00800078
    pause_state:
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        """,
    )

    pause_state_address = pause_helper_address + len(pause_helper) - 28
    pause_capture = assemble(
        pause_capture_address,
        f"""
        mov r5, r0
        push {{r1, r2}}
        ldr r1, pause_pointer
        str r0, [r1]
        mov r2, #0
        str r2, [r1, #4]
        str r2, [r1, #8]
        str r2, [r1, #12]
        pop {{r1, r2}}
        bx lr

    pause_pointer:
        .word 0x{pause_state_address:08x}
        """,
    )

    pause_select_address = pause_helper_address + len(pause_helper)
    pause_select = assemble(
        pause_select_address,
        f"""
        push {{r0, r1, r2, r3, r4, lr}}
        mov r4, r0
        ldr r3, pause_state_pointer
        ldr r3, [r3]
        cmp r3, #0
        ldreq r3, fallback_pause
        ldr r1, [r3]
        ldr r2, pause_vtable
        cmp r1, r2
        bne generic_select
        ldr r1, [r3, #0x38]
        cmp r1, #0
        beq generic_select
        ldr r1, [r3, #0x48]
        ldr r1, [r1, #4]
        tst r1, #2
        beq generic_select
        ldr r1, [r3, #0x24]
        ldr r1, [r1, #0xbd0]
        cmp r1, #0
        beq generic_select
        ldr r2, pause_state_pointer
        ldrh r1, [r2, #6]
        cmp r1, #0
        bne select_done
        mov r1, #1
        strh r1, [r2, #6]
        ldr r0, [r3, #0x24]
        mov r1, #1
        bl 0x0228301c
        ldr r2, continue_position
        mov r1, #1
        str r1, [r4, #0x18]
        str r1, [r4, #0x30]
        str r2, [r4, #0x2c]

    select_done:
        pop {{r0, r1, r2, r3, r4, lr}}
        bx lr

    generic_select:
        ldr r2, action_mask
        ldr r2, [r2]
        tst r2, #0x2000
        bne select_done
        ldr r2, coordinates
        mov r1, #1
        str r1, [r4, #0x18]
        str r1, [r4, #0x30]
        str r2, [r4, #0x2c]
        pop {{r0, r1, r2, r3, r4, lr}}
        bx lr

    pause_state_pointer:
        .word 0x{pause_state_address:08x}
    fallback_pause:
        .word 0x022abbd0
    pause_vtable:
        .word 0x022889b4
    action_mask:
        .word 0x0203812c
    coordinates:
        .word 0x002200f1
    continue_position:
        .word 0x00200078
        """,
    )

    button_touch_helpers_address = pause_select_address + len(pause_select)
    held_button_touch_address = button_touch_helpers_address + 4
    release_button_touch_address = button_touch_helpers_address + 8
    button_touch_event_address = button_touch_helpers_address + 12
    button_touch_helpers = assemble(
        button_touch_helpers_address,
        """
    new_button_touch_dispatch:
        b new_button_touch
    held_button_touch_dispatch:
        b held_button_touch
    release_button_touch_dispatch:
        b release_button_touch
    button_touch_event_dispatch:
        b button_touch_event

    new_button_touch:
        ldrh r1, [r3, #2]
        mov r2, #0x80
        adr r12, flick_phase
        mov r1, #0
        strh r1, [r12]
        ldrh r1, [r3, #2]
        tst r1, #0xc00
        movne r1, #2
        moveq r1, #1
        strh r1, [r12, #2]
        strh r2, [r12, #4]
        mov r1, #0
        strh r1, [r12, #6]
        mov r1, #0x60
        strh r1, [r12, #8]
        mov r1, #1
        strh r1, [r0, #0x30]
        b 0x020381d8

    held_button_touch:
        tst r1, #3
        bne 0x020381d8
        adr r12, flick_phase
        ldrh r2, [r12]
        cmp r2, #8
        movhi r2, #8
        adr r1, flick_positions
        ldrb r1, [r1, r2]
        add r2, r2, #1
        cmp r2, #8
        movhi r2, #8
        strh r2, [r12]
        strh r1, [r12, #4]
        mov r2, r1
        b 0x020381d8

    release_button_touch:
        adr r12, flick_phase
        ldrh r1, [r12, #2]
        cmp r1, #0
        beq original_touch
        mov r1, #0
        str r1, [r0, #0x18]
        strh r1, [r0, #0x30]
        ldrh r2, [r12, #4]
        strh r2, [r0, #0x2c]
        ldrh r2, [r12, #8]
        strh r2, [r0, #0x2e]
        b 0x02005ebc

    original_touch:
        mov r1, #0
        b 0x02005ea4

    button_touch_event:
        ldr r1, guard_state
        ldr r1, [r1]
        cmp r1, #0
        bne event_done

        ldr r3, key_state
        ldrh r2, [r3]
        ldr r1, menu_mask
        ldr r1, [r1]
        tst r1, #0x2000
        bne button_actions
        tst r1, #0x10000
        beq original_touchless_event

    button_actions:
        tst r2, #4
        bne event_done
        adr r12, flick_phase
        ldrh r1, [r12, #2]
        cmp r1, #2
        beq event_flick
        cmp r1, #3
        beq event_flick_wait
        ldr r1, action_mask
        ands r1, r2, r1
        beq event_release
        tst r1, #3
        bne event_tap_hold

    event_flick:
        ldrh r2, [r12, #6]
        cmp r2, #0x10
        bhs emit_flick_release
        adr r1, event_positions
        ldrb r3, [r1, r2]
        add r2, r2, #1
        strh r2, [r12, #6]
        strh r3, [r12, #4]
        mov r2, #0x61
        strh r2, [r12, #8]
        b emit_touch_event

    emit_flick_release:
        mov r1, #3
        strh r1, [r12, #2]
        mov r1, #0
        strh r1, [sp, #4]
        ldrh r1, [r12, #4]
        strh r1, [sp]
        ldrh r1, [r12, #8]
        strh r1, [sp, #2]
        mov r0, #0
        b 0x02006418

    event_flick_wait:
        tst r2, #0xc00
        bne emit_flick_release
        mov r1, #0
        strh r1, [r12, #2]
        b original_event

    event_tap_hold:
        mov r3, #0x80
        mov r2, #0x60

    emit_touch_event:
        mov r1, #1
        strh r1, [sp, #4]
        strh r3, [sp]
        strh r2, [sp, #2]
        ldrh r0, [sp, #4]
        b 0x02006418

    event_release:
        adr r12, flick_phase
        ldrh r1, [r12, #2]
        cmp r1, #0
        beq original_event
        mov r1, #0
        strh r1, [r12, #2]
        strh r1, [sp, #4]
        ldrh r1, [r12, #4]
        strh r1, [sp]
        ldrh r1, [r12, #8]
        strh r1, [sp, #2]
        ldrh r0, [sp, #4]
        b 0x02006418

    original_event:
        ldr r0, touch_state
        ldrh r3, [r0]
        cmp r3, #0
        moveq r3, #0x80
        ldr r1, action_mask
        ands r1, r2, r1
        mov r1, #1
        strhne r1, [sp, #4]
        strhne r3, [sp]
        ldrh r3, [r0, #2]
        strhne r3, [sp, #2]

    event_done:
        ldrh r0, [sp, #4]
        b 0x02006418

    original_touchless_event:
        tst r2, #4
        bne 0x02053154
        ldr r1, guard_state
        b 0x020380c4

    flick_phase:
        .hword 0
        .hword 0
        .hword 0x80
        .hword 0
        .hword 0x60
        .hword 0
    flick_positions:
        .byte 129, 129, 134, 144, 159, 179, 194, 204, 209
        .align 4
    event_positions:
        .byte 129, 129, 129, 129, 129, 129, 129, 129, 129
        .byte 134, 144, 159, 179, 194, 204, 209
        .align 4
    guard_state:
        .word 0x0226403c
    key_state:
        .word 0x02053610
    touch_state:
        .word 0x0205358c
    menu_mask:
        .word 0x0203812c
    action_mask:
        .word 0x00000c03
        """,
    )

    # Keep the native instruction sequence, relocating its PC-relative literals.
    # Its former address holds the menu, lock and Select handlers.
    native_touch_state_address = button_touch_helpers_address + len(button_touch_helpers)
    native_touch_state = assemble(
        native_touch_state_address,
        """
        mov r1, #0
        ldr r3, guard_state
        ldr r3, [r3]
        cmp r3, #0
        mov r2, #0x80
        bne 0x02005ea4
        ldr r3, key_state
        ldrh r4, [r3, #2]
        ldr r12, action_mask
        ands r4, r4, r12
        bne set_touch
        ldrh r3, [r3]
        ands r4, r3, #0x1700
        movne r2, #0xc0
        bne set_touch
        ldr r4, action_mask
        ands r4, r3, r4
        beq 0x02005ea4
        ldrh r2, [r0, #0x2c]
        cmp r2, #0xc0
        moveq r2, #0x40

    set_touch:
        mov r1, #1
        str r1, [r0, #0x18]
        strh r2, [r0, #0x2c]
        mov r2, #0x60
        strh r2, [r0, #0x2e]
        b 0x02005ebc

    guard_state:
        .word 0x0226403c
    key_state:
        .word 0x02053610
    action_mask:
        .word 0x000008e3
        """,
    )
    state_mode_router_address = native_touch_state_address + len(native_touch_state)
    state_mode_router = assemble(
        state_mode_router_address,
        f"""
        ldrh r1, [r3, #2]
        tst r12, #0x2000
        bne 0x02038170
        tst r12, #0x10000
        bne 0x02038170
        b 0x{native_touch_state_address:08x}
        """,
    )
    pad_code_router_address = state_mode_router_address + len(state_mode_router)
    pad_code_router = assemble(
        pad_code_router_address,
        """
        ldr r2, action_mask
        ldr r2, [r2]
        tst r2, #0x2000
        bne menu_pad
        tst r2, #0x10000
        bne menu_pad
        b 0x02003508

    menu_pad:
        mov r0, #0
        bx lr

    action_mask:
        .word 0x0203812c
        """,
    )
    menu_guard_address = pad_code_router_address + len(pad_code_router)
    menu_guard = assemble(
        menu_guard_address,
        """
        push {r1}
        ldr r1, action_mask
        ldr r1, [r1]
        tst r1, #0x2000
        tsteq r1, #0x10000
        movne r1, #0x20
        moveq r1, #0x22
        ands r0, r0, r1
        pop {r1}
        b 0x02038084

    action_mask:
        .word 0x0203812c
        """,
    )
    menu_pad_mask_address = menu_guard_address + len(menu_guard)
    menu_pad_mask = assemble(
        menu_pad_mask_address,
        """
        ldr r1, action_mask
        ldr r1, [r1]
        tst r1, #0x2000
        tsteq r1, #0x10000
        ldrne r1, menu_mask
        ldreq r1, native_mask
        b 0x02038090

    action_mask:
        .word 0x0203812c
    menu_mask:
        .word 0x000000c0
    native_mask:
        .word 0x000008c1
        """,
    )
    result_menu_address = menu_pad_mask_address + len(menu_pad_mask)
    result_menu = assemble(
        result_menu_address,
        """
        push {r3, r12}
        ldr r3, action_mask
        ldr r12, [r3]
        orr r12, r12, #0x10000
        str r12, [r3]
        pop {r3, r12}
        push {r3, r4, r5, lr}
        b 0x02287664

    action_mask:
        .word 0x0203812c
        """,
    )
    # Keep the title chord out of both touch paths until Save Select starts:
    # the heartbeat and virtual-touch dispatcher can each clear bit 0x2000.
    title_chord_sound_address = result_menu_address + len(result_menu)
    title_chord_sound = assemble(
        title_chord_sound_address,
        """
        ldr r2, title_pointer
        ldr r2, [r2]
        ldr r3, [r2, #0xbb4]
        cmp r3, #1
        bne 0x02053208
        ldr r3, [r2, #0xc3c]
        cmp r3, #0
        bne 0x02053208
        str r3, [r0]
        mov r3, #1
        str r3, [r2, #0xc3c]
        push {r0, r1, r2, r3, r12, lr}
        ldr r2, action_mask
        ldr r3, [r2]
        orr r3, r3, #0x6000
        orr r3, r3, #0x20000
        str r3, [r2]
        mov r0, #0
        mov r1, #0x3b
        bl 0x0200c320
        pop {r0, r1, r2, r3, r12, lr}
        b 0x02005ec8

    title_pointer:
        .word 0x0205320c
    action_mask:
        .word 0x0203812c
        """,
    )
    title_heartbeat_address = title_chord_sound_address + len(title_chord_sound)
    title_heartbeat = assemble(
        title_heartbeat_address,
        """
        ldr r1, action_mask
        ldr r2, [r1]
        tst r2, #0x20000
        bne 0x0205313c
        tst r2, #0x4000
        bicne r2, r2, #0x4000
        biceq r2, r2, #0x2000
        b 0x0205313c

    action_mask:
        .word 0x0203812c
        """,
    )

    lock_pitch_address = title_heartbeat_address + len(title_heartbeat)
    lock_pitch_helper = assemble(
        lock_pitch_address,
        f'''
        push {{r4, lr}}
        mov r4, r12
        bl 0x{ui_sound_helper_address:08x}
        tst r4, #0x8000
        movne r1, #0x40
        blne 0x0200c4d0
        pop {{r4, pc}}
        ''',
    )

    # Reuse the original game-touch cursor cue for either D-pad direction.
    # Only the navigation flag permits remapping; physical touch and gameplay
    # retain their own sound calls and the caller's stack pitch argument.
    game_cursor_audio_address = lock_pitch_address + len(lock_pitch_helper)
    game_cursor_audio = assemble(
        game_cursor_audio_address,
        '''
        push {r3, lr}
        cmp r2, #0x3e
        beq check_navigation
        cmp r2, #0x55
        bne play_native

    check_navigation:
        ldr r3, cursor_sound_flag
        ldr r3, [r3]
        cmp r3, #1
        bne play_native
        ldr r3, cursor_index
        ldr r3, [r3]
        mov r2, #0x35
        cmp r3, #0x19
        blt play_native
        cmp r3, #0x1d
        movlt r2, #0x29

    play_native:
        pop {r3, lr}
        b 0x02014520

    cursor_sound_flag:
        .word 0x0228f218
    cursor_index:
        .word 0x0228f20c
        ''',
    )
    text_advance_address = game_cursor_audio_address + len(game_cursor_audio)
    text_advance = assemble(
        text_advance_address,
        '''
        push {r1}
        ldr r0, [r5, #0x954]
        ldr r1, action_mask
        ldr r1, [r1]
        tst r1, #0x8000
        movne r0, #0
        cmp r0, #0
        bne text_done
        ldr r1, key_state
        ldrh r1, [r1, #2]
        and r1, r1, #3
        cmp r1, #1
        moveq r0, #1

    text_done:
        pop {r1}
        bx lr

    action_mask:
        .word 0x0203812c
    key_state:
        .word 0x02053610
        ''',
    )
    cursor_sound_flag_address = text_advance_address + len(text_advance)
    if game_cursor_audio.count(cursor_flag_placeholder) != 1:
        raise ValueError('Expected one Game Select audio flag pointer')
    game_cursor_audio = game_cursor_audio.replace(
        cursor_flag_placeholder, cursor_sound_flag_address.to_bytes(4, 'little')
    )

    menu_audio_routines = (
        (medal_helper_address, medal_helper),
        (battle_helper_address, battle_helper),
        (signup_helper_address, signup_helper),
        (medal_list_helper_address, medal_list_helper),
        (music_list_helper_address, music_list_helper),
        (reading_detail_helper_address, reading_detail_helper),
        (pause_helper_address, pause_helper),
        (result_menu_address, result_menu),
        (title_chord_sound_address, title_chord_sound),
    )
    (
        medal_helper,
        battle_helper,
        signup_helper,
        medal_list_helper,
        music_list_helper,
        reading_detail_helper,
        pause_helper,
        result_menu,
        title_chord_sound,
    ) = (
        route_ui_sound_calls(address, code, ui_sound_helper_address)
        for address, code in menu_audio_routines
    )

    extension = (
        shared_state
        + touch_event_dispatch
        + medal_helper
        + battle_helper
        + signup_helper
        + medal_list_helper
        + music_list_helper
        + reading_detail_helper
        + ui_sound_helper
        + save_menu_helper
        + pause_capture
        + pause_helper
        + pause_select
        + button_touch_helpers
        + native_touch_state
        + state_mode_router
        + pad_code_router
        + menu_guard
        + menu_pad_mask
        + result_menu
        + title_chord_sound
        + title_heartbeat
        + lock_pitch_helper
        + game_cursor_audio
        + text_advance
        + bytes(4)
    )
    expected_address = install_arm9_extension(rom, extension)
    if expected_address != extension_address:
        raise ValueError(
            f"Unexpected ARM9 menu extension address: 0x{expected_address:08x}"
        )
    write_arm9(
        rom, 0x020531E4,
        assemble(0x020531E4, f"b 0x{title_chord_sound_address:08x}"),
    )
    write_arm9(
        rom, 0x02053184,
        assemble(0x02053184, f"b 0x{title_heartbeat_address:08x}"),
    )
    write_arm9(
        rom, 0x02038280,
        assemble(0x02038280, f'bl 0x{lock_pitch_address:08x}'),
    )
    write_overlay(
        rom, 0, 0x02281400,
        assemble(0x02281400, f'bl 0x{game_cursor_audio_address:08x}'),
    )
    # The white in-game dialog reads the physical touch-down flag, not the
    # gameplay touch event. Route a new A press through that dialog only.
    write_overlay(
        rom, 0, 0x0227F978,
        assemble(0x0227F978, f'bl 0x{text_advance_address:08x}'),
    )
    _, game_base, game_size, _, game_start, _ = overlay_info(rom, 18)
    game_helper_address = 0x0228F220
    game_helper_start = game_start + game_helper_address - game_base
    game_helper_code = bytes(rom[game_helper_start : game_start + game_size])
    if game_helper_code.count(cursor_flag_placeholder) != 1:
        raise ValueError('Expected one Game Select navigation flag pointer')
    game_helper_code = game_helper_code.replace(
        cursor_flag_placeholder, cursor_sound_flag_address.to_bytes(4, 'little')
    )
    game_helper_audio = route_ui_sound_calls(
        game_helper_address, game_helper_code, ui_sound_helper_address
    )
    if game_helper_audio == game_helper_code:
        raise ValueError('Game Select UI sound calls were not found')
    write_overlay(rom, 18, game_helper_address, game_helper_audio)
    medal_update_hook = assemble(
        0x02287A64, f"b 0x{medal_helper_address:08x}"
    )
    write_overlay(rom, 51, 0x02287A64, medal_update_hook)
    battle_update_hook = assemble(
        0x02287F58, f"b 0x{battle_helper_address:08x}"
    )
    write_overlay(rom, 47, 0x02287F58, battle_update_hook)
    signup_update_hook = assemble(
        0x02287DD4, f"b 0x{signup_helper_address:08x}"
    )
    write_overlay(rom, 57, 0x02287DD4, signup_update_hook)
    medal_list_update_hook = assemble(
        0x022887F0, f"b 0x{medal_list_helper_address:08x}"
    )
    write_overlay(rom, 50, 0x022887F0, medal_list_update_hook)
    music_list_update_hook = assemble(
        0x022884B0, f"b 0x{music_list_helper_address:08x}"
    )
    write_overlay(rom, 48, 0x022884B0, music_list_update_hook)
    reading_detail_update_hook = assemble(
        0x02287BA8, f'b 0x{reading_detail_helper_address:08x}'
    )
    write_overlay(rom, 49, 0x02287BA8, reading_detail_update_hook)
    save_menu_update_hook = assemble(
        0x02288294, f"bl 0x{save_menu_helper_address:08x}"
    )
    write_overlay(rom, 46, 0x02288294, save_menu_update_hook)
    pause_capture_hook = assemble(
        0x022876BC, f"bl 0x{pause_capture_address:08x}"
    )
    write_overlay(rom, 4, 0x022876BC, pause_capture_hook)
    pause_input_hook = assemble(
        0x02038150, f"b 0x{pause_helper_address:08x}"
    )
    write_arm9(rom, 0x02038150, pause_input_hook)
    pause_select_hook = assemble(
        0x0203814C, f'bne 0x{pause_select_address:08x}'
    )
    write_arm9(rom, 0x0203814C, pause_select_hook)
    write_arm9(rom, 0x02038288, assemble(0x02038288, 'b 0x0203816c'))
    held_button_touch_hook = assemble(
        0x020381D0, f"b 0x{held_button_touch_address:08x}"
    )
    write_arm9(rom, 0x020381D0, held_button_touch_hook)
    release_button_touch_hook = assemble(
        0x020381F0, f"b 0x{release_button_touch_address:08x}"
    )
    write_arm9(rom, 0x020381F0, release_button_touch_hook)
    new_button_touch_hook = assemble(
        0x02053148, f"b 0x{button_touch_helpers_address:08x}"
    )
    write_arm9(rom, 0x02053148, new_button_touch_hook)
    button_touch_event_hook = assemble(
        0x020380C0, f"b 0x{button_touch_event_address:08x}"
    )
    write_arm9(rom, 0x020380C4, native_event_tail)
    write_arm9(rom, 0x020380C0, button_touch_event_hook)
    write_arm9(
        rom, 0x0203816C,
        assemble(0x0203816C, f"b 0x{state_mode_router_address:08x}"),
    )
    write_arm9(
        rom, 0x0200643C,
        assemble(0x0200643C, f"bl 0x{pad_code_router_address:08x}"),
    )
    write_arm9(
        rom, 0x02038080,
        assemble(0x02038080, f"b 0x{menu_guard_address:08x}"),
    )
    write_arm9(
        rom, 0x0203808C,
        assemble(0x0203808C, f"b 0x{menu_pad_mask_address:08x}"),
    )
    write_overlay(
        rom, 20, 0x02287660,
        assemble(0x02287660, f"b 0x{result_menu_address:08x}"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the button-control patch from a legally obtained base."
    )
    parser.add_argument("--touchless", type=Path, default=TOUCHLESS_ROM)
    parser.add_argument("--clean", type=Path, default=CLEAN_ROM)
    parser.add_argument("--ppf", type=Path, default=PPF_PATCH)
    parser.add_argument("--output", type=Path, default=OUT_ROM)
    args = parser.parse_args()

    touchless_path = args.touchless.resolve()
    clean_path = args.clean.resolve()
    ppf_path = args.ppf.resolve()
    output_path = args.output.resolve()

    if touchless_path.exists():
        touchless = touchless_path.read_bytes()
        touchless_hash = sha1(touchless)
        if touchless_hash != TOUCHLESS_SHA1:
            print(f"Warning: unexpected Touchless SHA1: {touchless_hash}")
        if ppf_path.exists():
            ppf_bytes = ppf_path.read_bytes()
            ppf_changed = verify_ppf3_applied(touchless, ppf_bytes)
        else:
            ppf_changed = 0
        rom = bytearray(touchless)
        base_desc = f"existing Touchless ({touchless_hash})"
    else:
        if not clean_path.exists():
            raise SystemExit(
                "No Touchless ROM found. Provide --touchless or a clean USA ROM "
                "together with the Touchless PPF via --ppf."
            )
        if not ppf_path.exists():
            raise SystemExit(
                "A clean USA ROM requires a legally obtained Touchless PPF via --ppf."
            )
        ppf_bytes = ppf_path.read_bytes()
        clean = clean_path.read_bytes()
        clean_hash = sha1(clean)
        if clean_hash != CLEAN_SHA1:
            raise SystemExit(
                f"Unexpected clean ROM SHA1: {clean_hash}. Expected {CLEAN_SHA1}."
            )
        rom = bytearray(clean)
        ppf_changed = apply_ppf3(rom, ppf_bytes)
        base_desc = f"clean USA + Touchless PPF ({clean_hash})"

    native_event_tail = bytes(
        rom[arm9_offset(0x020380C4) : arm9_offset(0x0203812C)]
    )
    apply_button_menu_patch(rom)
    apply_game_select_patch(rom)
    apply_extra_menu_patches(rom, native_event_tail)
    apply_title_prompt_patch(rom)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(rom)
    print(f"Wrote: {output_path}")
    print(f"Base: {base_desc}")
    print(f"Verified/applied Touchless PPF bytes: {ppf_changed}")
    print(f"Output SHA1: {sha1(rom)}")


if __name__ == "__main__":
    main()
