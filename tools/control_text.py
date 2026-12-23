"""Apply authored control hints without distributing the original game text."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct


EDITS_PATH = Path(__file__).with_name('control_text_edits.json')


def ascii_advances(font: bytes) -> dict[str, int]:
    if font[:4] != b'RTFN' or len(font) < 0x2C:
        raise ValueError('Invalid Latin NFTR')
    if struct.unpack_from('<I', font, 8)[0] != len(font):
        raise ValueError('Truncated Latin NFTR')
    if font[0x10:0x14] != b'FNIF':
        raise ValueError('Missing FINF')
    cwdh, cmap = struct.unpack_from('<II', font, 0x24)
    if not (8 <= cwdh <= len(font) - 8 and 8 <= cmap <= len(font) - 14):
        raise ValueError('Invalid font block pointers')
    if font[cwdh-8:cwdh-4] != b'HDWC' or font[cmap-8:cmap-4] != b'PAMC':
        raise ValueError('Invalid font block signatures')
    first, last, next_width = struct.unpack_from('<HHI', font, cwdh)
    low, high, kind, _, _, start = struct.unpack_from('<HHHHIH', font, cmap)
    if first != 0 or next_width or (low, high, kind) != (0x20, 0x7E, 0):
        raise ValueError('Unsupported Latin font metrics/map')
    if last < start + high - low or cwdh + 8 + 3*(last+1) > len(font):
        raise ValueError('Truncated glyph widths')
    return {chr(code): font[cwdh + 8 + (start + code - low)*3 + 2]
            for code in range(low, high + 1)}


def line_widths(text: str, advances: dict[str, int]) -> list[int]:
    return [sum(advances[char] for char in line) for line in text.split('\n')]


def apply_control_text(rom: bytearray) -> None:
    from build_touchless_buttons import nitrofs_file_info, overlay_info

    _, start, end = nitrofs_file_info(rom, 'font/FontOriginalLatin.NFTR')
    advances = ascii_advances(bytes(rom[start:end]))
    pending = []
    overlays = {}
    edits = json.loads(EDITS_PATH.read_text(encoding='ascii'))
    # Each row holds overlay ID, offset, capacity, original-span digest and
    # replacement parts. A [start, end] part copies a range from the local ROM.
    for overlay, offset, capacity, digest, parts in edits:
        if overlay not in overlays:
            _, ram, size, _, start, end = overlay_info(rom, overlay)
            if end - start != size:
                raise ValueError('Compressed instructional overlay')
            words = {value for (value,) in struct.iter_unpack('<I', rom[start:end - size % 4])}
            overlays[overlay] = ram, size, start, words
        ram, size, start, words = overlays[overlay]
        if offset % 4 or capacity <= 0 or not 0 <= offset < offset + capacity <= size:
            raise ValueError(f'Invalid instructional span in overlay {overlay}')
        address = ram + offset
        if address not in words or any(p in words for p in range(address + 1, address + capacity)):
            raise ValueError(f'Invalid instructional reference in overlay {overlay}')
        start += offset
        source = rom[start:start + capacity]
        old, terminator, padding = source.partition(b'\0')
        if (hashlib.sha256(source).hexdigest() != digest
                or not terminator or any(padding)):
            raise ValueError(f'Unexpected instructional text in overlay {overlay}')
        old = old.decode('ascii')
        composed = []
        for part in parts:
            if isinstance(part, str):
                composed.append(part)
            else:
                lo, hi = part
                if not 0 <= lo < hi <= len(old):
                    raise ValueError(f'Invalid text copy range in overlay {overlay}')
                composed.append(old[lo:hi])
        new = ''.join(composed)
        before, after = line_widths(old, advances), line_widths(new, advances)
        replacement = new.encode('ascii') + b'\0'
        if len(replacement) > capacity or len(after) > len(before) or max(after) > max(before):
            raise ValueError(f'Replacement text exceeds layout bounds in overlay {overlay}')
        pending.append((start, replacement.ljust(capacity, b'\0')))
    for start, replacement in pending:
        rom[start:start + len(replacement)] = replacement
