from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, press, run_frames


SAVE_UPDATE = 0x02288290
SOUND_PLAY = 0x0200C320


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare A and staggered A+B from each save slot.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('occupied', type=Path)
    parser.add_argument('empty', type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    scene = [0]
    sounds: list[int] = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        emu.memory.register_exec(
            SAVE_UPDATE,
            lambda _address, _size: scene.__setitem__(
                0, emu.memory.register_arm9.r0 & 0xFFFFFFFF
            ),
        )
        emu.memory.register_exec(
            SOUND_PLAY,
            lambda _address, _size: sounds.append(
                emu.memory.register_arm9.r1 & 0xFFFFFFFF
            ),
        )
        mem = emu.memory.unsigned

        def load(state: Path, occupied: bool, slot: int) -> None:
            emu.savestate.load_file(str(state.resolve()))
            emu.volume_set(0)
            scene[0] = 0
            run_frames(emu, 25)
            assert 0x02000000 <= scene[0] < 0x02400000
            if occupied:
                mode = mem.read_long(scene[0] + 0xBB4)
                assert mode in (0, 3), f'Unexpected occupied save mode: {mode}'
                if mode == 3:
                    press(emu, Keys.KEY_B, hold=8, after=180)
            for _ in range(slot):
                press(emu, Keys.KEY_DOWN, hold=8, after=40)
            assert mem.read_long(scene[0] + 0xBB4) == 0
            assert mem.read_long(scene[0] + 0xC60) == slot
            sounds.clear()

        def trigger(order: str) -> None:
            first, second = (
                (Keys.KEY_A, Keys.KEY_B)
                if order == 'a_then_b' else (Keys.KEY_B, Keys.KEY_A)
            )
            emu.input.keypad_add_key(keymask(first))
            run_frames(emu, 1)
            emu.input.keypad_add_key(keymask(second))
            run_frames(emu, 8)
            emu.input.keypad_rm_key(keymask(first) | keymask(second))
            run_frames(emu, 240)

        for label, state, occupied in (
            ('occupied', args.occupied, True),
            ('empty', args.empty, False),
        ):
            for slot in range(3):
                for order in ('a', 'ab', 'a_then_b', 'b_then_a'):
                    load(state, occupied, slot)
                    before = emu.screenshot()
                    if order == 'a':
                        press(emu, Keys.KEY_A, hold=8, after=240)
                    elif order == 'ab':
                        press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=240)
                    else:
                        trigger(order)
                    mode = mem.read_long(scene[0] + 0xBB4)
                    print(
                        f'{label} slot={slot} input={order} mode={mode} '
                        f'focus={mem.read_long(scene[0] + 0xC60)} '
                        f'pixels={changed_pixels(before, emu.screenshot())} '
                        f'sounds={sounds}',
                        flush=True,
                    )
                    assert emu.is_running()
                    if order == 'a':
                        assert mode == (3 if occupied else 4)
                        assert 0x24 in sounds
                    if order == 'ab':
                        assert mode == 0 and 0x24 not in sounds
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
