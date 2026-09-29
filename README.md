# Rhythm Heaven Touchless Buttons

Button-control work for the USA release of Rhythm Heaven Touchless on Nintendo DS.

The project keeps the original Touchless minigame input code while adding
controller input for the title screen, save menus, Game Select, tutorial
skipping, Perfect feedback, and result screens.

## Repository policy

This repository is source-only. It does not contain a Nintendo ROM, the Touchless
ROM, a ROM patch, emulator binaries, save files, or savestates. Those files are
ignored by `.gitignore` and must not be committed.

Use only game files that you are legally entitled to use, and check the law in your
country before applying patches or sharing a built image. This repository does not
grant any rights to Nintendo, Rhythm Heaven, or third-party Touchless assets.

## Build

Python 3 and Keystone Engine are required by the builder:

```text
python -m pip install keystone-engine
```

With an existing, legally obtained Touchless ROM:

```text
python tools/build_touchless_buttons.py --touchless "Rhythm Heaven Touchless.nds"
```

The builder verifies the known Touchless SHA-1 when applicable and prints the SHA-1
of the generated image in `installfiles`. A clean USA ROM can be used only together with a legally
obtained Touchless PPF passed through `--ppf`.

Load the image from `installfiles` directly when testing. The bundled DeSmuME
and melonDS recent-file settings point there; an older image under
`C:/Dsmume/Roms` and old savestates do not represent the current build.
An older copy also exists directly under `C:/Dsmume`; open the `installfiles`
ROM by its full path to avoid testing that copy by mistake.

## Controls

See [KEYS_README.md](KEYS_README.md) for the complete control table and emulator
mapping. In short: D-pad navigates menus, A confirms, B backs out, A/B/X/Y perform
Touchless actions, Select skips available tutorials/dialogs, and L+R toggles the
touchscreen lock.
Ordinary in-game text advances with A, while A remains a Touchless action in
interactive practice and gameplay. The lock also covers physical taps on
introductory text.
Game Select uses Up/Down within a five-game column and Left/Right between
visible columns, automatically scrolling past the touchscreen slider. A visible
locked game remains reachable and has its own audible cue; an active Perfect
raises only its target game's cursor cue by one semitone. Menu navigation is
bounded and follows each screen's layout rather than wrapping.
Game tiles use the original Touchless horizontal movement sound for D-pad
navigation. The shorter touch-on-game cue remains exclusive to physical touch;
extras use the same cursor cue as save selection and pause. The Game Select
movement sound differs from the older pause cue, which was too brief to hear
reliably over the Game Select music. In the supplied DeSmuME configuration,
keyboard Z is DS A (confirm) and keyboard A is DS X.

## Verification

The `tools` directory contains the DeSmuME-based input and menu tests used during
development. Test ROMs and savestates are intentionally not included. The tests
cover cold boot, title input, save creation, Game Select navigation, Touchless
input parity, Select skipping, touch locking, and Perfect pitch feedback.

The current ROM is a work in progress validated in muted DeSmuME, not a
hardware-certified final release. Minigames now execute the original Touchless
button and touch event rules, including the original D-pad actions; the
former replacement that made both X and Y perform the same invented flick
is no longer used during gameplay. `tools/test_touchless_gameplay_parity.py`
compares the new ROM and the original Touchless input instructions from the
same game states. Button-only cold boot, new-save onboarding, the title slide,
completed-save menus, Game Select, results, Skip and L+R have separate tests.
The title A+B shortcut plays the original slide success cue once, without the
contact sounds made by holding the image during a physical slide; save
confirmation and cancellation have UI cues, Game Select plays a confirmation
cue when A opens a playable game's description, and L+R uses the same UI cue
at different pitches. Save-menu and Game Select UI cues were verified through
the sound bank and sequence-start path, not merely by logging API calls.
The pause cursor now uses the save-slot cursor cue. A shared sound-call fix
restores the original stack pitch for Game Select touch, game entry, practice
effects, and opening pause. The Perfect cursor and touch-lock cues retain
their deliberate one-semitone offsets. A byte comparison found all 1,762
non-overlay game assets unchanged from Touchless, excluding the three title
graphics edited for the A+B prompt. These checks were performed with muted
audio. A 1,007-frame tutorial replay matched the original Touchless sound
call in sound IDs, pitch calls and sampled DS channel registers; the previous
release fails this comparison on practice B. The new build also passed an
entry, A/B/X/Y input and pause-pitch check across all 50 games. These tests
do not establish a successful scored note or substitute for listening to
the tutorial piano.
On the previous release, 50 game states yielded 550 matching button-input
traces against Touchless. The current release has a fresh Built to Scale
practice-state parity check and an independent 50-game entry/action/pause run.
These checks do not prove successful
rhythm judgments in every game or hardware compatibility. No complete
button-only clear of all games has been verified. The lock has audio feedback
but no on-screen status message.

## Earlier action audit

Before restoring the native handler, two emulator runs sampled all 50
available campaign tiles at two moments per game. A/B center taps and holds,
X/Y rightward flicks, physical
touch drags/rubbing and all four D-pad directions were compared against idle.
The local reports are `Workspace/game_action_audit_all.json`,
`Workspace/game_pad_audit_all.json` and `Workspace/game_action_audit_summary.md`.
They are not distributed with the source-only repository; the scripts in
`tools` reproduce them from a compatible completed-save state.

That superseded build generated full synthetic press/release input cycles for A/B
tap/hold and X/Y flick. There were 108 visible button/touch matches, 38
differences in flick cases, and 19 games with no visible response at the
sampled moments. D-pad had no visible effect at those moments across the 50
games. These observations do not identify every game's required action or
prove a scored hit: some scenes were tutorials or transitions. In Crop
Stomp, a physical rubbing motion changed the character animation where
single and repeated button presses did not; all three tested score runs
(idle, rubbing, repeated X) nevertheless produced the same Try Again result.
Whether the animation is a successful judgment remains unknown.

Rockers 2 provides a narrower positive check: after holding A, pressing R
eight frames later moved the visible note indicator identically to holding
the touchscreen and then pressing R. Select also skipped its tutorial just
like physical touch. The scored bend, the remaining game-specific actions,
bonus games and full clears still need direct validation before this ROM can
be called fully button-playable.

An action-reference matrix now pairs all 50 captured in-game description cards
with the documented controls of their corresponding games. The reproducible
scripts are `tools/capture_game_descriptions.py`,
`tools/fetch_reference_controls.py` and `tools/build_game_action_matrix.py`;
their local diagnostic outputs are in `Workspace`. Action references come from
the individual [Rhythm Heaven Wiki](https://rhythmheaven.fandom.com/wiki/Rhythm_Heaven)
game pages, not from scored emulator runs. Love Lizards and Love Lab require a
slide, as do constituent segments of Remixes 3, 4 and 10. The restored
control path uses the original Touchless mapping, rather than adding a new
slide gesture. Whether those actions can all be completed with buttons still
needs scored tests. Airboarder is reached outside the 50-tile grid and has
not been gameplay-audited. All campaign games still need note-by-note scoring tests.
