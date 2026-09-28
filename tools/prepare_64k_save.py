from __future__ import annotations

import argparse
from pathlib import Path


SAVE_SIZE = 8192
PADDED_SIZE = 524288
PROFILE_MARKER = b'RHYTHM_HH'


def convert(source: Path, destination: Path) -> None:
    if source.resolve() == destination.resolve():
        raise ValueError('Source and destination must differ')
    if destination.exists():
        raise FileExistsError(f'Refusing to overwrite {destination}')

    data = source.read_bytes()
    if len(data) != PADDED_SIZE:
        raise ValueError(f'Expected a {PADDED_SIZE}-byte padded save, got {len(data)}')
    if any(data[SAVE_SIZE:]):
        raise ValueError('The padded area contains data; refusing to truncate it')
    if data[:4096] != data[4096:SAVE_SIZE]:
        raise ValueError('The two save blocks differ; refusing to truncate')
    if any(data[offset:offset + len(PROFILE_MARKER)] != PROFILE_MARKER
           for offset in (0x400, 0x800, 0xC00)):
        raise ValueError('The expected Rhythm Heaven profile headers are missing')

    destination.write_bytes(data[:SAVE_SIZE])
    print(f'Prepared 64-Kbit save: {destination} ({SAVE_SIZE} bytes)')


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Remove verified zero padding from a Rhythm Heaven raw save.'
    )
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    convert(args.source, args.destination)


if __name__ == '__main__':
    main()
