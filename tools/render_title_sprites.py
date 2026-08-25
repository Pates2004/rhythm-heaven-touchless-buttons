from __future__ import annotations

from pathlib import Path
import struct

from PIL import Image, ImageDraw

from list_nds_files import directory_files


ROM_PATH = Path("Rhythm Heaven Touchless.nds")
OUTPUT_DIR = Path("diagnostics/title_assets")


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


def rom_file(rom: bytes, name: str) -> bytes:
    for _file_id, current_name, start, end in directory_files(rom):
        if current_name == name:
            return rom[start:end]
    raise ValueError(f"NitroFS file not found: {name}")


def read_palette(data: bytes) -> list[tuple[int, int, int, int]]:
    if data[:4] != b"RLCN" or data[0x10:0x14] != b"TTLP":
        raise ValueError("Unsupported NCLR")
    data_size = struct.unpack_from("<I", data, 0x20)[0]
    data_offset = struct.unpack_from("<I", data, 0x24)[0] + 0x18
    colors = []
    for value, in struct.iter_unpack(
        "<H", data[data_offset : data_offset + data_size]
    ):
        red = (value & 0x1F) * 255 // 31
        green = ((value >> 5) & 0x1F) * 255 // 31
        blue = ((value >> 10) & 0x1F) * 255 // 31
        colors.append((red, green, blue, 255))
    while len(colors) < 256:
        colors.extend(colors[: min(16, 256 - len(colors))])
    return colors


def read_tiles(data: bytes) -> tuple[list[bytes], int, int, bool]:
    data = lz10_decompress(data)
    if data[:4] != b"RGCN" or data[0x10:0x14] != b"RAHC":
        raise ValueError("Unsupported NCGR/NCBR")
    depth = struct.unpack_from("<I", data, 0x1C)[0]
    vram_mode = struct.unpack_from("<I", data, 0x20)[0]
    tiled = not bool(struct.unpack_from("<I", data, 0x24)[0] & 0xFF)
    data_size = struct.unpack_from("<I", data, 0x28)[0]
    data_offset = struct.unpack_from("<I", data, 0x2C)[0] + 0x18
    tile_size = 32 if depth == 3 else 64
    raw = data[data_offset : data_offset + data_size]
    tile_factor = 1 << ((vram_mode >> 20) & 3)
    return (
        [raw[i : i + tile_size] for i in range(0, len(raw), tile_size)],
        depth,
        tile_factor,
        tiled,
    )


def tile_pixels(tile: bytes, depth: int) -> list[int]:
    if depth == 4:
        return list(tile)
    pixels = []
    for value in tile:
        pixels.extend((value & 0xF, value >> 4))
    return pixels


def dimensions(attr0: int, attr1: int) -> tuple[int, int]:
    shape = (attr0 >> 14) & 3
    size = (attr1 >> 14) & 3
    table = {
        0: ((8, 8), (16, 16), (32, 32), (64, 64)),
        1: ((16, 8), (32, 8), (32, 16), (64, 32)),
        2: ((8, 16), (8, 32), (16, 32), (32, 64)),
    }
    if shape not in table:
        return 0, 0
    return table[shape][size]


def read_cells(data: bytes) -> list[list[tuple[int, int, int]]]:
    if data[:4] != b"RECN" or data[0x10:0x14] != b"KBEC":
        raise ValueError("Unsupported NCER")
    cell_count = struct.unpack_from("<H", data, 0x18)[0]
    cells_offset = 0x10 + struct.unpack_from("<I", data, 0x1C)[0]
    oam_offset = cells_offset + cell_count * 8
    cells = []
    for index in range(cell_count):
        count, _attributes, relative = struct.unpack_from(
            "<HHI", data, cells_offset + index * 8
        )
        objects = []
        for object_index in range(count):
            objects.append(
                struct.unpack_from(
                    "<HHH", data, oam_offset + relative + object_index * 6
                )
            )
        cells.append(objects)
    return cells


def render_tile(
    tile: bytes,
    depth: int,
    palette: list[tuple[int, int, int, int]],
    palette_bank: int,
) -> Image.Image:
    image = Image.new("RGBA", (8, 8))
    pixels = tile_pixels(tile, depth)
    base = palette_bank * 16 if depth == 3 else 0
    rendered = []
    for value in pixels:
        red, green, blue, _alpha = palette[base + value]
        rendered.append((red, green, blue, 0 if value == 0 else 255))
    image.putdata(rendered)
    return image


def render_cell(
    objects: list[tuple[int, int, int]],
    tiles: list[bytes],
    depth: int,
    tile_factor: int,
    tiled: bool,
    palette: list[tuple[int, int, int, int]],
) -> Image.Image:
    visible_objects = [
        obj
        for obj in objects
        if (obj[0] & 0x100) or not (obj[0] & 0x200)
    ]
    if not visible_objects:
        return Image.new("RGBA", (8, 8))

    origin_x = visible_objects[0][1] & 0x1FF
    origin_y = visible_objects[0][0] & 0xFF

    def unwrap(value: int, origin: int, period: int) -> int:
        while value - origin > period // 2:
            value -= period
        while origin - value > period // 2:
            value += period
        return value

    bounds = []
    for attr0, attr1, _attr2 in visible_objects:
        x = unwrap(attr1 & 0x1FF, origin_x, 256)
        y = unwrap(attr0 & 0xFF, origin_y, 256)
        width, height = dimensions(attr0, attr1)
        bounds.append((x, y, x + width, y + height))
    left = min(bound[0] for bound in bounds)
    top = min(bound[1] for bound in bounds)
    right = max(bound[2] for bound in bounds)
    bottom = max(bound[3] for bound in bounds)
    image = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)))

    for attr0, attr1, attr2 in reversed(visible_objects):
        x = unwrap(attr1 & 0x1FF, origin_x, 256)
        y = unwrap(attr0 & 0xFF, origin_y, 256)
        width, height = dimensions(attr0, attr1)
        tile_index = (attr2 & 0x3FF) * tile_factor
        palette_bank = (attr2 >> 12) & 0xF
        sprite = Image.new("RGBA", (width, height))
        if tiled:
            for tile_y in range(height // 8):
                for tile_x in range(width // 8):
                    index = tile_index + tile_y * (width // 8) + tile_x
                    if index >= len(tiles):
                        continue
                    tile = render_tile(tiles[index], depth, palette, palette_bank)
                    sprite.alpha_composite(tile, (tile_x * 8, tile_y * 8))
        else:
            raw = b"".join(tiles)
            bytes_per_pixel = 1 if depth == 4 else 0.5
            byte_count = int(width * height * bytes_per_pixel)
            raw_pixels = raw[
                tile_index * len(tiles[0]) : tile_index * len(tiles[0]) + byte_count
            ]
            values = tile_pixels(raw_pixels, depth)
            base = palette_bank * 16 if depth == 3 else 0
            sprite.putdata(
                [
                    (*palette[base + value][:3], 0 if value == 0 else 255)
                    for value in values
                ]
            )
        if not attr0 & 0x100:
            if attr1 & 0x1000:
                sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if attr1 & 0x2000:
                sprite = sprite.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        image.alpha_composite(sprite, (x - left, y - top))
    return image


def contact_sheet(cells: list[Image.Image], name: str) -> None:
    scale = 2
    slot_width = 144
    slot_height = 112
    columns = 6
    rows = (len(cells) + columns - 1) // columns
    sheet = Image.new("RGBA", (columns * slot_width, rows * slot_height), "#303030")
    draw = ImageDraw.Draw(sheet)
    for index, cell in enumerate(cells):
        x = index % columns * slot_width
        y = index // columns * slot_height
        preview = cell.resize(
            (cell.width * scale, cell.height * scale), Image.Resampling.NEAREST
        )
        max_width = slot_width - 8
        max_height = slot_height - 22
        if preview.width > max_width or preview.height > max_height:
            ratio = min(max_width / preview.width, max_height / preview.height)
            preview = preview.resize(
                (max(1, int(preview.width * ratio)), max(1, int(preview.height * ratio))),
                Image.Resampling.NEAREST,
            )
        sheet.alpha_composite(preview, (x + 4, y + 18))
        draw.text((x + 4, y + 3), f"cell {index}", fill="white")
    sheet.save(OUTPUT_DIR / name)


def render_background(rom: bytes, map_name: str, output_name: str) -> None:
    palette = read_palette(rom_file(rom, "grapharc/title/title_bg.NCLR"))
    tiles, depth, _tile_factor, _tiled = read_tiles(
        rom_file(rom, "grapharc/title/title_bg.NCGR_LZ")
    )
    screen = lz10_decompress(rom_file(rom, map_name))
    if screen[:4] != b"RCSN" or screen[0x10:0x14] != b"NRCS":
        raise ValueError("Unsupported NSCR")
    width, height = struct.unpack_from("<HH", screen, 0x18)
    data_size = struct.unpack_from("<I", screen, 0x20)[0]
    entries = struct.iter_unpack("<H", screen[0x24 : 0x24 + data_size])
    image = Image.new("RGBA", (width, height))
    for index, (entry,) in enumerate(entries):
        tile_index = entry & 0x3FF
        tile = render_tile(tiles[tile_index], depth, palette, entry >> 12)
        if entry & 0x400:
            tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if entry & 0x800:
            tile = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        image.alpha_composite(
            tile, ((index % (width // 8)) * 8, (index // (width // 8)) * 8)
        )
    image.save(OUTPUT_DIR / output_name)


def main() -> None:
    rom = ROM_PATH.read_bytes()
    palette = read_palette(rom_file(rom, "grapharc/title/title.NCLR"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    render_background(
        rom, "grapharc/title/title_bg.NSCR_LZ", "title_bg_S.png"
    )
    render_background(
        rom, "grapharc/title/title_bg_M.NSCR_LZ", "title_bg_M.png"
    )
    for suffix in ("S", "M"):
        graphics_extension = "NCBR_LZ" if suffix == "S" else "NCGR_LZ"
        tiles, depth, tile_factor, tiled = read_tiles(
            rom_file(rom, f"grapharc/title/title_{suffix}.{graphics_extension}")
        )
        cells = read_cells(rom_file(rom, f"grapharc/title/title_{suffix}.NCER"))
        rendered = [
            render_cell(cell, tiles, depth, tile_factor, tiled, palette)
            for cell in cells
        ]
        individual_dir = OUTPUT_DIR / f"title_{suffix}_cells"
        individual_dir.mkdir(exist_ok=True)
        for index, cell in enumerate(rendered):
            cell.resize(
                (cell.width * 6, cell.height * 6), Image.Resampling.NEAREST
            ).save(individual_dir / f"cell_{index:03d}.png")
        contact_sheet(rendered, f"title_{suffix}_cells.png")
        print(
            f"title_{suffix}: {len(tiles)} tiles, depth={depth}, "
            f"tile_factor={tile_factor}, "
            f"tiled={tiled}, "
            f"{len(cells)} cells"
        )


if __name__ == "__main__":
    main()
