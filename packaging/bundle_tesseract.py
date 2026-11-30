"""Make a self-contained copy of Tesseract for the macOS app: build/vendor/tesseract/{tesseract, lib/, tessdata/}.

Homebrew's tesseract loads its libraries (libtesseract, leptonica, image codecs...) from /usr/local or
/opt/homebrew, which other Macs don't have. This copies the binary and every non-system library it needs,
rewrites their links to point next to the binary (@executable_path/lib), and re-signs them ad hoc, which
macOS requires after a binary is modified.

Run before PyInstaller:  .venv/bin/python packaging/bundle_tesseract.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "vendor" / "tesseract"
SYSTEM = ("/usr/lib/", "/System/")


def native_tesseract() -> str | None:
    """The Tesseract built for this Mac's processor. Apple Silicon Macs often have two Homebrews: the native
    one in /opt/homebrew and an Intel one in /usr/local; bundling the Intel build makes macOS warn about
    Intel-only software every time the app reads text."""
    import platform

    preferred = "/opt/homebrew/bin/tesseract" if platform.machine() == "arm64" else "/usr/local/bin/tesseract"
    return preferred if Path(preferred).exists() else shutil.which("tesseract")


def deps(binary: Path) -> list[str]:
    out = subprocess.run(["otool", "-L", str(binary)], check=True, capture_output=True, text=True).stdout
    names = [line.strip().split(" (")[0] for line in out.splitlines()[1:]]
    return [n for n in names if n and not n.startswith(SYSTEM)]


def resolve(name: str, loader: Path) -> Path:
    if name.startswith("@loader_path/"):
        return (loader.parent / name.removeprefix("@loader_path/")).resolve()
    if name.startswith("@rpath/"):
        for base in (loader.parent, Path("/usr/local/lib"), Path("/opt/homebrew/lib")):
            candidate = base / name.removeprefix("@rpath/")
            if candidate.exists():
                return candidate.resolve()
    return Path(name).resolve()


def main() -> None:
    if sys.platform != "darwin":
        sys.exit("macOS only")
    exe = native_tesseract()
    if not exe:
        sys.exit("tesseract not found: brew install tesseract")
    exe = Path(exe).resolve()
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "lib").mkdir(parents=True)
    (OUT / "tessdata").mkdir()

    target_exe = OUT / "tesseract"
    shutil.copy2(exe, target_exe)
    shutil.copy2(exe.parent.parent / "share" / "tessdata" / "eng.traineddata", OUT / "tessdata")

    # Walk the dependency tree: every non-system library goes into lib/.
    copied: dict[str, Path] = {}          # library file name -> copy
    queue = [(exe, target_exe)]
    links: list[tuple[Path, str, str]] = []   # (file to patch, old reference, library file name)
    while queue:
        source, copy = queue.pop()
        for ref in deps(source):
            real = resolve(ref, source)
            name = real.name
            links.append((copy, ref, name))
            if name not in copied:
                dest = OUT / "lib" / name
                shutil.copy2(real, dest)
                dest.chmod(0o755)
                copied[name] = dest
                queue.append((real, dest))

    for path, ref, name in links:
        subprocess.run(["install_name_tool", "-change", ref, f"@executable_path/lib/{name}", str(path)],
                       check=True, capture_output=True)
    for name, dest in copied.items():
        subprocess.run(["install_name_tool", "-id", f"@executable_path/lib/{name}", str(dest)],
                       check=True, capture_output=True)
    for path in [target_exe, *copied.values()]:
        subprocess.run(["codesign", "--force", "--sign", "-", str(path)], check=True, capture_output=True)

    left = [d for p in [target_exe, *copied.values()] for d in deps(p) if not d.startswith("@executable_path")]
    if left:
        sys.exit(f"still linked outside the bundle: {left}")
    print(f"bundled tesseract with {len(copied)} libraries into {OUT}")


if __name__ == "__main__":
    main()
