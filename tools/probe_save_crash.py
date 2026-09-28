from __future__ import annotations

from pathlib import Path

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME

from test_button_flow import run_frames


ROM = Path("trash/save_menu_click_fix_2026-08-26.nds")


def main() -> None:
    emu = DeSmuME()
    events: list[tuple] = []
    try:
        emu.open(str(ROM.resolve()))
        emu.volume_set(0)

        def capture(name: str):
            def callback(_address: int, _size: int) -> None:
                regs = emu.memory.register_arm9
                events.append(
                    (
                        name,
                        regs.r0 & 0xFFFFFFFF,
                        regs.r1 & 0xFFFFFFFF,
                        regs.r2 & 0xFFFFFFFF,
                        regs.r3 & 0xFFFFFFFF,
                        regs.r4 & 0xFFFFFFFF,
                        regs.r13 & 0xFFFFFFFF,
                        regs.r14 & 0xFFFFFFFF,
                        regs.r15 & 0xFFFFFFFF,
                        emu.memory.unsigned.read_short(0x02053610),
                        emu.memory.unsigned.read_short(0x02053612),
                    )
                )

            return callback

        for address, name in (
            (0x02288290, "save_update"),
            (0x02297304, "save_helper"),
            (0x02288764, "slot_select"),
            (0x022888F0, "item_click"),
            (0x02006418, "event"),
        ):
            emu.memory.register_exec(address, capture(name))

        for offset in range(0, 0x1C0, 4):
            emu.memory.register_exec(
                0x02297304 + offset, capture(f"helper+0x{offset:x}")
            )

        for _ in range(2400):
            emu.cycle(with_joystick=False)
            title = emu.memory.unsigned.read_long(0x0205320C)
            if not 0x02000000 <= title < 0x02400000:
                title = 0x022C1878
            if (
                emu.memory.unsigned.read_long(title + 0xBB4) == 1
                and emu.memory.unsigned.read_long(title + 0xC0C) != 0
            ):
                break
        print("title_ready", emu.is_running())
        print(
            "hook_bytes",
            bytes(emu.memory.unsigned[0x02288294:0x02288298]).hex(),
            "helper_bytes",
            bytes(emu.memory.unsigned[0x02297304:0x02297314]).hex(),
        )
        run_frames(emu, 180)
        events.clear()
        emu.input.keypad_update(keymask(Keys.KEY_A) | keymask(Keys.KEY_B))
        run_frames(emu, 1)
        print(
            "after_press",
            emu.is_running(),
            bytes(emu.memory.unsigned[0x02288290:0x022882a0]).hex(),
            "pc",
            hex(emu.memory.get_next_instruction() & 0xFFFFFFFF),
        )
        emu.input.keypad_update(0)
        for frame in range(60):
            run_frames(emu, 1)
            if frame < 50 and (frame < 5 or not emu.is_running()):
                print(
                    "frame_after_release",
                    frame + 1,
                    "running",
                    emu.is_running(),
                    "hook",
                    bytes(emu.memory.unsigned[0x02288290:0x022882a0]).hex(),
                    "pc",
                    hex(emu.memory.get_next_instruction() & 0xFFFFFFFF),
                )
                if not emu.is_running():
                    break
        print("running", emu.is_running())
        print("events")
        for event in events[:80]:
            print(event)
        regs = emu.memory.register_arm9
        print(
            "final",
            tuple(
                getattr(regs, f"r{i}") & 0xFFFFFFFF for i in range(13, 16)
            ),
        )
    finally:
        emu.volume_set(0)
        emu.destroy()


if __name__ == "__main__":
    main()
