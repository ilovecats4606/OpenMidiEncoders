#!/bin/bash
# Builds build/dist/OpenMidiEncoders.app and installer/output/OpenMidiEncoders-<version>-macos-<arch>.dmg
# Needs: python3 with  pip install -r requirements-dev.txt  (PyInstaller), Xcode command line tools (iconutil,
# codesign, hdiutil). Run on the Mac the app is for (Apple Silicon builds arm64, Intel builds x86_64).
set -euo pipefail
# NO_KOFI=1 leaves the Ko-fi link out of Settings → About.
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PY="${PYTHON:-python3}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/openmidiencoders/__init__.py")"
ARCH="$(uname -m)"
echo "OpenMidiEncoders $VERSION ($ARCH)"
mkdir -p "$ROOT/build" "$HERE/../output"
rm -rf "$ROOT/build/OpenMidiEncoders.iconset"
PYTHONPATH="$ROOT/src" "$PY" -m openmidiencoders.gui.icon "$ROOT/build/OpenMidiEncoders.iconset"
iconutil -c icns "$ROOT/build/OpenMidiEncoders.iconset" -o "$ROOT/build/OpenMidiEncoders.icns"
OPTIONS="$ROOT/src/openmidiencoders/build_options.py"
cp "$OPTIONS" "$ROOT/build/build_options.py.kept"
trap 'cp "$ROOT/build/build_options.py.kept" "$OPTIONS"' EXIT
if [ "${NO_KOFI:-}" = "1" ]; then  # leave the Ko-fi link out of Settings → About
    sed -i '' 's/^KOFI = True/KOFI = False/' "$OPTIONS"; echo "without Ko-fi"
fi
"$PY" -m PyInstaller --noconfirm --clean --log-level WARN --distpath "$ROOT/build/dist" \
    --workpath "$ROOT/build/work-macos" "$HERE/OpenMidiEncoders.spec"
APP="$ROOT/build/dist/OpenMidiEncoders.app"
# ad-hoc signature over the whole bundle (no Apple Developer ID: Gatekeeper asks once, see docs/install-macos.md)
codesign --force --deep --sign - "$APP"
DMG="$HERE/../output/OpenMidiEncoders-$VERSION-macos-$ARCH.dmg"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -volname "OpenMidiEncoders $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
rm -rf "$STAGE"
echo "$DMG"
