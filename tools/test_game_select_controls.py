from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME

from test_button_flow import changed_pixels, identify_overlay, press, run_frames, touch
from test_game_select_progression import refresh_helper, refresh_input_patch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("savestate", type=Path)
    parser.add_argument('--output', type=Path, default=Path('Workspace/game_select'))
    parser.add_argument(
        '--prompt-state', type=Path,
        default=Path('Workspace/game_select_prompt.dst'),
    )
    args = parser.parse_args()

    rom = args.rom.resolve()
    state = args.savestate.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    args.prompt_state.resolve().parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scenes: list[int] = []
    try:
        emu.open(str(rom))
        emu.volume_set(0)

        def load(path: Path) -> None:
            emu.savestate.load_file(str(path))
            refresh_helper(emu, rom, clear_cursor=False)
            refresh_input_patch(emu, rom)
            emu.volume_set(0)
            scenes.clear()
            emu.memory.register_exec(
                0x0228ACAC,
                lambda _address, _size: scenes.append(
                    emu.memory.register_arm9.r0 & 0xFFFFFFFF
                ),
            )
            run_frames(emu, 2)

        load(state)
        before = emu.screenshot()
        run_frames(emu, 300)
        current = emu.screenshot()
        current.save(output.with_name(output.name + "_idle.png"))
        print(
            f"idle_changed={changed_pixels(before, current)} "
            f"overlay={identify_overlay(emu, rom)[:3]}"
        )
        emu.savestate.save_file(str(args.prompt_state.resolve()))
        state = args.prompt_state.resolve()

        tests = (
            ("up", (Keys.KEY_UP,)),
            ("down", (Keys.KEY_DOWN,)),
            ("left", (Keys.KEY_LEFT,)),
            ("right", (Keys.KEY_RIGHT,)),
            ("a", (Keys.KEY_A,)),
            ("b", (Keys.KEY_B,)),
            ("select", (Keys.KEY_SELECT,)),
            ("lr", (Keys.KEY_L, Keys.KEY_R)),
        )
        for name, keys in tests:
            load(state)
            before = emu.screenshot()
            press(emu, *keys, hold=8, after=240)
            current = emu.screenshot()
            current.save(output.with_name(output.name + f"_{name}.png"))
            changed = changed_pixels(before, current)
            print(
                f"{name}_changed={changed} "
                f"overlay={identify_overlay(emu, rom)[:3]}"
            )
            if name in {"up", "down", "left", "right", "a"}:
                assert changed > 0, f"{name} did not change Game Select"

        load(state)
        before = emu.screenshot()
        touch(emu, 64, 96, hold=8, after=240)
        current = emu.screenshot()
        current.save(output.with_name(output.name + "_physical_tile.png"))
        physical_changed = changed_pixels(before, current)
        print(
            f"physical_tile_changed={physical_changed} "
            f"overlay={identify_overlay(emu, rom)[:3]}"
        )
        assert physical_changed > 0

        for sequence_name, sequence in (
            ("right_a", ((Keys.KEY_RIGHT,), (Keys.KEY_A,))),
            ("up_a", ((Keys.KEY_UP,), (Keys.KEY_A,))),
            ("a_a", ((Keys.KEY_A,), (Keys.KEY_A,))),
            ("a_a_a", ((Keys.KEY_A,), (Keys.KEY_A,), (Keys.KEY_A,))),
            ("a_b", ((Keys.KEY_A,), (Keys.KEY_B,))),
            ("a_b_a", ((Keys.KEY_A,), (Keys.KEY_B,), (Keys.KEY_A,))),
            (
                "a_b_a_a",
                ((Keys.KEY_A,), (Keys.KEY_B,), (Keys.KEY_A,), (Keys.KEY_A,)),
            ),
            ("a_a_b", ((Keys.KEY_A,), (Keys.KEY_A,), (Keys.KEY_B,))),
            (
                "a_a_select",
                ((Keys.KEY_A,), (Keys.KEY_A,), (Keys.KEY_SELECT,)),
            ),
        ):
            load(state)
            for keys in sequence:
                press(emu, *keys, hold=8, after=240)
            current = emu.screenshot()
            current.save(output.with_name(output.name + f"_{sequence_name}.png"))
            overlays = identify_overlay(emu, rom)
            print(
                f"{sequence_name}_overlay={overlays[:3]}"
            )
            if sequence_name == "a_a":
                assert 18 not in {overlay_id for _, overlay_id in overlays}, (
                    'A did not enter the selected minigame'
                )
            if sequence_name in {"a_b", "a_b_a"}:
                scene = scenes[-1]
                assert 0x02000000 <= scene < 0x02400000
                selected = emu.memory.unsigned.read_long(scene + 0x118C)
                assert selected == (sequence_name == "a_b_a")
            if sequence_name == "a_b_a_a":
                assert 18 not in {overlay_id for _, overlay_id in overlays}
            if sequence_name in {"a_a_a", "a_a_b", "a_a_select"}:
                assert 18 not in {overlay_id for _, overlay_id in overlays}

        load(state)
        press(emu, Keys.KEY_A, hold=8, after=240)
        touch(emu, 236, 96, hold=8, after=240)
        assert 18 not in {i for _, i in identify_overlay(emu, rom)}

        load(state)
        for _ in range(4):
            press(emu, Keys.KEY_A, hold=8, after=240)
        run_frames(emu, 300)
        gameplay = emu.screenshot()
        gameplay.save(output.with_name(output.name + "_gameplay.png"))
        assert 18 not in {i for _, i in identify_overlay(emu, rom)}
        assert gameplay.convert("RGB").getbbox() is not None

        print(
            f"running={emu.is_running()} "
            f"pc=0x{emu.memory.register_arm9.r15 & 0xFFFFFFFF:08x}"
        )
        assert emu.is_running()
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
