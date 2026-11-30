# PyInstaller recipe for the desktop app.   Build:  .venv/bin/pyinstaller packaging/firestone_bot.spec --noconfirm
# Output: dist/Firestone Bot.app (macOS) or dist/Firestone Bot/ (Windows).
import shutil
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
APP = "Firestone Bot"

datas = [
    (str(ROOT / "firebot_web/vision/templates"), "firebot_web/vision/templates"),
    (str(ROOT / "firebot_web/ui/page.html"), "firebot_web/ui"),
]
binaries = []

# Tesseract OCR travels inside the app, so users don't install it. On macOS packaging/bundle_tesseract.py
# prepares a relocatable copy (binary + its libraries + English data) that is copied in as-is.
vendor = ROOT / "build" / "vendor" / "tesseract"
if sys.platform == "darwin":
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "packaging" / "bundle_tesseract.py")], check=True)
    datas.append((str(vendor), "tesseract"))

a = Analysis(
    [str(ROOT / "packaging/launch.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["firebot_web.app"],
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP, console=False)
coll = COLLECT(exe, a.binaries, a.datas, name=APP)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{APP}.app", bundle_identifier="io.github.firestone-web-bot",
                 info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0",
                             "CFBundleShortVersionString": "0.1.0"})
