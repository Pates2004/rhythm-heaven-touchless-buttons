# Rhythm Heaven Touchless Buttons

Button-control work for the USA release of Rhythm Heaven Touchless on Nintendo DS.

The project keeps the original Touchless behaviour available while adding controller
input for the title screen, save menus, Game Select, tutorial skipping, Perfect
feedback, and in-game actions.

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
python tools/build_touchless_buttons.py --touchless "Rhythm Heaven Touchless.nds" --output "Rhythm Heaven Touchless Buttons.nds"
```

The builder verifies the known Touchless SHA-1 when applicable and prints the SHA-1
of the generated image. A clean USA ROM can be used only together with a legally
obtained Touchless PPF passed through `--ppf`.

## Controls

See [KEYS_README.md](KEYS_README.md) for the complete control table and emulator
mapping. In short: D-pad navigates menus, A confirms, B backs out, A/B/X/Y perform
Touchless actions, Select skips available tutorials/dialogs, and L+R toggles the
touchscreen lock.

## Verification

The `tools` directory contains the DeSmuME-based input and menu tests used during
development. Test ROMs and savestates are intentionally not included. The tests
cover cold boot, title input, save creation, Game Select navigation, action-button
translation, D-pad fallback, Select skipping, touch locking, and Perfect pitch
feedback.

The current ROM is a work-in-progress validated in muted DeSmuME, not a
hardware-certified final release. From a supplied completed save, the tests
entered all 50 available games, observed A/B tap and X/Y flick events in each,
and separately opened and exited each game's pause with visible D-pad focus.
They also covered new and occupied saves, the title slide and A+B shortcut,
side menus, and an active Perfect cursor cue. Select no longer opens a game
description when pressed on Game Select; Skip still matches touch in Glee
Club and Guitar Lessons. A 30-game layout passed a RAM-only navigation test,
not a natural unlock progression. This does not prove that every
game can be completed with a successful rhythm score on a physical DS.
`tools/test_rhythm_button_completion.py` compares actual Built to Scale
result screens from button, touch, and no-input runs: button and touch flicks
matched, but every tested sequence still ended in Try Again. No button-only
clear has been verified yet. The touchscreen-lock toggle has audio feedback
but no on-screen status message.

## Minigame action audit

Two current-ROM emulator runs sampled all 50 available campaign tiles at two
moments per game. A/B center taps and holds, X/Y rightward flicks, physical
touch drags/rubbing and all four D-pad directions were compared against idle.
The local reports are `Workspace/game_action_audit_all.json`,
`Workspace/game_pad_audit_all.json` and `Workspace/game_action_audit_summary.md`.
They are not distributed with the source-only repository; the scripts in
`tools` reproduce them from a compatible completed-save state.

All 50 games generated full synthetic press/release input cycles for A/B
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
slide, as do constituent segments of Remixes 3, 4 and 10. The current face
buttons have no slide gesture, so those actions cannot be claimed button-
complete. Airboarder is reached outside the 50-tile grid and has not been
gameplay-audited. All 50 campaign games still need note-by-note scoring tests.
