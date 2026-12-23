# PyInstaller recipe for the desktop app.   Build:  .venv/bin/pyinstaller packaging/firestone_bot.spec --noconfirm
# Output: dist/Firestone Bot.app (macOS) or dist/Firestone Bot/ (Windows).
import shutil
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
APP = "Firestone Bot"

# The version shown in problem reports: the git tag (v0.23.0), or FIREBOT_VERSION when set (CI).
import os
import subprocess
VERSION = os.environ.get("FIREBOT_VERSION") or subprocess.run(
    ["git", "describe", "--tags", "--always", "--dirty"], capture_output=True, text=True, cwd=ROOT).stdout.strip() or "dev"
(ROOT / "firebot_web" / "_version.py").write_text(f'VERSION = "{VERSION}"\n')

datas = [
    (str(ROOT / "firebot_web/vision/templates"), "firebot_web/vision/templates"),
    (str(ROOT / "firebot_web/ui/page.html"), "firebot_web/ui"),
    (str(ROOT / "firebot_web/ui/i18n"), "firebot_web/ui/i18n"),
    (str(ROOT / "firebot_web/data"), "firebot_web/data"),
]
binaries = []

# Tesseract OCR travels inside the app, so users don't install it. On macOS packaging/bundle_tesseract.py
# prepares a relocatable copy (binary + its libraries + English data) that is copied in as-is.
vendor = ROOT / "build" / "vendor" / "tesseract"
if sys.platform == "darwin":
    subprocess.run([sys.executable, str(ROOT / "packaging" / "bundle_tesseract.py")], check=True)
    datas.append((str(vendor), "tesseract"))
elif sys.platform == "win32":
    # Windows: the build (CI) copies an installed Tesseract (tesseract.exe, its DLLs, tessdata/eng) there.
    if not (vendor / "tesseract.exe").exists():
        raise SystemExit(f"Put Tesseract into {vendor} first (see .github/workflows/build.yml)")
    datas.append((str(vendor), "tesseract"))

a = Analysis(
    [str(ROOT / "packaging/launch.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["firebot_web.app", "firebot_web._version", "certifi"],
    excludes=["tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP, console=False)
coll = COLLECT(exe, a.binaries, a.datas, name=APP)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{APP}.app", bundle_identifier="io.github.firestone-web-bot",
                 info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0",
                             "CFBundleShortVersionString": VERSION.lstrip("v").split("-")[0]})
