# Packaging

The game is a single Python file plus Tk, Pillow, paho-mqtt and
cryptography. PyInstaller `--onefile` bundles the interpreter and the
dependencies. The Chess.com Neo skin is added as a data folder so the
first start can copy it into the user's data directory.

## Requirements

- Python 3.10+ with Tkinter.
- `pip install pyinstaller pillow paho-mqtt cryptography`
- Linux: `ar`, `tar`, `xz`, `patchelf` (PyInstaller), `appimagetool` for
  the AppImage (the script downloads it), internet for the first build.
- Windows: python.org Python with Tcl/Tk, PowerShell.
- macOS: build on macOS; PyInstaller cannot cross-compile a `.app` from
  Linux.

## Inputs

- `chess_upgrader.py` — application.
- `packaging/chess-upgrader.png` — window/AppImage icon.
- `packaging/chess-upgrader.ico` — Windows icon.
- `packaging/AppRun`, `chess-upgrader.desktop` — AppImage.
- A `chesscom_neo` folder for bundling. The build scripts look in the
  user's data directory:
  `~/.local/share/chess_upgrader/skins/chesscom_neo` (Linux) or
  `%APPDATA%\chess_upgrader\skins\chesscom_neo` (Windows).
- An optional `park_skins/` folder next to `chess_upgrader.py` with the
  six Chess in the Park sets and the Duolingo set. The build scripts add
  it as data when present. These are third-party assets and are **not**
  committed to the repository; use `park_skins.zip` from a release or
  extract the public activity's preview assets. Without it the build
  still works but those skin cards are absent.

## Linux

```bash
cd packaging
./build_linux.sh
```

Produces, in `packaging/dist/`:

- `chess-upgrader` — onefile binary;
- `chess-upgrader-1.6.0-linux-x86_64` — named copy;
- `chess-upgrader_1.6.0_amd64.deb` — manually assembled package;
- `Chess-Upgrader-1.6.0-x86_64.AppImage`.

The `.deb` installs to `/opt/chess-upgrader`, with a `/usr/bin` symlink,
desktop file and icons. Dependencies are standard X11/font libraries;
Python/Pillow/paho/cryptography are bundled.

## Windows

```powershell
cd packaging
.\build_windows.ps1
```

The script installs PyInstaller/Pillow/paho-mqtt/cryptography with the
current `py` launcher and builds a GUI onefile
`ChessUpgrader-1.6.0-win64.exe` (no console). The bundled skin folder is
taken from `%APPDATA%` or from `packaging/chesscom_neo` if present.

## Checks

Always smoke-test the produced binary with an isolated data directory:

```bash
CHESS_UPGRADER_DATA=/tmp/chess-smoke CHESS_UPGRADER_SMOKE=1 \
  ./chess-upgrader
```

The `CHESS_UPGRADER_SMOKE=1` hook hides the window and exits after about
1.2 seconds. Check that `skins/chesscom_neo` and `sounds/*.wav` were
created. A 1.5+ binary should also show the Duolingo/Park cards in the
skins rail; inspect the PyInstaller archive for `park_skins/` entries. The `.deb` can be checked by extracting `data.tar.xz` and
running the payload; the AppImage with `--appimage-extract-and-run`;
the Windows exe under Wine or on a real Windows VM.

## Publishing

Do **not** commit built binaries to git. Attach them to a GitHub Release
(tag `v1.6.0`) together with `SHA256SUMS.txt` and `docs/STANDALONE.txt`.
GitHub's release asset limit is far above these 26–34 MB files; git
history would only bloat the repository.

## Licences and assets

The Chess.com Neo PNGs are third-party assets and are not part of this
repository. Check Chess.com's terms before publishing a release that
bundles them. The code itself is MIT; see `LICENSE` and `NOTICE`.
