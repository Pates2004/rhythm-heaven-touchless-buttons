from __future__ import annotations

from desmume.emulator import DeSmuME


def unlock_profile(emu: DeSmuME, profile: int) -> None:
    """Set the profile flags used by the game's own unlocked-content checks."""
    for address in range(profile, profile + 0x1A):
        emu.memory.write_byte(address, 5)
    emu.memory.write_byte(profile + 0x1A, 1)  # Medal Corner
    emu.memory.write_byte(profile + 0x1B, 2)  # all stages / remixes
    emu.memory.write_byte(profile + 0x1C, 1)  # Cafe
    emu.memory.write_byte(profile + 0x1D, 1)  # Battle of the Bands
    for address in range(profile + 0x1E, profile + 0x37):
        emu.memory.write_byte(address, 5)
