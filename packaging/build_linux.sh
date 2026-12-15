#!/usr/bin/env bash
# Build the Linux standalone artifacts: onefile binary, .deb, AppImage.
# Requires: Python 3.10+ with Tkinter, internet (PyPI), ar/tar/xz.
# Run from the packaging/ directory.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"
VERSION="1.6.0"
GAME="$ROOT/chess_upgrader.py"
ICON="$PWD/chess-upgrader.png"
ICO="$PWD/chess-upgrader.ico"
SKIN="${CHESSCOM_SKIN:-$HOME/.local/share/chess_upgrader/skins/chesscom_neo}"
DIST="$PWD/dist"
BUILD="$PWD/build"

[ -f "$GAME" ] || { echo "Missing $GAME"; exit 1; }
[ -f "$ICON" ] || { echo "Missing $ICON"; exit 1; }
[ -d "$SKIN" ] || { echo "Missing bundled skin: $SKIN"; exit 1; }

mkdir -p "$DIST" "$BUILD"
if [ ! -x "$BUILD/venv/bin/python" ]; then
    python3 -m venv "$BUILD/venv"
fi
# shellcheck disable=SC1091
. "$BUILD/venv/bin/activate"
python -m pip install --upgrade pip pyinstaller pillow paho-mqtt cryptography

EXTRA_DATA=()
if [ -d "$ROOT/park_skins" ]; then
    EXTRA_DATA+=(--add-data "$ROOT/park_skins:park_skins")
fi

python -m PyInstaller \
    --onefile --windowed --clean --noconfirm \
    --name chess-upgrader \
    --distpath "$DIST" \
    --workpath "$BUILD/pyi" \
    --specpath "$BUILD" \
    --icon "$ICON" \
    --add-data "$SKIN:chesscom_neo" \
    --add-data "$ICON:." \
    --hidden-import PIL._tkinter_finder \
    --hidden-import paho.mqtt.client \
    --hidden-import cryptography.hazmat.primitives.ciphers.aead \
    --hidden-import cryptography.hazmat.primitives.asymmetric.ed25519 \
    "${EXTRA_DATA[@]}" \
    "$GAME"

RAW="$DIST/chess-upgrader"
cp "$RAW" "$DIST/chess-upgrader-$VERSION-linux-x86_64"

# ---------------- .deb ----------------
DEBROOT="$BUILD/deb/root"
rm -rf "$BUILD/deb"
mkdir -p "$DEBROOT/opt/chess-upgrader" \
         "$DEBROOT/usr/bin" \
         "$DEBROOT/usr/share/applications" \
         "$DEBROOT/usr/share/icons/hicolor/256x256/apps" \
         "$DEBROOT/usr/share/icons/hicolor/512x512/apps" \
         "$DEBROOT/usr/share/doc/chess-upgrader" \
         "$BUILD/deb/control"
cp "$RAW" "$DEBROOT/opt/chess-upgrader/chess-upgrader"
chmod 755 "$DEBROOT/opt/chess-upgrader/chess-upgrader"
ln -s /opt/chess-upgrader/chess-upgrader "$DEBROOT/usr/bin/chess-upgrader"
cp "$ICON" "$DEBROOT/usr/share/icons/hicolor/512x512/apps/chess-upgrader.png"
python - "$ICON" "$DEBROOT/usr/share/icons/hicolor/256x256/apps/chess-upgrader.png" <<'PY'
import sys
from PIL import Image
Image.open(sys.argv[1]).resize((256, 256), Image.LANCZOS).save(sys.argv[2])
PY
cp "$PWD/chess-upgrader.desktop" "$DEBROOT/usr/share/applications/chess-upgrader.desktop"
cp "$PWD/README_STANDALONE.txt" "$DEBROOT/usr/share/doc/chess-upgrader/README_STANDALONE.txt"
chmod 644 "$DEBROOT/usr/share/applications/chess-upgrader.desktop" \
          "$DEBROOT/usr/share/icons/hicolor/256x256/apps/chess-upgrader.png" \
          "$DEBROOT/usr/share/icons/hicolor/512x512/apps/chess-upgrader.png" \
          "$DEBROOT/usr/share/doc/chess-upgrader/README_STANDALONE.txt"
SIZE=$(du -sk "$DEBROOT" | awk '{print $1}')
cat > "$BUILD/deb/control/control" <<EOF
Package: chess-upgrader
Version: $VERSION
Section: games
Priority: optional
Architecture: amd64
Maintainer: Chess Upgrader <noreply@localhost>
Installed-Size: $SIZE
Depends: libc6, libx11-6, libxft2, libxrender1, libxext6, libxss1, libfontconfig1, zlib1g
Description: Chess: Upgrader Edition
 A standalone chess game with an item-upgrader roulette and custom
 piece skins. Includes the Chess.com Neo skin, Python, Tkinter and
 Pillow; no Python installation or internet connection is required.
EOF
chmod 644 "$BUILD/deb/control/control"
( cd "$BUILD/deb/control" && tar --owner=0 --group=0 --numeric-owner -cJf "$BUILD/deb/control.tar.xz" . )
( cd "$DEBROOT" && tar --owner=0 --group=0 --numeric-owner -cJf "$BUILD/deb/data.tar.xz" . )
printf '2.0\n' > "$BUILD/deb/debian-binary"
( cd "$BUILD/deb" && ar rD "chess-upgrader_${VERSION}_amd64.deb" \
    debian-binary control.tar.xz data.tar.xz )
cp "$BUILD/deb/chess-upgrader_${VERSION}_amd64.deb" "$DIST/"

# ---------------- AppImage ----------------
if [ ! -x "$BUILD/appimagetool" ]; then
    curl -L --fail --max-time 120 \
        -o "$BUILD/appimagetool" \
        "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$BUILD/appimagetool"
fi
APPDIR="$BUILD/ChessUpgrader.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" \
         "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
         "$APPDIR/usr/share/icons/hicolor/512x512/apps"
cp "$RAW" "$APPDIR/usr/bin/chess-upgrader"
chmod 755 "$APPDIR/usr/bin/chess-upgrader"
cp "$ICON" "$APPDIR/chess-upgrader.png"
cp "$ICON" "$APPDIR/usr/share/icons/hicolor/512x512/apps/chess-upgrader.png"
python - "$ICON" "$APPDIR/usr/share/icons/hicolor/256x256/apps/chess-upgrader.png" <<'PY'
import sys
from PIL import Image
Image.open(sys.argv[1]).resize((256, 256), Image.LANCZOS).save(sys.argv[2])
PY
cp "$PWD/chess-upgrader.desktop" "$APPDIR/chess-upgrader.desktop"
cp "$PWD/chess-upgrader.desktop" "$APPDIR/usr/share/applications/chess-upgrader.desktop"
cp "$PWD/AppRun" "$APPDIR/AppRun"
chmod 755 "$APPDIR/AppRun"
ln -sf chess-upgrader.png "$APPDIR/.DirIcon"
ARCH=x86_64 "$BUILD/appimagetool" --appimage-extract-and-run --no-appstream \
    "$APPDIR" "$DIST/Chess-Upgrader-${VERSION}-x86_64.AppImage"

cd "$DIST"
sha256sum chess-upgrader_"${VERSION}"_amd64.deb \
          Chess-Upgrader-"${VERSION}"-x86_64.AppImage \
          chess-upgrader-"${VERSION}"-linux-x86_64 \
          > SHA256SUMS-linux.txt
echo "Linux artifacts in $DIST"
ls -lh "$DIST"
