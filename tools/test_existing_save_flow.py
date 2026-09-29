from __future__ import annotations

import argparse
from pathlib import Path

from desmume.controls import Keys
from desmume.emulator import DeSmuME, StartFrom

from test_button_flow import identify_overlay, press, run_frames


GAME_SELECT_UPDATE = 0x0228ACAC
SAVE_UPDATE = 0x02288290


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rom", type=Path)
    parser.add_argument("battery", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=24)
    parser.add_argument("--practice-state", type=Path)
    parser.add_argument('--stop-at-practice', action='store_true')
    parser.add_argument('--import-after-boot', action='store_true')
    parser.add_argument('--force-size', type=int, default=0)
    parser.add_argument('--save-type', type=int)
    parser.add_argument('--stop-at-save', action='store_true')
    parser.add_argument('--skip-import', action='store_true')
    parser.add_argument('--movie-sram', action='store_true')
    parser.add_argument('--title-flag', action='store_true')
    parser.add_argument('--slot-index', type=int, choices=range(3), default=0)
    parser.add_argument('--stop-at-save-options', action='store_true')
    args = parser.parse_args()

    rom = args.rom.resolve()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    emu = DeSmuME()
    scene = [0]
    save_scene = [0]
    practice_saved = False
    try:
        if args.save_type is not None:
            emu.set_savetype(args.save_type)
        emu.open(str(rom))
        emu.volume_set(0)
        if args.movie_sram:
            emu.movie.record(
                str(output.with_suffix('.dsm')),
                'Diagnostic',
                StartFrom.START_SRAM,
                str(args.battery.resolve()),
            )
            emu.volume_set(0)
        if not args.movie_sram and not args.skip_import and not args.import_after_boot and not emu.backup.import_file(
            str(args.battery.resolve()), args.force_size
        ):
            raise RuntimeError("Battery save import failed")

        def capture_scene(_address: int, _size: int) -> None:
            scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        def capture_save_scene(_address: int, _size: int) -> None:
            save_scene[0] = emu.memory.register_arm9.r0 & 0xFFFFFFFF

        emu.memory.register_exec(GAME_SELECT_UPDATE, capture_scene)
        emu.memory.register_exec(SAVE_UPDATE, capture_save_scene)
        run_frames(emu, 900)
        if args.import_after_boot and not args.skip_import and not args.movie_sram:
            if not emu.backup.import_file(
                str(args.battery.resolve()), args.force_size
            ):
                raise RuntimeError('Battery save import after boot failed')
            emu.reset()
            emu.volume_set(0)
            run_frames(emu, 900)
        if args.title_flag:
            title = emu.memory.unsigned.read_long(0x0205320C)
            if not 0x02000000 <= title < 0x02400000:
                title = 0x022C1878
            if emu.memory.unsigned.read_long(title + 0xBB4) != 1:
                raise RuntimeError('Title prompt was not ready')
            emu.memory.write_long(title + 0xC3C, 1)
            run_frames(emu, 360)
        else:
            press(emu, Keys.KEY_A, Keys.KEY_B, hold=8, after=360)
        if args.stop_at_save:
            mem = emu.memory.unsigned
            print(
                f'save_screen=ok scene=0x{save_scene[0]:08x} '
                f'state={mem.read_long(save_scene[0] + 0xBB4) if save_scene[0] else -1}'
            )
            emu.savestate.save_file(str(output.with_suffix('.dst')))
            emu.screenshot().save(output.with_suffix('.png'))
            return
        emu.screenshot().save(output.with_name(output.name + "_title_ab.png"))

        for step in range(1, args.steps + 1):
            if step == 1:
                for _ in range(args.slot_index):
                    press(emu, Keys.KEY_DOWN, hold=8, after=30)
                selected = emu.memory.unsigned.read_long(save_scene[0] + 0xC60)
                assert selected == args.slot_index, (
                    f'Save slot {args.slot_index} was not selected: {selected}'
                )
            overlays = identify_overlay(emu, rom)[:5]
            print(
                f"step={step:02d} overlays={overlays} "
                f"scene=0x{scene[0]:08x} save=0x{save_scene[0]:08x} "
                f"save_state={emu.memory.unsigned.read_long(save_scene[0] + 0xBB4) if save_scene[0] else -1} "
                f"input_mask=0x{emu.memory.unsigned.read_long(0x0203812C):08x}"
            )
            emu.screenshot().save(
                output.with_name(output.name + f"_step_{step:02d}.png")
            )
            if (
                args.stop_at_save_options
                and save_scene[0]
                and emu.memory.unsigned.read_long(save_scene[0] + 0xBB4) == 3
            ):
                state_path = output.with_suffix('.dst')
                emu.savestate.save_file(str(state_path))
                emu.screenshot().save(output.with_suffix('.png'))
                print(f'occupied_save_options_state={state_path}')
                return
            if scene[0]:
                state = output.with_suffix(".dst")
                emu.savestate.save_file(str(state))
                emu.screenshot().save(output.with_suffix(".png"))
                print(f"game_select_state={state}")
                return
            ids = {overlay_id for _, overlay_id in overlays}
            if 15 in ids and args.practice_state and not practice_saved:
                practice_path = args.practice_state.resolve()
                practice_path.parent.mkdir(parents=True, exist_ok=True)
                emu.savestate.save_file(str(practice_path))
                practice_saved = True
                if args.stop_at_practice:
                    return
                print(f"practice_state={practice_path}")
            if save_scene[0] and emu.memory.unsigned.read_long(save_scene[0] + 0xBB4) == 6:
                press(emu, Keys.KEY_LEFT, hold=8, after=30)
            press(emu, Keys.KEY_A, hold=8, after=60 if 15 in ids else 360)

        raise RuntimeError("Game Select was not reached from the battery save")
    finally:
        if args.movie_sram and emu.movie.is_active():
            emu.movie.stop()
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
