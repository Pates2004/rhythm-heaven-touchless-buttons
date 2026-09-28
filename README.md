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
