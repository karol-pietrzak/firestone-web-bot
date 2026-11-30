#!/bin/sh
# Build "Firestone Bot.app" and a disk image to share it:  sh packaging/build_mac.sh
# Needs: the project's .venv (requirements + pywebview + pyinstaller) and Homebrew's tesseract.
set -e
cd "$(dirname "$0")/.."
rm -rf dist build/firestone_bot
.venv/bin/pyinstaller packaging/firestone_bot.spec --noconfirm --distpath dist --workpath build
rm -rf dist/dmg && mkdir -p dist/dmg && cp -R "dist/Firestone Bot.app" dist/dmg/ && ln -s /Applications dist/dmg/Applications
hdiutil create -volname "Firestone Bot" -srcfolder dist/dmg -ov -format UDZO dist/FirestoneBot-mac.dmg
echo "Built dist/Firestone Bot.app and dist/FirestoneBot-mac.dmg"
