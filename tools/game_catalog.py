from __future__ import annotations


# Confirmed by the English description screen for each unlocked US game tile.
STAGE_TILES = {
    1: (22, 17, 12, 7, 2),
    2: (21, 16, 11, 6, 1),
    3: (23, 18, 13, 8, 3),
    4: (32, 37, 42, 47, 52),
    5: (31, 36, 41, 46, 51),
    6: (33, 38, 43, 48, 53),
    8: (20, 15, 10, 5, 0),
    9: (24, 19, 14, 9, 4),
    10: (30, 35, 40, 45, 50),
    11: (34, 39, 44, 49, 54),
}

STAGE_GAMES = {
    1: ('Built to Scale', 'Glee Club', 'Fillbots', 'Fan Club', 'Remix 1'),
    2: ('Rhythm Rally', 'Shoot-Em-Up', 'Blue Birds', 'Moai Doo-Wop', 'Remix 2'),
    3: ('Love Lizards', 'Crop Stomp', 'Freeze Frame', 'The Dazzles', 'Remix 3'),
    4: ('Munchy Monk', 'DJ School', 'Drummer Duel', 'Love Lab', 'Remix 4'),
    5: ('Splashdown', 'Big Rock Finish', 'Dog Ninja', 'Frog Hop', 'Remix 5'),
    6: ('Space Soccer', 'Lockstep', 'Rockers', 'Karate Man', 'Remix 6'),
    8: ('Built to Scale 2', 'The Dazzles 2', 'Frog Hop 2', 'Fan Club 2', 'Remix 7'),
    9: ('Rhythm Rally 2', 'Fillbots 2', 'Blue Birds 2', 'Lockstep 2', 'Remix 8'),
    10: ('Moai Doo-Wop 2', 'Karate Man 2', 'Glee Club 2',
         'Space Soccer 2', 'Remix 9'),
    11: ('Shoot-Em-Up 2', 'Splashdown 2', 'Munchy Monk 2',
         'Rockers 2', 'Remix 10'),
}

GAME_NAMES_BY_TILE = {
    tile: STAGE_GAMES[stage][position]
    for stage, tiles in STAGE_TILES.items()
    for position, tile in enumerate(tiles)
}


def tile_for(stage: int, position: int) -> int | None:
    tiles = STAGE_TILES.get(stage, ())
    return tiles[position - 1] if 0 < position <= len(tiles) else None
