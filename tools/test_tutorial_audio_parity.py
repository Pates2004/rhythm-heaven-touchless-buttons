from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data


SOUND_CALL = 0x02281400
SOUND_PLAY = 0x0200C320
SOUND_PITCH = 0x0200C4D0


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare a Built to Scale tutorial against the original Touchless sound call.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('state', type=Path, help='Fresh state on the first white tutorial line')
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.state.resolve()
    source = rom.read_bytes()
    base = (Path(__file__).resolve().parents[1] / 'Rhythm Heaven Touchless.nds').read_bytes()
    base_address, base_overlay = overlay_data(base, 0)
    candidate_address, candidate_overlay = overlay_data(source, 0)
    original_call = base_overlay[SOUND_CALL - base_address:SOUND_CALL - base_address + 4]
    patched_call = candidate_overlay[
        SOUND_CALL - candidate_address:SOUND_CALL - candidate_address + 4
    ]
    assert len(original_call) == 4 and original_call != patched_call

    emu = DeSmuME()
    sounds: list[int] = []
    pitches: list[int] = []
    recording = [False]
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        memory = emu.memory.unsigned

        def sound(_address: int, _size: int) -> None:
            if recording[0]:
                sounds.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        def pitch(_address: int, _size: int) -> None:
            if recording[0]:
                pitches.append(emu.memory.register_arm9.r1 & 0xFFFFFFFF)

        emu.memory.register_exec(SOUND_PLAY, sound)
        emu.memory.register_exec(SOUND_PITCH, pitch)

        def run(original: bool) -> tuple[list[int], list[int], list[tuple[int, ...]]]:
            emu.savestate.load_file(str(state))
            emu.volume_set(0)
            if original:
                emu.memory.write(SOUND_CALL, SOUND_CALL + 4, 1, original_call)
            sounds.clear()
            pitches.clear()
            samples: list[tuple[int, ...]] = []
            recording[0] = True

            def frames(count: int) -> None:
                for _ in range(count):
                    emu.cycle(with_joystick=False)
                    samples.append(tuple(
                        value
                        for channel in range(16)
                        for value in (
                            memory.read_long(0x04000400 + channel * 16),
                            memory.read_long(0x04000408 + channel * 16) & 0xFFFF,
                        )
                    ))

            def press(key: int, hold: int, after: int) -> None:
                mask = keymask(key)
                emu.input.keypad_update(mask)
                frames(hold)
                emu.input.keypad_rm_key(mask)
                frames(after)

            for _ in range(3):
                press(Keys.KEY_A, 2, 125)
            frames(420)
            press(Keys.KEY_B, 8, 60)
            press(Keys.KEY_X, 18, 120)
            recording[0] = False
            assert emu.is_running(), 'Tutorial stopped during audio sampling'
            return list(sounds), list(pitches), samples

        original = run(True)
        current = run(False)
        assert 0x02 in original[0], 'B did not reach the native practice cue'
        assert len(original[2]) == len(current[2])
        assert any(sample != original[2][0] for sample in original[2][1:]), (
            'No channel activity was captured in the tutorial'
        )
        assert current == original, (
            'Tutorial sound IDs, pitch calls or channel frequencies differ '
            'from the original Touchless sound call',
            original[0], current[0], original[1], current[1],
            next((index for index, (left, right) in enumerate(zip(original[2], current[2]))
                  if left != right), None),
        )
        print(f'tutorial_audio=original_touchless_call_parity '
              f'frames={len(current[2])} cues={len(current[0])} '
              f'pitch_calls={len(current[1])}')
    finally:
        recording[0] = False
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
