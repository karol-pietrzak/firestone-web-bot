# Firestone Web Bot

Automates the routine parts of **Firestone Idle RPG** played in the browser on Armor Games: map missions,
daily rewards, research, guardian training, and more. It runs in a Chrome window of its own, which can stay
behind your other windows (or with the screen off), and has a settings page in your browser.

> **Unofficial and at your own risk.** This project is not affiliated with Holyday Studios or Armor Games.
> Automating a game may be against its terms of service and could get an account restricted. The bot never
> spends gems or real money (it only presses the game's green "free" buttons and a few known free buttons),
> but you are responsible for how you use it.

## What it does

| Task | What happens |
|---|---|
| Map missions | Collects finished missions; starts new ones longest-first (or shortest-first) while squads are idle |
| Daily rewards | Free mystery box and daily check-in |
| Engineer tools | Claims the tools when ready |
| Warfront loot | Claims the campaign loot when ready |
| Guardian training | Trains the chosen guardian with the free Train button |
| Guild expeditions | Claims and starts expeditions |
| Free pickaxes | Claims them once at least N have built up |
| Firestone research | Claims finished research and starts new talents (top-to-bottom) |
| Alchemist | Starts experiments with the resources you choose, only when you can afford them |
| Oracle rituals | Claims and starts rituals |
| Auto upgrade / Auto skill | Between tasks: upgrades heroes and presses skills (off by default) |

Each task waits for its own in-game timer, so the bot is idle most of the time. The full behaviour is
specified in [RULES.md](RULES.md). Not automated yet: the Oracle's gift, the Scarab shop token, choosing
research talents by priority, and the start screen after the game reloads.

## The app (macOS)

Open `FirestoneBot-mac.dmg`, drag **Firestone Bot** to Applications, and open it. The first time, macOS
may say the app can't be checked: right-click it → **Open** → **Open** (it isn't signed with a paid Apple
certificate yet). Then, in the app window:

1. Press **Open game**. Chrome opens on the game; log in on Armor Games and start the game.
2. The app connects by itself and shows **Playing**. Put the Chrome window anywhere (it can be behind other
   windows). Change tasks and options in the app; closing the app stops the bot (Chrome keeps running).

You need Google Chrome installed. Settings and logs are kept in `~/Library/Application Support/FirestoneBot`.

Build it yourself with `sh packaging/build_mac.sh` (needs the setup below plus `brew install tesseract`).

## Setup from source (macOS, for now)

You need Google Chrome, Python 3.11+, and Tesseract (`brew install tesseract`).

```sh
git clone <this repo> && cd firestone-web-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

1. **Open the game once and log in:** `.venv/bin/python tools/start_chrome.py`. This opens *your* Chrome with
   a separate profile (`.chrome-profile/`), with nothing automated attached, so the Armor Games login and
   captcha work normally. Start the game. Chrome can stay open from now on.
2. **Start the bot:** `.venv/bin/python -m firebot_web.app` opens the app window, or
   `.venv/bin/python -m firebot_web` runs it with the settings page in your browser at
   <http://127.0.0.1:8787/>. Settings are created in `config.yaml` on first start.

The bot keeps the Mac awake while it runs (the display may still turn off). A closed laptop lid still sleeps
the Mac. A packaged one-click app is planned: see [PACKAGING.md](PACKAGING.md).

## How it works

- **Seeing:** screenshots of the game canvas, taken through Chrome's DevTools protocol (works when the window
  is covered). Screens are recognised by small reference images (`firebot_web/vision/templates`), timers are
  read with OCR, buttons are judged by colour (green = free action, grey = not ready).
- **Acting:** synthetic mouse events sent into the page; your real mouse is never moved.
- **Listening:** the game's WebSocket messages are read (never sent) to confirm actions and are logged to
  `logs/` for development. Those logs contain your session token: never share them.
- **Scheduling:** one task at a time, earliest due first; after each task the bot closes windows until it is
  back on the main screen. When something unexpected is on screen it saves a screenshot to `logs/shots/`.

## Development

```sh
.venv/bin/python -m pytest -q tests                 # tests on real game screenshots (no browser needed)
.venv/bin/python -m firebot_web map_missions        # run one task once, now
.venv/bin/python tools/drive.py home click 1238 115 shot town   # drive the game by hand, save a screenshot
.venv/bin/python tools/make_templates.py            # rebuild reference images from spike_out/drive/*.png
```

Layout: `firebot_web/browser` (Chrome + canvas), `net` (WebSocket listener), `vision` (screen reading),
`game.py` (navigation and recovery), `tasks/` (one class per feature), `scheduler.py`, `settings.py` +
`ui/` (settings page).

## Credits

The task rules were derived from the behaviour of the MIT-licensed
[firestone-bot](https://github.com/Myxoceph/firestone-bot) MelonLoader mod for the desktop game (© danilogmoura).
No code was copied; this is an independent implementation for the browser version.

## License

MIT — see [LICENSE](LICENSE).

## Stopping

Press **Ctrl+C** in the terminal that runs the bot, or **Pause** on the settings page. Chrome and the game keep
running either way. Only one copy of the bot can run at a time.
