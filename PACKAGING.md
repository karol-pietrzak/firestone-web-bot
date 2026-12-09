# Plan: a download-and-run bundle for non-technical users

Goal: someone downloads one file, double-clicks it, logs in to Armor Games once, and the bot runs. No
Python, no terminal, no config files.

## What a user has to have today, and what replaces it

| Needed today | In the bundle |
|---|---|
| Python 3.13 + `pip install -r requirements.txt` | Embedded by PyInstaller (one folder app per OS) |
| Playwright's driver | Bundled with the Python package (no browser download: the bot uses the user's own Chrome) |
| Tesseract OCR (`brew install tesseract`) | **Step 1:** ship the `tesseract` binary + `eng.traineddata` inside the app (Apache-2.0). **Step 2:** replace it with a small built-in digit reader (the timers only use `0-9 : d`, one font) — removes ~30 MB and a native dependency |
| Google Chrome installed | Still required; detect it per OS (macOS `/Applications/…`, Windows `Program Files` / `LocalAppData`), fall back to Microsoft Edge on Windows (same engine). Show a clear "Install Chrome" message if neither exists |
| Editing `config.yaml` (game URL, window size) | Defaults baked in; everything else on the settings page |
| Terminal commands (`start_chrome.py`, `python -m firebot_web`) | One app: double-click → settings page opens → buttons |

## Code changes needed first

1. **Per-user data folder.** Config, logs, screenshots, schedule and the Chrome profile live next to the code
   today (`ROOT`). An installed app can't write there. Move them to
   `~/Library/Application Support/FirestoneBot` (macOS) / `%APPDATA%\FirestoneBot` (Windows); keep templates
   inside the bundle (`sys._MEIPASS`).
2. **First-run flow on the settings page.** A "Setup" card: (1) *Open the game* — starts Chrome with the
   bot's profile; (2) *Log in and start the game, then press Continue*; (3) *Start bot*. Today these are
   separate scripts.
3. **Start/stop from the page**, and a **tray / menu-bar icon** (pystray) with *Open settings*, *Pause*,
   *Quit*, so closing the browser tab doesn't feel like "the bot is gone".
4. **Windows support.** Keep-awake via `SetThreadExecutionState` instead of `caffeinate`; Chrome/Edge paths;
   test DPI scaling (the code already normalises to 1280×720 and takes screenshots in CSS pixels).
5. **Update check.** On start, compare the version with the latest GitHub Release and show "A new version is
   available" on the page. Game art changes break templates, so updates will matter.
6. **Friendly errors.** Every failure the user can fix ("Chrome is not installed", "You are not logged in",
   "The game window is too small") shown on the page, not as a traceback.

## Building

- **macOS:** `sh packaging/build_mac.sh` → `dist/Firestone Bot.app` and `dist/FirestoneBot-mac.dmg`.
- **Windows:** pushing a `v*` tag runs `.github/workflows/build.yml` on GitHub's Windows machines (tests,
  Tesseract bundled, a `--self-test` of the built app) and attaches `FirestoneBot-windows.zip` to the release.
  On a Windows PC: `powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1` does the same.

Original plan:

- **Tool:** PyInstaller, `--onedir` (starts faster and is less flagged by antivirus than `--onefile`).
- **Where:** GitHub Actions, one job per target, triggered by a version tag:
  - `macos-14` (Apple Silicon) and `macos-13` (Intel), or one `universal2` build;
  - `windows-latest`.
- **Output:**
  - macOS: `Firestone Bot.app` inside a `.dmg` with a drag-to-Applications background.
  - Windows: an installer made with Inno Setup (`FirestoneBotSetup.exe`, Start-menu shortcut, uninstaller);
    also a portable `.zip`.
- **Size:** roughly 120–200 MB per platform (Python, OpenCV, Playwright driver, Tesseract), smaller after the
  built-in digit reader.
- Attach the files to a GitHub Release; the README links to "Download for Mac / Windows".

## Signing (the part that decides whether non-technical users can open it at all)

- **macOS:** unsigned apps are blocked by Gatekeeper ("can't be opened because Apple cannot check it").
  Options: an Apple Developer ID ($99/year) + notarisation in the CI job (best), or ship unsigned with a
  "right-click → Open" instruction (works, but scares people).
- **Windows:** unsigned installers show a SmartScreen warning ("Windows protected your PC" → More info → Run
  anyway). A code-signing certificate removes it over time; an OV/EV certificate costs roughly $100–400/year.
- Recommendation: start unsigned with clear screenshots in the README, sign once there are users.

## Order of work

1. Data folder + first-run flow + start/stop on the page (needed regardless of packaging).
2. PyInstaller spec for macOS, build locally, test on a clean Mac user account.
3. Windows port (keep-awake, Chrome/Edge path) and Windows build in CI.
4. Release workflow (tag → builds → GitHub Release), update check.
5. Built-in digit reader to drop Tesseract.
6. Signing/notarisation when it's worth the cost.

## Risks

- **The game changes its art** → screen anchors stop matching. Mitigation: the bot already saves a screenshot
  when it's lost; add a "Report a problem" button that zips the latest screenshots + log (no tokens: the
  WebSocket log is excluded) for a GitHub issue.
- **Armor Games page layout changes** → the canvas finder looks for the largest canvas in any frame, which is
  fairly robust; the window-size check reports a clear error.
- **Antivirus false positives** on PyInstaller builds (mostly `--onefile`, mostly Windows): use `--onedir`,
  sign when possible.
