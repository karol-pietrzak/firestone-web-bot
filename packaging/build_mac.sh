#!/bin/sh
# Build "Firestone Bot.app" and a disk image to share it:  sh packaging/build_mac.sh
# Needs: the project's .venv (requirements + pywebview + pyinstaller) and Homebrew's tesseract.
set -e
cd "$(dirname "$0")/.."
if pgrep -f "Firestone Bot.app/Contents/MacOS" >/dev/null; then
  echo "Quit Firestone Bot first: the build replaces dist/Firestone Bot.app." >&2; exit 1
fi
# Finder may drop a .DS_Store into dist while it is being emptied ("Directory not empty"): try again.
for _ in 1 2 3; do rm -rf dist build/firestone_bot 2>/dev/null && break; sleep 1; done
rm -rf dist build/firestone_bot
.venv/bin/pyinstaller packaging/firestone_bot.spec --noconfirm --distpath dist --workpath build
rm -rf dist/dmg && mkdir -p dist/dmg && cp -R "dist/Firestone Bot.app" dist/dmg/ && ln -s /Applications dist/dmg/Applications
hdiutil create -volname "Firestone Bot" -srcfolder dist/dmg -ov -format UDZO dist/FirestoneBot-mac.dmg
echo "Built dist/Firestone Bot.app and dist/FirestoneBot-mac.dmg"
