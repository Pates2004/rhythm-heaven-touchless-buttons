from __future__ import annotations

import argparse
from pathlib import Path
import struct

from PIL import ImageChops
from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from profile_flags import unlock_profile


TITLE = 0x022C1878
TITLE_POINTER = 0x0205320C


def run_frames(emu: DeSmuME, count: int) -> None:
    emu.volume_set(0)
    for _ in range(count):
        emu.cycle(with_joystick=False)


def press(emu: DeSmuME, *keys: int, after: int = 30, hold: int = 1) -> None:
    mask = 0
    for key in keys:
        mask |= keymask(key)
    emu.input.keypad_update(mask)
    run_frames(emu, hold)
    emu.input.keypad_rm_key(mask)
    run_frames(emu, after)


def touch(
    emu: DeSmuME, x: int, y: int, after: int = 30, hold: int = 8
) -> None:
    emu.input.touch_set_pos(x, y)
    run_frames(emu, hold)
    emu.input.touch_release()
    run_frames(emu, after)


def flick_touch(
    emu: DeSmuME,
    start_x: int = 128,
    end_x: int = 192,
    y: int = 96,
    after: int = 240,
) -> None:
    emu.input.touch_set_pos(start_x, y)
    run_frames(emu, 2)
    emu.input.touch_set_pos(end_x, y)
    run_frames(emu, 2)
    emu.input.touch_release()
    run_frames(emu, after)


def changed_pixels(before, after) -> int:
    diff = ImageChops.difference(before.convert("RGB"), after.convert("RGB"))
    return sum(1 for pixel in diff.getdata() if pixel != (0, 0, 0))


def identify_overlay(emu: DeSmuME, rom_path: Path) -> list[tuple[int, int]]:
    rom = rom_path.read_bytes()
    fat_offset, fat_size = struct.unpack_from("<II", rom, 0x48)
    overlay_offset, overlay_size = struct.unpack_from("<II", rom, 0x50)
    scores = []
    for offset in range(overlay_offset, overlay_offset + overlay_size, 0x20):
        overlay_id, ram_address, ram_size = struct.unpack_from("<III", rom, offset)
        file_id = struct.unpack_from("<I", rom, offset + 0x18)[0]
        if file_id * 8 >= fat_size:
            continue
        file_start, file_end = struct.unpack_from("<II", rom, fat_offset + file_id * 8)
        compare_size = min(0x800, ram_size, file_end - file_start)
        loaded = emu.memory.unsigned[ram_address : ram_address + compare_size]
        source = rom[file_start : file_start + compare_size]
        score = sum(a == b for a, b in zip(loaded, source))
        scores.append((score, overlay_id))
    return sorted(scores, reverse=True)[:5]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("--output", type=Path, default=Path("button_flow"))
    parser.add_argument("--unlock-content", action="store_true")
    args = parser.parse_args()

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    emu = DeSmuME()
    try:
        emu.open(str(args.rom.resolve()))
        emu.volume_set(0)
        save_scene = [0]
        input_counts = {
            0x02289AF8: 0,
            0x0205304C: 0,
            0x020530C0: 0,
            0x02289B9C: 0,
            0x02053150: 0,
            0x02288764: 0,
            0x022888F0: 0,
        }
        event_args = []
        practice_events: list[tuple[int, int, tuple[int, ...]]] = []
        practice_trace_enabled = [False]
        button_trace: list[tuple] = []
        trace_enabled = [False]

        def read_u16(address: int) -> int:
            return int.from_bytes(
                emu.memory.unsigned[address : address + 2], "little"
            )

        def trace_button(address: int, _size: int) -> None:
            if not trace_enabled[0] or len(button_trace) >= 80:
                return
            registers = emu.memory.register_arm9
            key_state = (
                read_u16(0x02053610),
                read_u16(0x02053612),
            )
            low_touch = tuple(
                read_u16(0x02263EC8 + offset)
                for offset in (0x18, 0x2C, 0x2E, 0x30, 0x32)
            )
            high_touch = tuple(
                read_u16(0x0205358C + offset) for offset in (0, 2, 4, 6)
            )
            button_trace.append(
                (
                    address,
                    registers.r0,
                    registers.r1,
                    registers.r2,
                    registers.r3,
                    key_state,
                    low_touch,
                    high_touch,
                    emu.memory.unsigned.read_long(0x0226403C),
                )
            )

        for address in (
            0x02038064,
            0x0203809C,
            0x02006AFC,
            0x02038140,
            0x020381E0,
            0x02053160,
            0x02006418,
        ):
            emu.memory.register_exec(address, trace_button)

        def capture_save_scene(_address: int, _size: int) -> None:
            save_scene[0] = emu.memory.register_arm9.r0

        emu.memory.register_exec(0x02288290, capture_save_scene)

        def count_input(address: int, _size: int) -> None:
            input_counts[address] += 1
            if address in (0x02288764, 0x022888F0):
                event_args.append(
                    (
                        address,
                        emu.memory.register_arm9.r0,
                        emu.memory.register_arm9.r1,
                    )
                )

        for address in input_counts:
            emu.memory.register_exec(address, count_input)

        def trace_practice_event(address: int, _size: int) -> None:
            if not practice_trace_enabled[0] or len(practice_events) >= 40:
                return
            registers = emu.memory.register_arm9
            event = registers.r1 & 0xFFFFFFFF
            if 0x02000000 <= event < 0x02400000:
                values = tuple(
                    emu.memory.unsigned.read_long(event + offset)
                    for offset in range(0, 0x18, 4)
                )
            else:
                values = ()
            practice_events.append((address, registers.r0, values))

        for address in (0x02287C04, 0x02288548, 0x02288714):
            emu.memory.register_exec(address, trace_practice_event)
        for _ in range(2400):
            emu.cycle(with_joystick=False)
            title = emu.memory.unsigned.read_long(TITLE_POINTER)
            if not 0x02000000 <= title < 0x02400000:
                title = TITLE
            state = emu.memory.unsigned.read_long(title + 0xBB4)
            button = emu.memory.unsigned.read_long(title + 0xC0C)
            if state == 1 and button != 0:
                break
        else:
            raise RuntimeError("Title prompt did not become ready")

        run_frames(emu, 180)
        press(emu, Keys.KEY_A, Keys.KEY_B, after=360)

        previous = emu.screenshot()
        previous.save(output.with_name(output.name + "_save.png"))
        print(f"overlay_matches={identify_overlay(emu, args.rom.resolve())}")
        print(f"input_counts_before={input_counts}")
        scene = save_scene[0]
        if scene:
            mem = emu.memory.unsigned
            fields = {
                "state": mem.read_long(scene + 0xBB4),
                "previous_state": mem.read_long(scene + 0xBB8),
                "substate": mem.read_long(scene + 0xBBC),
                "slot0": mem.read_long(scene + 0xBF4),
                "slot1": mem.read_long(scene + 0xBF8),
                "slot2": mem.read_long(scene + 0xBFC),
                "selected": mem.read_long(scene + 0xC60),
            }
            print(f"save_scene=0x{scene:08x} fields={fields}")

        directions = (
            ("up", Keys.KEY_UP),
            ("down", Keys.KEY_DOWN),
            ("left", Keys.KEY_LEFT),
            ("right", Keys.KEY_RIGHT),
        )
        for name, key in directions:
            press(emu, key)
            current = emu.screenshot()
            current.save(output.with_name(output.name + f"_{name}.png"))
            selected = (
                emu.memory.unsigned.read_long(save_scene[0] + 0xC60)
                if save_scene[0]
                else None
            )
            print(
                f"{name}_changed_pixels={changed_pixels(previous, current)} "
                f"selected={selected}"
            )
            previous = current

        press(emu, Keys.KEY_A, after=120)
        selected = emu.screenshot()
        selected.save(output.with_name(output.name + "_selected.png"))
        print(f"select_changed_pixels={changed_pixels(previous, selected)}")
        print(f"input_counts_after={input_counts}")
        if save_scene[0]:
            scene = save_scene[0]
            mem = emu.memory.unsigned
            fields = {
                "state": mem.read_long(scene + 0xBB4),
                "previous_state": mem.read_long(scene + 0xBB8),
                "substate": mem.read_long(scene + 0xBBC),
                "selected": mem.read_long(scene + 0xC60),
                "c00": mem.read_long(scene + 0xC00),
                "c04": mem.read_long(scene + 0xC04),
                "c08": mem.read_long(scene + 0xC08),
                "c0c": mem.read_long(scene + 0xC0C),
                "c10": mem.read_long(scene + 0xC10),
                "c14": mem.read_long(scene + 0xC14),
                "c18": mem.read_long(scene + 0xC18),
                "c1c": mem.read_long(scene + 0xC1C),
                "c20": mem.read_long(scene + 0xC20),
                "grid": [mem.read_long(scene + 0xC24 + i * 4) for i in range(15)],
            }
            print(f"after_select_fields={fields}")
            object_names = ("c00", "c04", "c08", "c0c", "c10", "c14", "c18", "c1c", "c20")
            objects = {}
            for name in object_names:
                pointer = fields[name]
                objects[name] = {
                    "vtable": mem.read_long(pointer),
                    "visible": mem.read_long(pointer + 8),
                    "forced_hit": mem.read_long(pointer + 0x38),
                    "value_ac": mem.read_long(pointer + 0xAC),
                    "value_b0": mem.read_long(pointer + 0xB0),
                    "value_b4": mem.read_long(pointer + 0xB4),
                }
            grid0 = fields["grid"][0]
            objects["grid0"] = {
                "vtable": mem.read_long(grid0),
                "visible": mem.read_long(grid0 + 8),
                "value_94": mem.read_long(grid0 + 0x94),
                "value_98": mem.read_long(grid0 + 0x98),
            }
            print(f"after_select_objects={objects}")

            press(emu, Keys.KEY_RIGHT)
            print(
                "grid_cursor_after_right="
                f"{emu.memory.unsigned.read_long(scene + 0xC84)}"
            )
            press(emu, Keys.KEY_A, after=120)
            grid_selected = emu.screenshot()
            grid_selected.save(output.with_name(output.name + "_grid_selected.png"))
            print(
                "after_grid_select_state="
                f"{emu.memory.unsigned.read_long(scene + 0xBB4)}"
            )
            print(f"input_counts_after_grid={input_counts}")
            print(f"event_args={event_args}")
            print(
                "grid0_visible_after="
                f"{emu.memory.unsigned.read_long(fields['grid'][0] + 8)}"
            )
            confirmation_objects = {}
            for name in ("c14", "c18", "c1c", "c20"):
                pointer = fields[name]
                confirmation_objects[name] = {
                    "visible": mem.read_long(pointer + 8),
                    "forced_hit": mem.read_long(pointer + 0x38),
                }
            print(
                "confirmation_fields="
                f"{{'grid_cursor': {mem.read_long(scene + 0xC84)}, "
                f"'operation_flag': {mem.read_long(scene + 0xC88)}}}"
            )
            print(f"confirmation_objects={confirmation_objects}")

            press(emu, Keys.KEY_RIGHT)
            print(f"choice_cursor_after_right={mem.read_long(scene + 0xC84)}")
            press(emu, Keys.KEY_LEFT)
            print(f"choice_cursor_after_left={mem.read_long(scene + 0xC84)}")
            press(emu, Keys.KEY_A, after=600)
            confirmed = emu.screenshot()
            confirmed.save(output.with_name(output.name + "_confirmed.png"))
            print(
                "after_confirmation="
                f"{{'state': {mem.read_long(scene + 0xBB4)}, "
                f"'previous_state': {mem.read_long(scene + 0xBB8)}, "
                f"'substate': {mem.read_long(scene + 0xBBC)}}}"
            )
            print(f"overlay_matches_after_confirmation={identify_overlay(emu, args.rom.resolve())}")

            if args.unlock_content:
                profile = mem.read_long(0x0228F204)
                if not 0x02000000 <= profile < 0x02400000:
                    profile = 0x022A4F24
                unlock_profile(emu, profile)
                print(f"unlocked_profile=0x{profile:08x}")
                menu_state = output.with_name(output.name + "_game_select_unlocked.dst")
                emu.savestate.save_file(str(menu_state))
                print(f"game_select_state={menu_state}")

            run_frames(emu, 180)
            intro = emu.screenshot()
            intro.save(output.with_name(output.name + "_intro_ready.png"))
            for index in range(1, 4):
                button_trace.clear()
                trace_enabled[0] = True
                press(emu, Keys.KEY_A, after=360, hold=8)
                trace_enabled[0] = False
                current = emu.screenshot()
                current.save(output.with_name(output.name + f"_intro_{index}.png"))
                overlays = identify_overlay(emu, args.rom.resolve())
                action_mask = emu.memory.unsigned.read_long(0x0203812C)
                touch_state = (
                    emu.memory.unsigned.read_long(0x0205358C),
                    emu.memory.unsigned.read_long(0x02053590),
                )
                print(
                    f"intro_step_{index}_changed_pixels="
                    f"{changed_pixels(intro, current)} "
                    f"overlay={overlays[:3]} "
                    f"action_mask=0x{action_mask:08x} "
                    f"touch_state={touch_state}"
                )
                print(f"intro_step_{index}_button_trace={button_trace}")
                intro = current
                if any(overlay_id == 15 for _, overlay_id in overlays[:3]):
                    break
            else:
                raise RuntimeError("A did not advance the introduction to overlay 15")

            practice = intro
            for index in range(1, 5):
                press(emu, Keys.KEY_A, after=300)
                current = emu.screenshot()
                current.save(
                    output.with_name(output.name + f"_practice_{index}.png")
                )
                print(
                    f"practice_step_{index}_changed_pixels="
                    f"{changed_pixels(practice, current)} "
                    f"overlay={identify_overlay(emu, args.rom.resolve())[:3]}"
                )
                if index == 2:
                    state_path = output.with_name(
                        output.name + "_practice_ready.dst"
                    )
                    emu.savestate.save_file(str(state_path))
                    print(f"practice_savestate={state_path}")
            practice = current

            press(emu, Keys.KEY_A, hold=8, after=240)
            flicked = emu.screenshot()
            flicked.save(output.with_name(output.name + "_practice_flick.png"))
            print(
                "practice_flick_changed_pixels="
                f"{changed_pixels(practice, flicked)} "
                f"overlay={identify_overlay(emu, args.rom.resolve())[:3]}"
            )

            previous_action = flicked
            action_keys = (
                ("b", (Keys.KEY_B,)),
                ("x", (Keys.KEY_X,)),
                ("y", (Keys.KEY_Y,)),
                ("left_shoulder", (Keys.KEY_L,)),
                ("right_shoulder", (Keys.KEY_R,)),
                ("a_x", (Keys.KEY_A, Keys.KEY_X)),
                ("a_left_shoulder", (Keys.KEY_A, Keys.KEY_L)),
                ("a_right_shoulder", (Keys.KEY_A, Keys.KEY_R)),
            )
            print(
                "practice_guard="
                f"{emu.memory.unsigned.read_long(0x0226403C)}"
            )
            for name, keys in action_keys:
                button_trace.clear()
                trace_enabled[0] = name == "b"
                press(emu, *keys, hold=8, after=240)
                trace_enabled[0] = False
                current = emu.screenshot()
                current.save(
                    output.with_name(output.name + f"_practice_action_{name}.png")
                )
                print(
                    f"practice_action_{name}_changed_pixels="
                    f"{changed_pixels(previous_action, current)} "
                    f"overlay={identify_overlay(emu, args.rom.resolve())[:3]}"
                )
                if name == "b":
                    print(
                        "practice_action_b_trace="
                        f"{[entry for entry in button_trace if entry[0] != 0x02006418]}"
                    )
                previous_action = current

            tap_reference = previous_action
            for tap_x, tap_y in (
                (45, 128),
                (128, 146),
                (127, 45),
                (128, 45),
                (64, 128),
                (128, 64),
                (96, 128),
                (128, 96),
            ):
                practice_events.clear()
                practice_trace_enabled[0] = True
                touch(emu, tap_x, tap_y, after=120)
                practice_trace_enabled[0] = False
                tapped = emu.screenshot()
                print(
                    f"practice_physical_tap_{tap_x}_{tap_y}_changed_pixels="
                    f"{changed_pixels(tap_reference, tapped)} "
                    f"events={practice_events}"
                )
                tap_reference = tapped

            flick_touch(emu)
            physical_flick = emu.screenshot()
            physical_flick.save(
                output.with_name(output.name + "_practice_physical_flick.png")
            )
            print(
                "practice_physical_flick_changed_pixels="
                f"{changed_pixels(previous_action, physical_flick)}"
            )
            print(
                f"practice_running={emu.is_running()} "
                f"arm9_pc=0x{emu.memory.register_arm9.r15 & 0xffffffff:08x}"
            )
    finally:
        emu.destroy()


if __name__ == "__main__":
    main()
