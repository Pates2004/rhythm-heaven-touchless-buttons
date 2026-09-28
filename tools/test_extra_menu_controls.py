from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from disasm_nds import overlay_data
from test_button_flow import identify_overlay, press, run_frames, touch
from test_game_select_progression import refresh_input_patch


MENU_CASES = {
    "battle": (47, 0x02287F58, "AAAAAAAARRB"),
    "medal": (51, 0x02287A64, "RRA B".replace(" ", "")),
}

VIRTUAL_TOUCH_STATE = 0x02296F80
VIRTUAL_TOUCH_POSITION = 0x02296F84


def word(emu: DeSmuME, address: int) -> int:
    return emu.memory.unsigned.read_long(address) & 0xFFFFFFFF


def refresh_overlay_hook(
    emu: DeSmuME, rom: Path, overlay_id: int, hook_address: int
) -> None:
    base, overlay = overlay_data(rom.read_bytes(), overlay_id)
    offset = hook_address - base
    hook = overlay[offset : offset + 4]
    emu.memory.write(hook_address, hook_address + len(hook), 1, hook)


def describe_scene(emu: DeSmuME, case: str, scene: int) -> str:
    base_offset = 0xBEC if case == "battle" else 0xBE8
    enabled = []
    for index in range(5):
        item = word(emu, scene + base_offset + index * 4)
        enabled.append(word(emu, item + 8) if item else -1)
    if case == "battle":
        dialog = word(emu, scene + 0xC08)
        dialog_enabled = word(emu, dialog + 8) if dialog else -1
        return f"items={enabled} dialog={dialog_enabled}"
    return f"items={enabled}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument("--case", choices=MENU_CASES, required=True)
    parser.add_argument("--keys")
    parser.add_argument("--after", type=int, default=180)
    parser.add_argument("--touch-x", type=int, default=240)
    parser.add_argument("--touch-y", type=int, default=40)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--save-state", type=Path)
    parser.add_argument(
        "--enable-menu-item", type=int, action="append", default=[],
        help="Enable a locked Medal Corner item in emulator RAM for diagnostics.",
    )
    parser.add_argument('--no-refresh', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    overlay_id, update_address, default_keys = MENU_CASES[args.case]
    key_names = (args.keys or default_keys).upper()
    key_map = {
        "A": Keys.KEY_A,
        "B": Keys.KEY_B,
        "U": Keys.KEY_UP,
        "D": Keys.KEY_DOWN,
        "L": Keys.KEY_LEFT,
        "R": Keys.KEY_RIGHT,
    }

    emu = DeSmuME()
    scenes: list[int] = []
    sounds: list[tuple[int, int]] = []
    input_samples: list[int] = []
    action_calls: list[tuple[int, int]] = []
    touch_samples: list[tuple[int, int, int]] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)
        emu.savestate.load_file(str(args.savestate.resolve()))
        emu.volume_set(0)
        if not args.no_refresh:
            refresh_input_patch(emu, rom)
            refresh_overlay_hook(emu, rom, overlay_id, update_address)

        def capture_scene(_address: int, _size: int) -> None:
            scene = emu.memory.register_arm9.r0 & 0xFFFFFFFF
            if 0x02000000 <= scene < 0x02400000:
                scenes[:] = [scene]
            new_keys = emu.memory.unsigned.read_short(0x02053612) & 0xFFFF
            if new_keys:
                input_samples.append(new_keys)

        def capture_sound(_address: int, _size: int) -> None:
            registers = emu.memory.register_arm9
            sounds.append(
                (registers.r0 & 0xFFFFFFFF, registers.r1 & 0xFFFFFFFF)
            )

        def capture_touch_event(_address: int, _size: int) -> None:
            stack = emu.memory.register_arm9.r13 & 0xFFFFFFFF
            sample = (
                emu.memory.unsigned.read_short(stack) & 0xFFFF,
                emu.memory.unsigned.read_short(stack + 2) & 0xFFFF,
                emu.memory.unsigned.read_short(stack + 4) & 0xFFFF,
            )
            if sample[2] or word(emu, VIRTUAL_TOUCH_STATE):
                touch_samples.append(sample)

        emu.memory.register_exec(update_address, capture_scene)
        emu.memory.register_exec(0x0200C320, capture_sound)
        emu.memory.register_exec(0x02006418, capture_touch_event)
        for address in (0x02285EBC, 0x02285F24, 0x02286644):
            emu.memory.register_exec(
                address,
                lambda called, _size: action_calls.append(
                    (called, emu.memory.register_arm9.r0 & 0xFFFFFFFF)
                ),
            )
        run_frames(emu, 4)
        if not scenes:
            raise RuntimeError("Menu scene update was not called")

        scene = scenes[0]
        for index in args.enable_menu_item:
            if args.case != "medal" or index not in (2, 3):
                parser.error("Only locked Medal Corner items 2 and 3 can be enabled")
            item = word(emu, scene + 0xBE8 + index * 4)
            if not 0x02000000 <= item < 0x02400000:
                raise AssertionError(f"Medal Corner item {index} was not found")
            emu.memory.write_long(item + 8, 1)
        print(f"initial overlay={identify_overlay(emu, rom)[:4]}")
        print(f"initial {describe_scene(emu, args.case, scene)}")
        emu.screenshot().save(output.with_name(f"{output.name}_00.png"))

        for step, key_name in enumerate(key_names, 1):
            sounds.clear()
            input_samples.clear()
            action_calls.clear()
            touch_samples.clear()
            if key_name == "T":
                touch(
                    emu,
                    args.touch_x,
                    args.touch_y,
                    hold=8,
                    after=args.after,
                )
            else:
                press(emu, key_map[key_name], hold=8, after=args.after)
            overlays = identify_overlay(emu, rom)[:4]
            overlay_loaded = overlay_id in {loaded_id for _, loaded_id in overlays}
            detail = describe_scene(emu, args.case, scene) if overlay_loaded else "exited"
            print(
                f"{key_name}{step:02d} overlay={overlays} "
                f"keys={[hex(value) for value in input_samples]} "
                f"calls={[(hex(address), hex(item)) for address, item in action_calls]} "
                f"sounds={sounds} pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x} "
                f"virtual=0x{word(emu, VIRTUAL_TOUCH_STATE):x}/"
                f"0x{word(emu, VIRTUAL_TOUCH_POSITION):08x} "
                f"touch={touch_samples} {detail}"
            )
            emu.screenshot().save(
                output.with_name(f"{output.name}_{step:02d}_{key_name}.png")
            )
            if not overlay_loaded:
                break
        if args.save_state:
            destination = args.save_state.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            emu.savestate.save_file(str(destination))
            print(f"saved={destination}")
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
