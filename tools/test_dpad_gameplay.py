from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from test_button_flow import press, run_frames
from test_game_select_progression import refresh_input_patch


ACTION_MASK = 0x0203812C
EVENT_DISPATCH = 0x02006418
PAD_CODE_FALLBACK = 0x02038208
PAD_EVENT_FALLBACK = 0x02038214


def read_u16(emu: DeSmuME, address: int) -> int:
    return int.from_bytes(emu.memory.unsigned[address : address + 2], "little")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--no-refresh", action="store_true")
    parser.add_argument(
        "--expect-fallback", action="store_true",
        help="Require the legacy pad handler (not active on tutorial screens).",
    )
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    emu = DeSmuME()
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        current_case = [""]
        events: dict[str, Counter[tuple[int, int, int, int]]] = {}
        fallback_calls = {PAD_CODE_FALLBACK: 0, PAD_EVENT_FALLBACK: 0}

        def capture_event(_address: int, _size: int) -> None:
            name = current_case[0]
            if not name:
                return
            registers = emu.memory.register_arm9
            stack = registers.r13 & 0xFFFFFFFF
            event = (
                registers.r0 & 0xFFFFFFFF,
                read_u16(emu, stack),
                read_u16(emu, stack + 2),
                read_u16(emu, stack + 4),
            )
            events[name][event] += 1

        def capture_fallback(address: int, _size: int) -> None:
            if current_case[0]:
                fallback_calls[address] += 1

        emu.memory.register_exec(EVENT_DISPATCH, capture_event)
        emu.memory.register_exec(PAD_CODE_FALLBACK, capture_fallback)
        emu.memory.register_exec(PAD_EVENT_FALLBACK, capture_fallback)

        for name, key in (
            ("up", Keys.KEY_UP),
            ("down", Keys.KEY_DOWN),
            ("left", Keys.KEY_LEFT),
            ("right", Keys.KEY_RIGHT),
        ):
            emu.savestate.load_file(str(state))
            if not args.no_refresh:
                refresh_input_patch(emu, rom)
            emu.volume_set(0)
            run_frames(emu, 2)
            events[name] = Counter()
            fallback_calls[PAD_CODE_FALLBACK] = 0
            fallback_calls[PAD_EVENT_FALLBACK] = 0
            initial_mask = emu.memory.unsigned.read_long(ACTION_MASK)
            current_case[0] = name
            press(emu, key, hold=8, after=120)
            current_case[0] = ""
            final_mask = emu.memory.unsigned.read_long(ACTION_MASK)
            synthetic = events[name][(1, 128, 96, 1)]
            print(
                f"{name}: fallback_code={fallback_calls[PAD_CODE_FALLBACK]} "
                f"fallback_event={fallback_calls[PAD_EVENT_FALLBACK]} "
                f"synthetic_central={synthetic} "
                f"events={sum(events[name].values())} "
                f"mask=0x{initial_mask:08x}->0x{final_mask:08x} "
                f"running={emu.is_running()}"
            )
            if args.expect_fallback:
                assert fallback_calls[PAD_EVENT_FALLBACK] > 0
            assert synthetic == 0
            assert final_mask == initial_mask
            assert emu.is_running()
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
