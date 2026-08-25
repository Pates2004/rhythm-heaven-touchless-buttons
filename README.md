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
