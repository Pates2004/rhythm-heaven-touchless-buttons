# Rhythm Heaven Touchless Buttons - controls

Build the game using your own legally obtained US Touchless ROM. The build
script prints the SHA-1 of the ROM it produces. A work-in-progress build is
not a tested final release.

| DS input | Action |
| --- | --- |
| `A` | Confirm or select in menus, including the game-description OK button. Advance ordinary in-game text; perform the original Touchless action during interactive practice and minigames. |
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
`C:/Dsmume/Rhythm Heaven Touchless Buttons.nds` is another older copy,
and the former ROM path at the project root no longer exists. Restart your
emulator after switching ROMs; old savestates are not compatible.

| DS input | Project DeSmuME keyboard | Project melonDS keyboard |
| --- | --- | --- |
| `A` / `B` | `Z` / `X` | `Z` / `X` |
| `X` / `Y` | `A` / `S` | `A` / `S` |
| D-pad | Arrow keys | Arrow keys |
| `L` / `R` | `Q` / `W` | `Q` / `W` |
| `Select` / `Start` | Space / Enter | Space / Enter |

Press `Z+X` in either emulator to activate the DS title-screen `A+B`
shortcut. On the save list, press **keyboard Z alone** to select a slot
in this DeSmuME configuration: keyboard A is DS X, not DS A. After the title,
`Z+X` is not a selection shortcut. Two keyboard keys pressed a frame apart
can be seen as separate inputs, so use Z alone for confirmation.

The title shortcut plays the slide success cue (0x3B). A physical slide also
plays two contact cues (0x3A) while the image is held, before the success
cue; A+B does not simulate that contact phase. The original slide still works.

During minigames, A/B/X/Y and the D-pad follow the original Skelux Touchless
input handler. They are not interchangeable with the menu commands: B backs
out in menus but keeps its native Touchless action during a game. The earlier
patch that synthesized a center tap on A/B and the same rightward flick on
both X/Y has been removed from gameplay. The new-save introduction keeps
button-generated inputs until Game Select appears; result screens also use
menu-style input, so A/B work there. The game's original Touchless behavior
still needs score-level testing for each required action.

When the game displays an ordinary white introductory text panel, `A` advances
it with the same text sound as a physical tap. As soon as interactive practice
starts, `A` returns to the original Touchless action. `Select` activates a
visible Skip button; it is not needed to advance ordinary text. The touch lock
also blocks physical taps on the introductory text while buttons keep working.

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

Use Up/Down to choose one of the three save slots; the cursor stops at either
end, and Left/Right do not change slots. In the name grid, Left/Right move
within a three-item row and Up/Down move between its five rows. The cursor
does not wrap. Confirmation starts on No: press Left for Yes or Right for No.
`A` selects, `B` cancels, and `A+B` does nothing outside the title. Save slots
and grid items have a visible focus and an audible movement cue. Some native
confirmation buttons do not visibly change when focused; their movement cue
and `A` still work. The original touch controls remain available.

On an occupied slot, `A` opens Start, Change Label, Erase and Back. From Start,
Down goes to Change Label and Right to Erase. From Change Label, Right goes to
Erase and Up returns to Start. From Erase, Left goes to Change Label, Up to
Start and Down to Back; Up from Back returns to Erase. Other directions are
silent at the edge. `A` activates the focused option and `B` returns to the
slots. Erase confirmation defaults to No; press Left for Yes, then `A` to
erase, or `B` to cancel. Touch still works.

Some raw saves are 512 KiB files with a 64-Kbit (8 KiB) save followed by
zero padding. DeSmuME may detect these as 4-Mbit saves and show empty slots.
`tools/prepare_64k_save.py` produces a separate 8-KiB copy after verifying
the entire discarded area is zero. Keep the original; import the prepared
copy into an emulator using 64-Kbit save memory. Do not overwrite an existing
emulator save without making a backup. Loading this prepared save in the
DeSmuME Python backend was verified; other emulator import flows were not.
In the Windows DeSmuME GUI, open the current ROM above, use
**File > Import Backup Memory** with `save/Rhythm Heaven Touchless 64Kbit.sav`,
then reset the game. The original `save/Rhythm Heaven Touchless.sav` is the
512-KiB padded source and should be left unchanged. DeSmuME keeps its own
per-ROM `.dsv` file under `C:/Dsmume/Battery`; preserve an existing `.dsv`
before importing a different save. If the GUI asks for a save type, choose
64 Kbit (8 KiB). GUI import has not been independently replayed here.

## Game Select

Up/Down move through the five games in a column; Left/Right move between
columns that are actually visible. Crossing a page scrolls automatically,
without stopping on the touchscreen slider. Left from the leftmost game
column reaches the four extras; move through those with Up/Down and Right
to return to the games. No direction wraps. A visible locked game is still
selectable: its cursor cue is pitched down, and `A` plays the unavailable cue
without starting it. Games use the original game-touch cue (0x35) on D-pad
navigation; physical touch still uses its original 0x35/0x36 sequence.
The game description can open automatically after selecting a save. Pressing
a direction closes it and makes that move in the same press; `B` closes it
without moving, while `A` confirms it. A move blocked by the grid boundary
closes the description without playing a game cursor cue.
The four extras on the far left and ordinary submenus use the save/pause
cursor cue (0x29); the game lists inside Medal Corner use 0x35. Airboarder
is a separate stage outside the 50-tile Game Select grid, so this navigation
cue does not apply to it. The audible balance of the brief 0x35 cue over
Game Select music still needs a player listening check.

`A` on a playable game opens its description with a confirmation sound;
another `A` confirms OK and `B` closes it. Touch selection remains available
when unlocked.

On a completed save, the four side entries (Cafe, Medal Corner, Guitar
Lessons, and Battle of the Bands) open with `A`. Guitar Lessons can take
several seconds to render after selection. The original touch entry for
Medal Corner was checked independently.

The game cursor sound rises by one semitone only on a game with a currently
active Perfect challenge. Inactive campaigns, unrelated games and extras do
not get that pitch change. The offset is relative to the game's original
cursor pitch; selecting a game does not reuse it. This was checked with a
RAM-simulated Perfect and a naturally active Perfect on a cold-imported
profile in muted DeSmuME. Hearing still needs a separate check.

## Pause

While a minigame is paused, use Left/Right to move between Continue and Quit.
Up/Down and directions past either end have no effect.
The selected button visibly darkens and moving plays the same cursor cue
as save-slot navigation (0x29), not the Game Select game cue (0x35). `A`
activates the selected choice; `B` resumes the game even if Quit was selected.
The original touchscreen buttons still work when touch is unlocked. Closing
and reopening pause starts with Continue selected again.

## Touchscreen lock

Press both shoulder buttons to lock and again to unlock. Both transitions
use UI cue `0x23`; locking raises its pitch by one semitone, while unlocking
keeps its original pitch. There is not yet an on-screen lock/unlock message.
Sound playback and actual touch suppression were checked in a muted emulator;
the audible timbre and physical DS hardware remain untested.
