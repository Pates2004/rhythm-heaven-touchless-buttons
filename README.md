# Rhythm Heaven Touchless Buttons

A Nintendo DS button-control mod built on [Skelux's Rhythm Heaven Touchless](https://www.youtube.com/watch?v=7RG2ntq1eZ4).
It adds D-pad and button navigation to the title, saves, Game Select, Extras,
dialogues, pause and results. The original Touchless minigame controls remain
the basis for play. Physical touch is still available and can be locked with
L+R.

[Player manual: setup, controls, Extras, saves and troubleshooting](MANUAL.md)

## Build

You need Python 3.12 and your own legally obtained **US Rhythm Heaven ROM
already patched with Skelux's original Touchless mod**. The clean Nintendo ROM,
other regions and other Touchless revisions are not accepted by this builder.
The required input is identified by:

| Input checksum | Value |
| --- | --- |
| SHA-1 | `0f48f2560f48aa0b341325b6a723fbb9455b183b` |
| SHA-256 | `68a5813f9b7d1276e539cba2ec2542da76a19a7488d77e022078f34c872fe531` |

Download and extract the source archive or clone the repository. In that
directory, on Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\build_touchless_buttons.py --touchless "C:\Games\Rhythm Heaven Touchless.nds"
```

On systems with compatible dependency wheels, the equivalent is
`python3.12 -m venv .venv`, followed by `.venv/bin/python` for the two Python
commands. The build was verified with the pinned versions on Windows.

Open `out/Rhythm Heaven Touchless Buttons.nds` in your emulator. The builder
never changes the input and refuses to overwrite an existing output. Use
`--output` to choose another new path. For v1.0.0, the resulting SHA-256 is
`8621f8d90da9207e23ce25eaf7c50aff4cbeee2436c00243dd78b854b9453a4d`.

To check the ROM layout and confirm that the original non-title game assets
are unchanged, run:

```powershell
.\.venv\Scripts\python.exe tools\test_rom_layout.py "out/Rhythm Heaven Touchless Buttons.nds" --touchless "C:\Games\Rhythm Heaven Touchless.nds" --check-pad-hook
```

## Scope and credits

This is the game-only source edition. No ROM, binary patch, game resources,
emulator, saves or screen-reader integration is distributed here. The ROM
builder reads the required original assets and text from your local input.
An ordinary binary delta can include original bytes where the build moves
game data, so the release uses source archives instead.

The [MIT license](LICENSE) applies to this project's own contributions, not
to the base game, its assets or Skelux's original mod. Credit to Skelux for
Touchless, and to Nintendo and the original developers for Rhythm Heaven.
This project is unofficial and not affiliated with Nintendo.
