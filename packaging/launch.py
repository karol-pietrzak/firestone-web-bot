"""Entry point of the packaged app (PyInstaller needs a plain script).

`Firestone Bot --self-test OUT` checks the bundle instead of starting (CI runs it on the built app): it loads
the screen templates, reads a number with the bundled Tesseract and writes the result to OUT.
"""
import sys


def self_test(out: str) -> int:
    lines, ok = [], True
    try:
        import cv2
        import numpy as np

        from firebot_web.version import version
        from firebot_web.vision import vision as v

        lines.append(f"version {version()}")
        lines.append(f"templates {len(list(v.TEMPLATES.glob('*.png')))}")
        img = np.full((60, 260, 3), 255, np.uint8)
        cv2.putText(img, "12345", (10, 45), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
        import pytesseract
        lines.append(f"tesseract {pytesseract.get_tesseract_version()}")
        text = pytesseract.image_to_string(img, config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
        lines.append(f"ocr {text!r}")
        ok = text == "12345"
        import webview  # noqa: F401
        import playwright.sync_api  # noqa: F401
        lines.append("imports ok")
        import certifi                       # HTTPS to GitHub for updates needs its certificates
        from pathlib import Path
        ok = ok and Path(certifi.where()).is_file()
        lines.append(f"certificates {'ok' if Path(certifi.where()).is_file() else 'missing'}")
    except Exception as e:  # report everything, the CI log is the only place to see it
        lines.append(f"error {type(e).__name__}: {e}")
        ok = False
    lines.append("PASS" if ok else "FAIL")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    from firebot_web.app import main

    main()
