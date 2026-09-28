# Rhythm Heaven Touchless Buttons - controls

Build the game using your own legally obtained US Touchless ROM. The build
script prints the SHA-1 of the ROM it produces. A work-in-progress build is
not a tested final release.

| DS input | Action |
| --- | --- |
| `A` | Confirm or select in menus, including the game-description OK button. Performs Touchless actions in minigames. |
| `B` | Back or cancel in menus, including game descriptions. Performs Touchless actions in minigames. |
| `X` / `Y` | Touchless actions in minigames. |
| `D-Pad` | Navigate menus, save slots, games, lists and options. Legacy Touchless game actions remain available. |
| `A+B` | Leave the title screen by pressing both at once. This is only a title-screen shortcut; `Start` is not an alternative. |
| `Select` | Use a visible Skip control during a tutorial. In ordinary menus it is ignored; in a pause with a tutorial skip available, it resumes via Skip. It does not bypass all mandatory practice. |
| `L+R` | Toggle the physical touchscreen lock. While locked, physical touch is ignored. |
| `L` / `R` separately | Remain available to game code. In Rockers 2, hold `A`, then press `R` to visibly bend the held note. Other guitar actions are not yet certified. |
| `Start` | Pause a running minigame where the original game supports it. It is not a global shortcut. |

Open `installfiles/Rhythm Heaven Touchless Buttons.nds` directly. The older
`C:/Dsmume/Roms/Rhythm Heaven Touchless Buttons.nds` is a different build,
and the former ROM path at the project root no longer exists. Restart your
emulator after switching ROMs; old savestates are not compatible.

| DS input | Project DeSmuME keyboard | Project melonDS keyboard |
| --- | --- | --- |
| `A` / `B` | `X` / `Z` | `Z` / `X` |
| `X` / `Y` | `S` / `A` | `A` / `S` |
| D-pad | Arrow keys | Arrow keys |
| `L` / `R` | `Q` / `W` | `Q` / `W` |
| `Select` / `Start` | Shift / Enter | Space / Enter |

Press `X+Z` in DeSmuME or `Z+X` in melonDS to activate the DS title-screen
`A+B` shortcut. It plays the same success cue as the original title slide.

During minigames, A/B/X/Y and the D-pad follow the original Skelux Touchless
input handler. They are not interchangeable with the menu commands: B backs
out in menus but keeps its native Touchless action during a game. The earlier
patch that synthesized a center tap on A/B and the same rightward flick on
both X/Y has been removed from gameplay. The new-save introduction keeps
button-generated inputs until Game Select appears; result screens also use
menu-style input, so A/B work there. The game's original Touchless behavior
still needs score-level testing for each required action.

The action-reference audit found that Love Lizards, Love Lab and segments
of Remixes 3, 4 and 10 require a slide. No new slide button mapping has been
invented; the original Touchless controls are retained. Touch still works
when unlocked, but scored button-only completion of these actions is not
verified.

## Title and saves

The original touch/slide code is retained. Both title paths reached the save
screen in DeSmuME: `A+B`, or an in-bounds slide starting on `Touch me!`.
The title graphic shows `A+B OR SLIDE`. In the emulator's touchscreen
coordinates, hold near (112, 96) briefly and flick to (255, 96); the game is
designed to be held sideways, so this moves the graphic upward in its normal
orientation. Old emulator savestates can contain incompatible code and scene
pointers. Physical DS hardware has not been tested.

Use the D-pad to choose a save slot or navigate the name grid and confirmation
choices. The selected slot, name-grid item and Yes/No choice are visibly
highlighted. All four arrows cycle through the three slots; `A` opens the
highlighted slot. Confirmation starts on No; press left or up for Yes. `A`
selects and `B` cancels. Navigation, confirmation and cancellation play
UI cues from the game's loaded menu bank; touch still works.

On an occupied slot, `A` opens Start, Change Label, Erase and Back. Use the
D-pad to move through them; `A` activates the selected option and `B` returns
to the slots. Erase confirmation defaults to No. Move left/up to Yes and press
`A` to erase; `B` cancels. The original touch buttons still work.

Some raw saves are 512 KiB files with a 64-Kbit (8 KiB) save followed by
zero padding. DeSmuME may detect these as 4-Mbit saves and show empty slots.
`tools/prepare_64k_save.py` produces a separate 8-KiB copy after verifying
the entire discarded area is zero. Keep the original; import the prepared
copy into an emulator using 64-Kbit save memory. Do not overwrite an existing
emulator save without making a backup. Loading this prepared save in the
DeSmuME Python backend was verified; other emulator import flows were not.

## Game Select

The D-pad navigates game tiles without selecting the touchscreen slider. It
also reaches available side menus. Moving between games plays a cursor cue;
pressing `A` on a playable game plays a confirmation cue and opens its
description. Press `A` again to confirm OK; `B` closes the description. Touch
selection remains available when unlocked.

On a completed save, the four side entries (Cafe, Medal Corner, Guitar
Lessons, and Battle of the Bands) open with `A`. Guitar Lessons can take
several seconds to render after selection. The original touch entry for
Medal Corner was checked independently.

The native game-selection cursor sound rises by one semitone on an active
Perfect target. Inactive campaigns and unrelated games use the normal cue.
The raised cue was checked with a simulated active Perfect flag in the
emulator; a naturally scheduled Perfect has not been retested on this build.

## Pause

While a minigame is paused, use the D-pad to move between Continue and Quit.
The selected button visibly darkens and moving plays a cursor sound. `A`
activates the selected choice; `B` resumes the game even if Quit was selected.
The original touchscreen buttons still work when touch is unlocked. Closing
and reopening pause starts with Continue selected again.

## Touchscreen lock

Press both shoulder buttons to lock and again to unlock. Both transitions
use UI cue `0x23`; locking raises its pitch by one semitone, while unlocking
keeps its original pitch. There is not yet an on-screen lock/unlock message.
Sound playback and actual touch suppression were checked in a muted emulator;
the audible timbre and physical DS hardware remain untested.
