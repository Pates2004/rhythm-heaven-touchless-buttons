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
OUT_ROM = ROOT / "Rhythm Heaven Touchless Buttons.nds"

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
    helper_address = arm9_address + arm9_size
    helper_offset = arm9_offset + arm9_size

    table_offset = int.from_bytes(rom[0x50:0x54], "little")
    table_size = int.from_bytes(rom[0x54:0x58], "little")
    if not helper_offset <= table_offset < helper_offset + len(code):
        raise ValueError("ARM9 extension does not overlap the overlay table as expected")

    fat_offset = int.from_bytes(rom[0x48:0x4C], "little")
    fat_size = int.from_bytes(rom[0x4C:0x50], "little")
    used_end = max(
        int.from_bytes(rom[offset + 4 : offset + 8], "little")
        for offset in range(fat_offset, fat_offset + fat_size, 8)
    )
    new_table_offset = (used_end + 0x1FF) & ~0x1FF
    new_table_end = new_table_offset + table_size
    if new_table_end > len(rom):
        raise ValueError("Not enough unused ROM space for the overlay table")

    rom[new_table_offset:new_table_end] = rom[table_offset : table_offset + table_size]
    rom[0x50:0x54] = new_table_offset.to_bytes(4, "little")
    rom[helper_offset : helper_offset + len(code)] = code
    rom[0x2C:0x30] = (arm9_size + len(code)).to_bytes(4, "little")
    used_rom_size = max(
        int.from_bytes(rom[0x80:0x84], "little"), new_table_end
    )
    rom[0x80:0x84] = used_rom_size.to_bytes(4, "little")
    rom[0x15E:0x160] = crc16(rom[:0x15E]).to_bytes(2, "little")
    return helper_address


def assemble(addr: int, source: str) -> bytes:
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM + KS_MODE_LITTLE_ENDIAN)
    encoded, _ = ks.asm(source, addr=addr)
    return bytes(encoded)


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
        ldrheq r2, [r1, #2]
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

    title_touch_read_branch = assemble(0x020063FC, "bl 0x02005f98")
    write_arm9(rom, 0x020063FC, title_touch_read_branch)

    # Synthetic ABXY samples must enter the gesture recognizer as touch input,
    # not as the simultaneous pad code returned by func_02003508.
    touch_gesture_pad_filter = assemble(0x0200643C, "mov r0, #0")
    write_arm9(rom, 0x0200643C, touch_gesture_pad_filter)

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
        bleq 0x0203826c

    combo_done:
        mov r2, #0x80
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
        tst r1, #0x1700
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
        ldrh r2, [r0, #0x2c]
        cmp r2, #0xc0
        moveq r2, #0x40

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

    physical_button_touch = assemble(
        0x02053148,
        """
        mov r1, #1
        strh r1, [r0, #0x30]
        b 0x020381e0
        """,
    )
    if len(physical_button_touch) > 0x20:
        raise ValueError(
            f"physical button touch helper too large: {len(physical_button_touch)}"
        )
    write_arm9(rom, 0x02053148, physical_button_touch)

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

    touch_lock_sound = assemble(
        0x0203826C,
        """
        push {r0, r2, r3, lr}
        str r12, [r2]
        mov r0, #0
        mov r1, r12, lsr #15
        rsb r1, r1, #0x36
        bl 0x0200c320
        pop {r0, r2, r3, pc}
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
    write_ov46(rom, 0x02289AF8, save_menu_input_dispatcher)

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
    write_ov46(rom, 0x02289A9C, save_menu_click_helper)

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
    write_ov0(rom, 0x02287140, save_slot_input_helper)

    save_slot_navigation_finish = assemble(
        0x02287108,
        """
        cmp r2, #3
        subge r2, r2, #3
        str r2, [r4, #0xc60]
        bx lr
        """,
    )
    if len(save_slot_navigation_finish) > 0x14:
        raise ValueError(
            "save slot navigation finish too large: "
            f"{len(save_slot_navigation_finish)}"
        )
    write_ov0(rom, 0x02287108, save_slot_navigation_finish)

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
    write_ov0(rom, 0x022870E8, save_slot_select)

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
    write_ov0(rom, 0x02287248, save_grid_action_helper)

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
    write_ov0(rom, 0x02287374, save_grid_action_finish)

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
        bx lr
        """,
    )
    if len(save_grid_navigation_helper) > 0x34:
        raise ValueError(
            f"save grid navigation helper too large: {len(save_grid_navigation_helper)}"
        )
    write_ov46(rom, 0x02289B9C, save_grid_navigation_helper)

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
    write_ov0(rom, 0x022872A8, save_menu_confirmation_helper)

    save_confirmation_navigation = assemble(
        0x0228730C,
        """
        tst r1, #0x60
        movne r2, #0
        moveq r2, #1
        str r2, [r4, #0xc84]
        bx lr
        """,
    )
    if len(save_confirmation_navigation) > 0x18:
        raise ValueError(
            "save confirmation navigation too large: "
            f"{len(save_confirmation_navigation)}"
        )
    write_ov0(rom, 0x0228730C, save_confirmation_navigation)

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
    write_ov0(rom, 0x022873E8, save_confirmation_activate)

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
    write_ov0(rom, 0x0228745C, save_confirmation_yes)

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
    write_ov0(rom, 0x022874D0, save_confirmation_no)

    save_menu_input_branch = assemble(0x02288294, "bl 0x02289af8")
    write_ov46(rom, 0x02288294, save_menu_input_branch)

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
        orr r2, r2, #0x6000
        str r2, [r1]

        mov r0, r4
        bl 0x0228bbd0
        cmp r0, #0
        bne done

        ldr r5, cursor_state
        ldr r9, [r5]
        cmp r9, #0
        beq find_first
        ldr r2, [r9]
        ldr r1, tile_vtable
        cmp r2, r1
        bne reset_cursor
        ldr r2, [r9, #0x94]
        cmp r2, #2
        beq selected_mode
        ldr r2, [r9, #8]
        cmp r2, #0
        beq reset_cursor
        mov r0, r9
        bl is_playable
        cmp r0, #0
        bne have_cursor

    reset_cursor:
        mov r0, #0
        str r0, [r5]
        str r0, [r5, #4]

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
        ldr r0, key_state
        ldrh r0, [r0, #2]
        ands r1, r0, #0xf0
        beq check_accept
        mov r7, #5
        tst r0, #0x10
        movne r7, #1
        bne navigation_start
        tst r0, #0x20
        mvnne r7, #0
        bne navigation_start
        tst r0, #0x40
        mvnne r7, #4

    navigation_start:
        ldr r5, cursor_state
        ldr r8, [r5, #4]
        str r7, [r5, #8]
        mov r6, #0x37

    navigation_loop:
        ldr r7, [r5, #8]
        add r8, r8, r7
        cmp r8, #0x37
        subge r8, r8, #0x37
        cmp r8, #0
        addlt r8, r8, #0x37
        add r0, r4, #0xb00
        add r0, r0, #0xe8
        ldr r7, [r0, r8, lsl #2]
        cmp r7, #0
        beq navigation_next
        ldr r2, [r7]
        ldr r1, tile_vtable
        cmp r2, r1
        bne navigation_next
        ldr r2, [r7, #8]
        cmp r2, #0
        beq navigation_next
        mov r0, r7
        bl is_playable
        cmp r0, #0
        bne set_cursor

    navigation_next:
        subs r6, r6, #1
        bne navigation_loop
        b done

    set_cursor:
        cmp r7, r9
        beq done
        mov r0, r9
        mov r1, #0
        bl 0x02288e7c
        ldr r5, cursor_state
        str r7, [r5]
        str r8, [r5, #4]
        mov r0, r7
        mov r1, #1
        bl 0x02288e7c
        mov r0, r7
        bl play_cursor_sound
        b done

    check_accept:
        ldr r0, key_state
        ldrh r0, [r0, #2]
        tst r0, #1
        beq done
        mov r0, r9
        mov r1, #0
        bl 0x022888d0
        b done

    selected_mode:
        ldr r0, key_state
        ldrh r0, [r0, #2]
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
        pop {r6, r7, r8, r9}
        mov r0, r4
        b 0x0228acb0

    return_from_update:
        pop {r6, r7, r8, r9}
        pop {r3, r4, r5, pc}

    is_playable:
        ldr r1, [r0, #0x98]
        cmp r1, #2
        movne r0, #1
        moveq r0, #0
        bx lr

    play_cursor_sound:
        push {r4, r5, r6, lr}
        mov r4, r0
        mov r0, #0
        mov r1, #0x35
        bl 0x0200c320
        mov r5, r0
        ldr r0, game_state
        ldr r0, [r0]
        ldr r1, [r4, #0x9c]
        ldr r2, [r4, #0xa0]
        bl 0x0201598c
        cmp r0, #0
        beq cursor_sound_done
        mov r0, r5
        mov r1, #0x40
        bl 0x0200c4d0

    cursor_sound_done:
        pop {r4, r5, r6, pc}

    key_state:
        .word 0x02053610
    action_mask:
        .word 0x0203812c
    cursor_state:
        .word 0x0228f208
    tile_vtable:
        .word 0x0228d3e0
    game_state:
        .word 0x0228f204
        """,
    )

    expected_address = relocate_overlay_with_code(rom, 18, helper)
    if expected_address != helper_address:
        raise ValueError(
            f"Unexpected overlay 18 helper address: 0x{expected_address:08x}"
        )
    game_select_update_hook = assemble(0x0228ACAC, f"b 0x{helper_address:08x}")
    write_overlay(rom, 18, 0x0228ACAC, game_select_update_hook)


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

    apply_button_menu_patch(rom)
    apply_game_select_patch(rom)
    apply_title_prompt_patch(rom)

    output_path.write_bytes(rom)
    print(f"Wrote: {output_path}")
    print(f"Base: {base_desc}")
    print(f"Verified/applied Touchless PPF bytes: {ppf_changed}")
    print(f"Output SHA1: {sha1(rom)}")


if __name__ == "__main__":
    main()
