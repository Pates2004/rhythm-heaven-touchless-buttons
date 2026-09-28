from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from build_touchless_buttons import arm9_offset
from test_button_flow import run_frames


ROOT = Path(__file__).resolve().parents[1]
BASE_ROM = ROOT / 'Rhythm Heaven Touchless.nds'
BASE_INPUT_RANGES = (
    (0x02005EA0, 0x02005EA4),
    (0x02006414, 0x02006418),
    (0x0200643C, 0x02006440),
    (0x0200F85C, 0x0200F860),
    (0x0200F884, 0x0200F888),
    (0x02038064, 0x020381A8),
)
CASES = (
    ('A', Keys.KEY_A),
    ('B', Keys.KEY_B),
    ('X', Keys.KEY_X),
    ('Y', Keys.KEY_Y),
    ('UP', Keys.KEY_UP),
    ('DOWN', Keys.KEY_DOWN),
    ('LEFT', Keys.KEY_LEFT),
    ('RIGHT', Keys.KEY_RIGHT),
    ('L', Keys.KEY_L),
    ('R', Keys.KEY_R),
)


def restore_base_input(emu: DeSmuME, base: bytes) -> None:
    for start, end in BASE_INPUT_RANGES:
        source = base[arm9_offset(start) : arm9_offset(end)]
        emu.memory.write(start, end, 1, source)


def sample(emu: DeSmuME, state: Path, base: bytes, key: int | None,
           native: bool, hold: int) -> tuple[list[tuple[int, ...]], list[tuple[int, ...]]]:
    events: list[tuple[int, ...]] = []
    touch_states: list[tuple[int, ...]] = []
    recording = [False]

    def event(_address: int, _size: int) -> None:
        if not recording[0]:
            return
        regs = emu.memory.register_arm9
        sp = regs.r13 & 0xFFFFFFFF
        memory = emu.memory.unsigned
        events.append((
            regs.r0 & 0xFFFFFFFF,
            memory.read_short(sp), memory.read_short(sp + 2),
            memory.read_short(sp + 4), memory.read_short(sp + 0xC),
        ))

    def touch_state(_address: int, _size: int) -> None:
        if not recording[0]:
            return
        regs = emu.memory.register_arm9
        address = regs.r0 & 0xFFFFFFFF
        memory = emu.memory.unsigned
        touch_states.append((
            regs.r1 & 0xFFFFFFFF,
            memory.read_long(address + 0x18),
            memory.read_short(address + 0x2C),
            memory.read_short(address + 0x2E),
        ))

    emu.savestate.load_file(str(state))
    emu.volume_set(0)
    if not native:
        restore_base_input(emu, base)
    emu.memory.register_exec(0x02006418, event)
    emu.memory.register_exec(0x02005EBC, touch_state)
    run_frames(emu, 2)
    recording[0] = True
    if key is not None:
        emu.input.keypad_add_key(keymask(key))
    run_frames(emu, hold)
    if key is not None:
        emu.input.keypad_rm_key(keymask(key))
    run_frames(emu, 5)
    recording[0] = False
    assert emu.is_running()
    return events, touch_states


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare minigame input against unmodified Touchless ARM9 code.'
    )
    parser.add_argument('rom', type=Path)
    parser.add_argument('states', type=Path, nargs='+')
    parser.add_argument('--hold', type=int, default=8)
    parser.add_argument('--require-actions', action='store_true')
    args = parser.parse_args()
    base = BASE_ROM.read_bytes()
    emu = DeSmuME()
    failures = []
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        for state in args.states:
            state = state.resolve()
            idle = None
            for name, key in (('IDLE', None), *CASES):
                baseline = sample(emu, state, base, key, False, args.hold)
                candidate = sample(emu, state, base, key, True, args.hold)
                if key is None:
                    idle = baseline
                reacts = baseline != idle
                same_events = baseline[0] == candidate[0]
                same_states = baseline[1] == candidate[1]
                print(
                    f'{state.stem} {name}: event={same_events} '
                    f'touch_state={same_states} '
                    f'base_reacts={reacts} '
                    f'base={len(baseline[0])}/{len(baseline[1])} '
                    f'built={len(candidate[0])}/{len(candidate[1])}',
                    flush=True,
                )
                if not (same_events and same_states):
                    failures.append((state.stem, name, baseline, candidate))
                if args.require_actions and name in ('A', 'B', 'X', 'Y'):
                    assert reacts, f'{state.stem}: base Touchless ignored {name}'
        for state, name, baseline, candidate in failures[:4]:
            print(f'{state} {name} BASE={baseline} BUILT={candidate}')
        assert not failures, f'{len(failures)} input cases differ from Touchless'
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == '__main__':
    main()
