# Firestone Web Bot

Automates the routine parts of **Firestone Idle RPG** played in the browser on Armor Games: map missions,
daily rewards, research, guardian training, and more. It runs in a Chrome window of its own, which can stay
behind your other windows (or with the screen off), and has a settings page in your browser.

<p align="center">
  <img src="docs/screenshots/bot-light.png" alt="The Bot tab: what the bot does now and next, the queue and the activity" width="860">
</p>

**[Download for Mac or Windows](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest)** ·
[What it does](#what-it-does) · [Screenshots](#screenshots) · [Something wrong?](#reporting-a-problem) ·
[Privacy](#privacy) · [Changelog](CHANGELOG.md)

> **Unofficial and at your own risk.** This project is not affiliated with Holyday Studios or Armor Games.
> Automating a game may be against its terms of service and could get an account restricted. The bot never
> spends gems or real money (it only presses the game's green "free" buttons and a few known free buttons),
> but you are responsible for how you use it.

## What it does

| Task | What happens |
|---|---|
| Map missions | Collects finished missions; starts new ones longest-first (or shortest-first) while squads are idle, remembering where each mission's pin is and looking under the bars too |
| Daily rewards | Free mystery box, daily check-in and the Oracle's gift |
| Engineer tools | Claims the tools when ready |
| Warfront loot | Claims the campaign loot when ready |
| War machines: daily missions | After the daily reset (10:00 in Poland) plays the campaign's daily liberation missions and the dungeon (once it is unlocked at 70 stars) and takes their rewards; skipped when the server lists them all done; a lost one is tried again 3 hours later |
| War machines: adjust crews | Puts the heroes on the war machines the crew advice recommends (Squad screen), checked by what the game saves. Off by default: the Analytics tab's **Apply best crews now** does it on request |
| Guardian training | Trains the chosen guardian with the free Train button |
| Guardian: Ankaa early in a run | Below a stage you set (1300) makes Ankaa the active guardian (area attack clears waves), from it on the guardian with the most damage; each new guardian is upgraded to max |
| Guild expeditions | Claims and starts expeditions |
| Free pickaxes | Claims them once at least N have built up |
| Arcane crystal | Every hour hits the guild's arcane crystal with all your pickaxes, 20 per hit |
| Quests | Claims finished daily and weekly quests |
| Battle pass | Claims every reached battle pass reward, golden and free |
| Event prizes | Claims rewards waiting in the mailbox (leaderboard prizes) and finished event challenges |
| Open chests | Opens everything in the bag's Chests tab every hour: gear, jewel and celestial chests, mystery boxes, Oracle's gifts, Pharaoh's vaults; better gear from a gear chest is equipped |
| Firestone research | Claims finished research and keeps both slots busy: scrolls each tree, moves on to the next tree when one has nothing left |
| Alchemist | Starts experiments with the resources you choose, only when you can afford them; uses the free speed-up in an experiment's last minutes |
| Oracle rituals | Claims and starts rituals |
| Temple: new run (prestige) | Empowers the temple once the gold gain the game offers stops growing fast: when the last half hour added less than an average half hour of the run (or at the longest run you allow), never below the gain you set (off by default) |
| Tavern: beer for game tokens | Trades beer for Tavern game tokens whenever there is enough |
| Scarab's game: free Pharaoh's token | Claims the daily free token in the Scarab's game market (never the paid offers) |
| Scarab's game: play the coins | Spins the Scarab's game with the coins you have |
| Chaos rift: free hits | Uses the day's free hits in the guild's Chaos rift |
| Beasts, artifacts and heroes | Reads each beast, ancient artifact and hero you own once (again after a level-up or rarity change): name, rarity, bonuses and what each bonus does, from the game's own tooltips, plus pictures from your screens. Analytics then shows which heroes they boost. New ones the game adds are learnt the same way; Upgrade and Rarity are never pressed |
| Auto upgrade | Between tasks: spends the gold on the hero cards you choose, cheapest first, 100 levels at a time and then milestone by milestone; for the first minutes after an empowerment it uses "Upgrade max". Retries a boss the run is stuck below every few minutes (off by default) |
| Auto skill | Between tasks: presses the hero skills in the order you set (off by default) |

Each task waits for its own in-game timer, so the bot is idle most of the time. It moves around the game
with the game's keyboard shortcuts (T town, M map, L library, G guardians, …) where it can, and clicks
otherwise. If the run's stage hasn't moved for 30 minutes it says so, and reloads the game when that isn't
just a boss that is too strong. The full behaviour is
specified in [RULES.md](RULES.md). Not automated yet: choosing
research talents by priority, and the start screen after the game reloads.

## Screenshots

| | |
|---|---|
| ![Dark mode](docs/screenshots/bot-dark.png) | ![Help tab: getting started and problem reports](docs/screenshots/help.png) |
| **Bot**, in dark mode: the queue can be reordered by dragging | **Help**: getting started, and a privacy-safe problem report |

![Next upgrades: what to enchant next and the next ten enchants in order](docs/screenshots/next-upgrades.png)
**Analytics → Next upgrades**: what to enchant next, in large print, and the next enchants in the order that gains
the most per crystal or dust, each with the item's effect before and after, its cost and running totals that show
how far what you have reaches (the dashed line). Gear and soulstones count progress: party damage (every item is
its own multiplier, so an enchant that doubles an item's effect doubles the damage) and gold, as the damage it buys
(×2 gold pays for about 6 hero levels, worth about +21% damage).

![Next upgrades, Jewels: each war machine's job, crew, crew bonuses and best next jewel enchants](docs/screenshots/next-upgrades-jewels.png)
**Next upgrades → Jewels** is shown by war machine: each machine's job (Thunderclap deals damage, Goliath takes the
hits, the healer heals with its damage), its crew and crew bonuses, which jewels help that job, and its best next
jewel enchants, with "can afford" for each one as the game's green Enchant button shows it.

![War machine crews: the crew now and the best crew for your jewels](docs/screenshots/crews.png)
**Analytics → War machine crews**: the crew each machine has and the one your jewels make best; **Apply best crews
now** puts them on.

![Goal: Titan map missions: gear power now, the enchants and seals that reach 5 billion, with dates](docs/screenshots/goal-titan.png)
**Analytics → Goal: Titan map missions**: the way to 5,000,000,000 gear power, where the game unlocks Titan map
missions: the enchants with the most power per crystal first, milestones with dates at the void crystals you earn,
then which maxed items to seal.

![Goal: next map rank: honor still needed, honor a day, and every rank with its squads, missions and expected date](docs/screenshots/goal-rank.png)
**Analytics → Goal: next map rank**: when your next map rank comes (honor still needed, honor a day, what the rank
brings). The map missions task reads your rank off the map each visit. The table lists every rank known (the
game's Rank List, a walkthrough for later ones, estimates between), with the date each is expected as your squads
grow.

**Analytics → Where your buffs come from**: hero damage, gold, firestones found and firestone effect as the game totals them, with the share from your wrists, relics, rings and soulstones, hero by hero, and the rest (research, beasts, artifacts, guild…) as one part.

![Team: each party hero's level, next milestone, share of party damage and gear](docs/screenshots/team.png)
**Analytics → Team**: levels, the next ×2 milestone, each hero's share of party damage, and every gear piece
with its picture, its enchant level and what the next enchant adds. A round badge and "Legendary seal" mark a
slot that holds the seal: it raises the item by itself at enchant 6 (9 for mythic).

![Heroes to develop: heroes ranked by the beast and artifact bonuses that boost them](docs/screenshots/heroes-to-develop.png)
**Analytics → Heroes to develop**: your heroes ranked by how many of your beast and artifact bonuses boost them
(by specialization, resource, class or attack style), with where each boost comes from. Party heroes are marked.

![Your beasts and artifacts with their bonuses](docs/screenshots/beasts-artifacts.png)
**Analytics → Your beasts and artifacts**: each one's rarity, level and bonuses as the game shows them; bonuses
for some heroes only are in bold, with the heroes they help.

![Levels and stage over the last runs](docs/screenshots/levels.png)
**Analytics → Levels**: the party's levels and the stage, run after run.

![Runs: one row per run](docs/screenshots/runs.png)
**Runs**: how each run went: its length, best stage, speed and firestones gained, and your lasting buffs (columns for damage, gold, firestones found and firestone effect, with what changed since the run before in its details) (hero damage, health, armor, guardian damage, gold, firestones found and more, from the stat summary the game sends each time your best stage passes a multiple of 25).

## The app (macOS and Windows)

Download the latest release from the
[Releases page](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest).

- **macOS:** open `FirestoneBot-mac.dmg`, drag **Firestone Bot** to Applications, and open it. The first
  time, macOS may say the app can't be checked: right-click it → **Open** → **Open** (it isn't signed with
  a paid Apple certificate yet).
- **Windows:** unzip `FirestoneBot-windows.zip` anywhere and run `Firestone Bot\Firestone Bot.exe`. The
  first time, Windows may say "Windows protected your PC": **More info** → **Run anyway** (the app isn't
  signed). Google Chrome or Microsoft Edge is used for the game. The Windows version is new: please
  report anything odd (Help → Make a report).

**Updates:** the app checks GitHub for a new version every 6 hours (one anonymous request; turn it off in
Settings → General). When one is out it says so at the top, with what's new and an **Update now** button: the
app downloads the new version, checks it against GitHub's checksum, puts it in place of the old one and
restarts. Settings, logs and the queue stay. The version you have is shown next to the app's name and under
Help → App version. (On a Mac it works once the app is in Applications or another folder of yours, not run
straight from the disk image.)

**Languages and numbers:** Settings → General → *Language* switches the app to English, Polski, Português,
Español, Deutsch, Українська or tlhIngan Hol (Klingon). Names from the game (heroes, beasts, items) stay as the game
writes them. *Big numbers* shows gold and firestones the way the game does: scientific (3.80e990) or the game's
letters (K, M, B, T, then aa = 1e15, ab = 1e18 …: 3.8mn), following the game's own *Scientific notation* setting
unless you pick one.

Then, in the app window:

1. Press **Open game**. Chrome opens on the game; log in on Armor Games and start the game.
2. The app connects by itself and shows **Playing**. Put the Chrome window anywhere (it can be behind other
   windows). Change tasks and options in the app; closing the app stops the bot (Chrome keeps running).

What the app shows:

- **Bot:** the connection, what the bot is doing now and next, your level and the run's stage (with a note
  when it hasn't moved for 30 min), the queue (drag a task to change when it runs, or onto **Held**), the
  activity (the routine steps only with **every step**), and **Runs**: one row per run, from one empowerment to the next (length, best stage, stages per
  hour, time to stage 1000, longest time on one stage, firestones gained, level, peak gold; click a row for
  what was done in it and what the chests the bot opened held). A line with the same summary goes to the log after every empowerment.
- **Analytics:** your team as cards (level, next ×2 milestone, share of party damage, every gear piece by
  rarity and enchant level, and what its next enchant adds), a chart of the party's levels and the stage this
  run, and each gear change with what it did. It follows the game's own saves while it plays (every few
  seconds) and the enchants, seals and chest items you get, so it stays current without reloading
  (**Refresh data** reloads the game for everything else). Also the upgrade plan, and the best **war machine crews** for your jewels: Thunderclap the strongest,
  Goliath the toughest. It follows the jewels you enchant and the crews you save; when better crews exist,
  the activity log says who to move, and **Apply best crews now** has the bot move them.
- **Settings:** switch each task on or off and tune it.
- **Help:** getting started, and **Make a report** for when something goes wrong.
- **Messages:** the newest messages between the game and its server, live, with a filter and sent/received
  choice; click one to see all of it.

**Pause** and the activity log survive a restart of the app.

You need Google Chrome installed (on Windows, Microsoft Edge works too). Settings and logs are kept in
`~/Library/Application Support/FirestoneBot` (macOS) or `%APPDATA%\FirestoneBot` (Windows).

Build it yourself with `sh packaging/build_mac.sh` (needs the setup below plus `brew install tesseract`), or on
Windows with `packaging\build_windows.ps1`; see [PACKAGING.md](PACKAGING.md).

## Reporting a problem

On the Help tab, **Something wrong? → Make a report** saves a zip in the data folder's `reports/` and shows it
in Finder/Explorer: the bot's log and error screenshots of the last 3 days, the settings, the queue, a summary
per task, the app version, the OS and the app's crash reports. Your home folder's name and e-mail addresses
are removed, and your portrait, name and the chat are blacked out on the screenshots. The game's network logs,
game data and the browser profile are never included. Look it over, then attach it to a GitHub issue
(**Report on GitHub**).

## Privacy

The app collects no personal data and has no analytics or tracking. Everything it keeps (settings, logs,
screenshots, the queue, the bot's Chrome profile with your game login) stays in its data folder on your
computer.

It goes online only for these:

- **The game.** The bot's Chrome window opens Firestone on Armor Games and talks to the game like a browser
  does when you play. That is between you, Armor Games and the game's servers; their own privacy policies apply.
- **Update checks.** Every 6 hours the app asks GitHub's public API for the latest release of this project
  (one anonymous request: no account and nothing about you, apart from what any web request shows, such as
  your IP address). Turn it off in Settings → General → *Check for new versions*. Downloading an update happens
  only when you press **Update now**, from GitHub. [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement)
  applies to those requests.
- **Links you click** (Report on GitHub, Release notes) open in your own browser.

The pictures in Analytics (beasts, artifacts, heroes, gear, bonus icons) are cut from your own game screens while
the bot reads your collection. They are kept in the data folder on your computer and are never uploaded.

A problem report (Help → Make a report) is a zip made on your computer, with your name, portrait, chat and home
folder removed; it is only sent if you attach it to an issue yourself.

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

The bot keeps the computer awake while it runs. The displays may sleep: the Chrome the bot starts (Open game)
keeps drawing the game without them, held to 60 frames a second. If you started that Chrome some other way and
the log says the game isn't drawing, turn on Settings → General → Keep the screen on. A closed laptop lid still sleeps the Mac unless it runs on power with an external display. How the app is packaged: see [PACKAGING.md](PACKAGING.md).

## How it works

- **Seeing:** screenshots of the game canvas, taken through Chrome's DevTools protocol (works when the window
  is covered). Screens are recognised by small reference images (`firebot_web/vision/templates`), timers are
  read with OCR, buttons are judged by colour (green = free action, grey = not ready).
- **Acting:** synthetic mouse events sent into the page; your real mouse is never moved.
- **Listening:** the game's WebSocket messages are read (never sent) to confirm actions, to know your level,
  stage and empowerments, and for the run summaries. They are logged to `logs/ws-<day>.jsonl` (the Messages
  tab) with the session and user ids and the login messages removed. They still hold your game data: don't
  share them publicly.
- **Scheduling:** one task at a time, earliest due first; after each task the bot closes windows until it is
  back on the main screen. When something unexpected is on screen it saves a screenshot to `logs/shots/`.
  A task that fails is retried after 5 minutes, then 10, 20, 40 and at most every hour until it works again.
  While you play, the bot waits until you've left the game alone for 10 minutes ("waiting: you are
  playing"). "Resume now" at the top lets it act anyway until you next stop playing; "Wait while I'm
  playing" in General turns the waiting off. A "NEW HERO!" banner is clicked away.
  When the game asks for a restart ("Restart needed" after empowering), the bot reloads the page itself.
  Screenshots older than 3 days and message logs older than 14 days are deleted.
- **Run summaries:** worked out from the message log after each empowerment and kept in `data/runs.jsonl`;
  earlier runs found in the logs are summarised at startup.

## Development

```sh
.venv/bin/python -m pytest -q tests/test_vision.py  # tests on real game screenshots (no browser needed);
                                                    # one file at a time is quickest
.venv/bin/python -m firebot_web map_missions        # run one task once, now
.venv/bin/python tools/drive.py home click 1238 115 shot town   # drive the game by hand, save a screenshot
.venv/bin/python tools/make_templates.py            # rebuild reference images from spike_out/drive/*.png
```

Layout: `firebot_web/browser` (Chrome + canvas), `net` (WebSocket listener and message log), `vision`
(screen reading), `analytics/` (account report, run summaries), `game.py` (navigation and recovery),
`tasks/` (one class per feature), `scheduler.py`, `settings.py` + `ui/` (settings page).

Translations: `firebot_web/ui/i18n/<code>.json` maps each English text to the language (`{0}`, `{1}` stand for
numbers and names). `tools/i18n_strings.py` lists every English text the app shows; `tests/test_i18n.py` fails when
one has no translation, so add it to each file.

Changes go through a pull request; releases are tagged `vX.Y.Z`.

## Credits

The idea and the first list of routine tasks (map missions, expeditions, research, guardian training, upgrades
and skills, and a few more) were inspired by the MIT-licensed [firestone-bot](https://github.com/Myxoceph/firestone-bot)
MelonLoader mod for the desktop game (© danilogmoura). No code was copied, and everything else was designed and
written for this project: playing the browser version through its own Chrome, reading the screen and the
game's own messages, the queue and scheduling, learning new heroes, beasts and artifacts by itself, the analytics
(next upgrades, war machine crews, goals) and the app for Mac and Windows.

## License

MIT — see [LICENSE](LICENSE).

## Stopping

Press **Ctrl+C** in the terminal that runs the bot, or **Pause** on the settings page. Chrome and the game keep
running either way. Only one copy of the bot can run at a time.
