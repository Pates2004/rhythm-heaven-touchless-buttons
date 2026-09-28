from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import run_frames
from test_game_select_progression import refresh_input_patch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    args = parser.parse_args()

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        samples: list[tuple] = []
        scene = [0]

        def capture(_address: int, _size: int) -> None:
            mem = emu.memory.unsigned
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            key = mem.read_short(0x02053610)
            new = mem.read_short(0x02053612)
            selected = mem.read_long(scene[0] + 0xC60)
            state = mem.read_long(scene[0] + 0xBB4)
            grid = mem.read_long(scene[0] + 0xC84)
            samples.append((key, new, state, selected, grid))

        emu.memory.register_exec(0x02288290, capture)
        emu.savestate.load_file(str(args.savestate.resolve()))
        refresh_input_patch(emu, args.rom.resolve())
        base, overlay = overlay_data(args.rom.resolve().read_bytes(), 46)
        hook = overlay[0x02288294 - base : 0x02288298 - base]
        emu.memory.write(0x02288294, 0x02288298, 1, hook)
        emu.volume_set(0)
        run_frames(emu, 4)
        print("idle", samples[-4:])
        for name, key in (("right", Keys.KEY_RIGHT), ("a", Keys.KEY_A)):
            samples.clear()
            emu.input.keypad_add_key(keymask(key))
            run_frames(emu, 1)
            emu.input.keypad_rm_key(keymask(key))
            run_frames(emu, 8)
            mem = emu.memory.unsigned
            print(
                name,
                "samples", samples,
                "state", mem.read_long(scene[0] + 0xBB4),
                "selected", mem.read_long(scene[0] + 0xC60),
                "grid", mem.read_long(scene[0] + 0xC84),
                "running", emu.is_running(),
            )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
