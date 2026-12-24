# Rhythm Heaven Touchless Buttons

A Nintendo DS button-control mod built on [Skelux's Rhythm Heaven Touchless](https://www.youtube.com/watch?v=7RG2ntq1eZ4).
It adds D-pad and button navigation to the title, saves, Game Select, Extras,
dialogues, pause and results. The original Touchless minigame controls remain
the basis for play. Physical touch is still available and can be locked with
L+R.

[Player manual: setup, controls, Extras, saves and troubleshooting](MANUAL.md)

## Apply the UPS patch

Download the `.ups` from [v1.0.1](https://github.com/Pates2004/rhythm-heaven-touchless-buttons-source/releases/tag/v1.0.1).
Use your own **clean, unmodified US Rhythm Heaven DS ROM**. Do not apply
Touchless first. The patch already includes the changes needed for button play.

1. Check that the input SHA-1 is `1a941fb6d518a0f74ade8a119bf632851c3d800a`
   and its CRC32 is `13C65089`.
2. In NUPS, choose **Apply an UPS patch to a file**, select a working copy
   of the clean ROM, then the UPS file. Keep checksum validation enabled.
   NUPS changes the selected file in place, so keep the original separate.
3. Load the patched file from a cold boot. The expected output SHA-256 is
   `db5ba69d92a8d9efa312ec0e907848c857184f44d439b9e260c6bea0ca9c9935`.

The UPS and the source build below produce the same game-only ROM. Do not
apply the patch to an old Buttons build, an existing Touchless ROM, or a
save state. Keep a backup of your battery save before upgrading.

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
`--output` to choose another new path. For v1.0.1, the resulting SHA-256 is
`db5ba69d92a8d9efa312ec0e907848c857184f44d439b9e260c6bea0ca9c9935`.

To check the ROM layout and confirm that the original non-title game assets
are unchanged, run:

```powershell
.\.venv\Scripts\python.exe tools\test_rom_layout.py "out/Rhythm Heaven Touchless Buttons.nds" --touchless "C:\Games\Rhythm Heaven Touchless.nds" --check-pad-hook
```

## Scope and credits

This is the game-only edition. The source archive contains the builder, tests
and documentation. The separate UPS delta requires the matching US game.
Neither includes a complete ROM, emulator, save data or screen-reader scripts.
The builder reads the required original assets and text from your local input.

The [MIT license](LICENSE) applies to this project's own contributions, not
to the base game, its assets or Skelux's original mod. Credit to Skelux for
Touchless, and to Nintendo and the original developers for Rhythm Heaven.
This project is unofficial and not affiliated with Nintendo.
