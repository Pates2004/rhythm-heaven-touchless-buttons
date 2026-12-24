"""Texture-free status geometry for the two touchscreen-lock messages."""
from __future__ import annotations


GLYPHS = {
    'S': ('01111', '10000', '10000', '01110', '00001', '00001', '11110'),
    'c': ('00000', '00000', '01110', '10000', '10000', '10001', '01110'),
    'r': ('00000', '00000', '10110', '11001', '10000', '10000', '10000'),
    'e': ('00000', '00000', '01110', '10001', '11111', '10000', '01111'),
    'n': ('00000', '00000', '11110', '10001', '10001', '10001', '10001'),
    'l': ('11000', '01000', '01000', '01000', '01000', '01000', '00110'),
    'o': ('00000', '00000', '01110', '10001', '10001', '10001', '01110'),
    'k': ('10000', '10000', '10010', '10100', '11000', '10100', '10010'),
    'd': ('00001', '00001', '01111', '10001', '10001', '10001', '01111'),
    'u': ('00000', '00000', '10001', '10001', '10001', '10011', '01101'),
    ' ': ('00000',) * 7,
}


def rectangles(text: str):
    """Merge horizontal runs and identical runs on adjacent rows."""
    result = []
    for column, char in enumerate(text):
        previous = {}
        for y, line in enumerate(GLYPHS[char]):
            current = {}
            x = 0
            while x < 5:
                if line[x] == '0':
                    x += 1
                    continue
                end = x + 1
                while end < 5 and line[end] == '1':
                    end += 1
                span = (x, end)
                if span in previous:
                    rectangle = previous[span]
                    rectangle[3] = y * 2 + 2
                else:
                    rectangle = [column * 12 + x * 2, y * 2,
                                 column * 12 + end * 2, y * 2 + 2]
                    result.append(rectangle)
                current[span] = rectangle
                x = end
            previous = current
    return [tuple(rectangle) for rectangle in result]


def status_samples(text: str):
    """Native-screen centers of the rendered two-pixel glyph cells."""
    if text not in ('Screen locked', 'Screen unlocked'):
        raise ValueError('Unsupported status')
    return [(253 - row*2, 7 + character*12 + column*2, bit == '1')
            for character, letter in enumerate(text)
            for row, line in enumerate(GLYPHS[letter])
            for column, bit in enumerate(line)]


def status_pixel_errors(image, text: str):
    """Check both LCDs; the game can swap which one receives native 3D."""
    if image.size != (256, 384):
        raise ValueError('Expected the two native DS framebuffers')
    samples = status_samples(text)
    errors = [sum((min(image.getpixel((x, y + screen*192))[:3]) >= 200) != expected
                  for x, y, expected in samples) for screen in (0, 1)]
    return {'samples': len(samples), 'errors': min(errors), 'screen': errors.index(min(errors))}


def display_list(text: str):
    """A no-texture, no-palette command list; physical DS is held sideways."""
    if text not in ('Screen locked', 'Screen unlocked'):
        raise ValueError('Unsupported status')
    commands = []

    def command(opcode, *values):
        commands.append((opcode, values))

    first_vertex = True
    def vertex(u, v):
        nonlocal first_vertex
        x, y = 255 - v + 230, u
        nx, ny = round((x / 128 - 1) * 4096), round((1 - y / 96) * 4096)
        xy = (nx & 0xFFFF) | ((ny & 0xFFFF) << 16)
        if first_vertex:
            command(0x23, xy, 0xF001)
            first_vertex = False
        else:
            command(0x25, xy)

    def rectangle(x1, y1, x2, y2):
        for u, v in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            vertex(u, v)

    for mode in (0, 2):
        command(0x10, mode)
        command(0x15)
    command(0x60, 0xBFFF0000)
    command(0x2A, 0)
    command(0x10, 0)
    command(0x16, 8192, 0, 0, 0, 0, 8192, 0, 0,
            0, 0, 8192, 0, 0, 0, 128, 8192)
    command(0x29, 0x3F1F00C0)
    command(0x20, 0)
    command(0x40, 1)
    rectangle(2, 230, 190, 254)
    command(0x15)
    command(0x29, 0x3F1F00C0)
    command(0x20, 0x7FFF)
    command(0x40, 1)
    for x1, y1, x2, y2 in rectangles(text):
        rectangle(x1 + 6, y1 + 231, x2 + 6, y2 + 231)
    words = []
    for offset in range(0, len(commands), 4):
        group = commands[offset:offset + 4]
        words.append(sum(opcode << (8 * index) for index, (opcode, _) in enumerate(group)))
        words.extend(value for _, values in group for value in values)
    return words
