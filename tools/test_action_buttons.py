from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from test_button_flow import run_frames
from test_game_select_progression import refresh_input_patch


ACTION_MASK = 0x0203812C
EVENT_DISPATCH = 0x02006418


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--no-refresh", action="store_true")
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    emu = DeSmuME()
    emu.open(str(rom))
    emu.volume_set(0)

    current_case = [""]
    events: dict[str, Counter[tuple[int, int, int, int]]] = {
        name: Counter() for name in ("IDLE", "A", "B", "X", "Y")
    }

    def read_u16(address: int) -> int:
        return int.from_bytes(emu.memory.unsigned[address : address + 2], "little")

    def capture_event(_address: int, _size: int) -> None:
        if not current_case[0]:
            return
        registers = emu.memory.register_arm9
        stack = registers.r13 & 0xFFFFFFFF
        event = (
            registers.r0 & 0xFFFFFFFF,
            read_u16(stack),
            read_u16(stack + 2),
            read_u16(stack + 4),
        )
        events[current_case[0]][event] += 1

    emu.memory.register_exec(EVENT_DISPATCH, capture_event)
    try:
        for name, key in (
            ("IDLE", None),
            ("A", Keys.KEY_A),
            ("B", Keys.KEY_B),
            ("X", Keys.KEY_X),
            ("Y", Keys.KEY_Y),
        ):
            emu.savestate.load_file(str(state))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
            emu.volume_set(0)
            run_frames(emu, 2)
            initial_mask = emu.memory.unsigned.read_long(ACTION_MASK)
            current_case[0] = name
            if key is not None:
                emu.input.keypad_add_key(keymask(key))
            run_frames(emu, 8)
            if key is not None:
                emu.input.keypad_rm_key(keymask(key))
            run_frames(emu, 4)
            current_case[0] = ""

            taps = events[name][(1, 128, 96, 1)]
            flicks = sum(
                count
                for (result, x, y, pressed), count in events[name].items()
                if result == 1 and x > 128 and y == 97 and pressed == 1
            )
            max_flick_x = max(
                (x for result, x, y, pressed in events[name]
                 if result == 1 and y == 97 and pressed == 1),
                default=0,
            )
            final_mask = emu.memory.unsigned.read_long(ACTION_MASK)
            print(
                f"{name}: tap_events={taps} flick_events={flicks} "
                f"max_flick_x={max_flick_x} "
                f"mask=0x{initial_mask:08x}->0x{final_mask:08x}"
            )
            assert final_mask == initial_mask
            if key is None:
                assert taps == flicks == 0
            elif name in {"A", "B"}:
                assert taps > 0, f"{name} did not synthesize a tap"
            else:
                assert flicks > 0 and max_flick_x >= 159, (
                    f"{name} did not synthesize a moving flick"
                )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
