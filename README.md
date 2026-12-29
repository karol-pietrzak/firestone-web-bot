# Firestone Web Bot

Automates the routine parts of **Firestone Idle RPG** played in the browser on Armor Games: map missions,
daily rewards, research, guardians, war machines, the temple and more. It plays in a Chrome window of its own,
which can stay behind your other windows (or with the screen off), steps aside while you play, and shows what
your account should upgrade next.

<p align="center">
  <img src="docs/screenshots/bot-light.png" alt="The Bot tab: what the bot does now and next, the queue and the activity" width="860">
</p>

**[Website](https://karol-pietrzak.github.io/firestone-web-bot/)** · **[Download for Mac or Windows](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest)** ·
[Quick start](#quick-start) · [What it does](#what-it-does) · [The app](#the-app) ·
[Screenshots](#screenshots) · [Something wrong?](#reporting-a-problem) · [Privacy](#privacy) ·
[Changelog](CHANGELOG.md)

> **Unofficial and at your own risk.** This project is not affiliated with Holyday Studios or Armor Games.
> Automating a game may be against its terms of service and could get an account restricted. The bot never
> spends gems or real money (it only presses the game's green "free" buttons and a few known free buttons),
> but you are responsible for how you use it.

## Quick start

1. **Download** the latest release from the
   [Releases page](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest). You need Google
   Chrome (on Windows, Microsoft Edge works too).
   - **macOS:** open `FirestoneBot-mac.dmg`, drag **Firestone Bot** to Applications, and open it. The first
     time, macOS may say the app can't be checked: right-click it → **Open** → **Open** (it isn't signed with a
     paid Apple certificate yet).
   - **Windows:** unzip `FirestoneBot-windows.zip` anywhere and run `Firestone Bot\Firestone Bot.exe`. The
     first time, Windows may say "Windows protected your PC": **More info** → **Run anyway** (the app isn't
     signed). The Windows version is new: please report anything odd (Help → Make a report).
2. **Press Open game** in the app. Chrome opens on the game: log in on Armor Games and start the game.
3. **That's it.** The app connects by itself and shows **Playing**. Put the Chrome window anywhere (it can be
   behind other windows). Most tasks are on from the start; the ones that change your account in bigger
   ways (the temple, alchemy, crews, jewel enchanting, auto upgrade and skills) are off until you switch them
   on in **Settings**.

**Play whenever you like.** When you use the game yourself the bot waits, and carries on once you've left the
game alone for 10 minutes. **Pause** stops it at once, even in the middle of a task, and stays paused across
restarts. Closing the app stops the bot; Chrome and the game keep running. If the game's Chrome window gets
closed, the bot opens the game again by itself.

## What it does

Each task waits for its own in-game timer, so the bot is idle most of the time. A task starts only once your
level unlocks it in the game ([level table](RULES.md#level-requirements)).

**Every day**

| Task | What happens |
|---|---|
| Map missions | Collects finished missions; starts new ones longest-first (or shortest-first) while squads are idle, remembering where each mission's pin is and looking under the bars and beside the missions list too. After a restart of the bot it still knows which missions wait and run. Comes back when the first mission ends (by the server's own end times) and as soon as the game brings a fresh set of missions (every 6 hours). Special (Mystery) missions, which come with a fresh set, go first once a squad is free; the Bot tab counts how many appeared, were taken by the bot or by you, and were missed (once the event ends, that card moves into the Archive at the bottom of the Bot tab) |
| Daily rewards | Free mystery box, daily check-in and the Oracle's gift |
| Quests | Claims finished daily and weekly quests; once the game lists none left to claim, it stops looking until the next daily reset |
| Battle pass | Claims every reached battle pass reward, golden and free |
| Event prizes | Claims rewards waiting in the mailbox (leaderboard prizes) and finished event challenges |
| Open chests | Opens everything in the bag's Chests tab every hour: gear, jewel and celestial chests, mystery boxes, Oracle's gifts, Pharaoh's vaults; better gear from a gear chest is equipped |
| Engineer tools | Claims the tools when ready |
| Tavern: beer for game tokens | Trades beer for Tavern game tokens whenever there is enough |
| Scarab's game | Claims the daily free Pharaoh's token in its market (never the paid offers) and spins with the coins you have |

**Town, library and guardians**

| Task | What happens |
|---|---|
| Firestone research | Claims finished research and keeps both slots busy: your priorities first (unlocking a locked one on the way), then left to right; moves on to the next tree when one has nothing left |
| Alchemist | Starts experiments with the resources you choose, only when you can afford them; uses the free speed-up in an experiment's last minutes (off by default) |
| Oracle rituals | Claims and starts rituals |
| Guardian training | Trains the chosen guardian with the free Train button, back when the game's own timer ends (an event that shortens it included) |
| Guardian: Ankaa early in a run | Below a stage you set (1300) makes Ankaa the active guardian (area attack clears waves), from it on the guardian with the most damage; each new guardian is upgraded to max |

**Guild**

| Task | What happens |
|---|---|
| Guild expeditions | Claims and starts expeditions |
| Free pickaxes | Claims them once at least N have built up. The game says how many are waiting and one comes every 96 minutes, so the bot goes only when N is reached, without opening the market to count |
| Arcane crystal | Every hour hits the guild's arcane crystal with all your pickaxes, 20 per hit |
| Chaos rift: free hits | Uses the day's free hits in the guild's Chaos rift |

**War machines**

| Task | What happens |
|---|---|
| Daily missions | After the daily reset plays the campaign's daily liberation missions and the dungeon (once it is unlocked at 70 stars) and takes their rewards; skipped when the server lists them all done; a lost one is tried again 3 hours later |
| Campaign | Every 3 hours tries the next campaign mission of each difficulty (easy, normal, hard and any new one), up to 3 lost battles in a row each, and goes on to the following mission after a win. The result comes from the server's own battle data |
| Warfront loot | Claims the campaign loot when ready |
| Adjust crews | Puts the heroes on the war machines the crew advice recommends, following your machine priority, checked by what the game saves (off by default: **Apply best crews now** on the War machines tab does it on request). With *Choose the machines too* on, it first swaps a squad machine for a clearly stronger one of the same kind that you own |
| Enchant jewels | Spends jewel dust on the planned jewel enchants, best for the dust first; when the next one costs more than you have, it saves up rather than spending on a lesser one. Every enchant is checked against the price on screen and confirmed by the game (off by default: **Enchant now** does it on request) |

**Runs and heroes**

| Task | What happens |
|---|---|
| Temple: new run (prestige) | Empowers once the gold gain the game offers stops growing fast: after the stage stalls it reads the offer every 15 minutes and empowers when the last half hour added less than an average half hour of the run (or at the longest run you allow), never below the gain you set (off by default) |
| Auto upgrade | Between tasks: spends the gold on the hero cards you choose, cheapest first, 100 levels at a time and then milestone by milestone; for the first minutes after an empowerment it uses "Upgrade max". Retries a boss the run is stuck below every few minutes (off by default) |
| Auto skill | Between tasks: presses the hero skills in the order you set (off by default) |
| Level experience | Every 30 minutes and right after an empowerment: opens your profile and reads the experience bar under your level (the game doesn't send it), for each run's experience gained |
| Beasts, artifacts and heroes | Every beast and ancient artifact the game has, and every hero's class, attack style, role and resource, are built in (the game knowledge, from the community wiki): bonuses follow each item's level and rarity from the game's own data, with no screen to open. The bot only takes each one's picture from your screens once, and reads in the game only what the knowledge doesn't list yet (new content); Upgrade and Rarity are never pressed |

It moves around the game with the game's keyboard shortcuts (T town, M map, L library, G guardians, …) where it
can, and clicks otherwise. If the run's stage hasn't moved for 30 minutes it says so, and reloads the game once
when that isn't just a boss that is too strong; if the run is still on that stage afterwards, that is where the
run stops, and it isn't reloaded again. The full behaviour is specified in [RULES.md](RULES.md). Not
automated yet: the start screen after the game reloads.

## The app

- **Bot:** the connection, what the bot is doing now and next, your level and the run's stage, a timeline of
  the next 3 hours with every task on it, the activity log (routine steps only with **every step**), and the
  **queue**, each task with its own small icon. In the queue you can set the time a task
  runs, put it back 15 minutes or an hour, drag it into a new order, or drop it on **Held** to keep it out
  until you drag it back; changes take effect at once. **▶** runs a task as soon as the bot is free.
  **Resume now** lets the bot act even while you play, until you next stop playing.
- **Runs** (on the Bot tab): a chart of the best stage of each run, with the trend of the last runs carried forward as a forecast, and one row per run, from one empowerment
  to the next: when it ended, length, best stage, stages per hour, firestones gained, how that compares with
  the run before, level, and experience gained. The 10 newest show first (**Show all** for the rest). Click a row for what was done
  in it, buffs, milestones and peak gold, what the opened chests held, and your lasting buffs with what changed
  since the run before. The same summary goes to the log after every empowerment.
- **Analytics:** what to enchant next, goals (Titan map missions, the next map rank), where your buffs come
  from, your team as cards, gear changes, how the account grew day by day, heroes to develop, and your beasts and
  artifacts. It follows the game's own saves while it plays, so it stays current without reloading
  (**Refresh data** reloads the game for everything else).
- **War machines:** your **machine priority** (put the machines in order and give each a job: Damage or
  Sustain), the crews now and the best crews for your jewels (**Apply best crews now**), and the next jewel
  enchants for each machine (**Enchant now**).
- **Settings:** switch each task on or off and tune it. Changes save as you make them (switches and lists at
  once, numbers when you leave the box). Each group of tasks has its own tab (general, missions and timers,
  daily and free rewards, war machines, the run and heroes), and each tab shows how many of its tasks are on.
  **General** holds the language, number format, update checks and "Wait while I'm playing". The Firestone
  research order is built by dragging: drag a research from the list on the right into the order, drag it
  within the order to move it, and back to the right to remove it (clicking one on the right adds it last).
- **Help:** getting started, the app version, and **Make a report** for when something goes wrong.
- **Messages:** the newest messages between the game and its server, live, with a filter; click one to see
  all of it.

The look is warm parchment by day and dark embers by night, following your system. The longer explanations
sit behind a small **?** beside each card's title.

**Updates:** the app checks GitHub for a new version every 6 hours (one anonymous request; turn it off in
Settings → General). When one is out it says so at the top, with what's new and an **Update now** button: the
app downloads the new version, checks it against GitHub's checksum, puts it in place of the old one and
restarts. Settings, logs and the queue stay. (On a Mac it works once the app is in Applications or another
folder of yours, not run straight from the disk image.)

**Languages and numbers:** Settings → General → *Language* switches the app to English, Polski, Português,
Español, Deutsch, Українська or tlhIngan Hol (Klingon). Names from the game (heroes, beasts, items) stay as the
game writes them. *Big numbers* shows gold and firestones the way the game does: scientific (3.80e990) or the
game's letters (K, M, B, T, then aa = 1e15, ab = 1e18 …: 3.8mn), following the game's own *Scientific
notation* setting unless you pick one.

**Screen and sleep:** the bot keeps the computer awake while it runs. The displays may sleep: the Chrome the
bot starts (Open game) keeps drawing the game without them. If the log says the game isn't drawing, turn on
Settings → General → *Keep the screen on*. A closed laptop lid still sleeps a Mac unless it runs on power with
an external display.

Settings and logs are kept in `~/Library/Application Support/FirestoneBot` (macOS) or `%APPDATA%\FirestoneBot`
(Windows). Only one copy of the bot can run at a time.

## Screenshots

| | |
|---|---|
| ![Dark mode](docs/screenshots/bot-dark.png) | ![Help tab: getting started and problem reports](docs/screenshots/help.png) |
| **Bot**, in dark mode: the 3-hour timeline, and the queue that can be reordered by dragging | **Help**: getting started, and a privacy-safe problem report |

![Next upgrades: what to enchant next and the next ten enchants in order](docs/screenshots/next-upgrades.png)
**Analytics → Next upgrades**: what to enchant next, in large print, and the next enchants in the order that
gains the most per crystal or dust, each with the item's effect before and after, its cost and running totals
that show how far what you have reaches (the dashed line). Gear and soulstones count progress: party damage
(every item is its own multiplier, so an enchant that doubles an item's effect doubles the damage) and gold, on
par: ×2 gold counts as much as ×2 damage. A filter above the plan ranks by damage only or gold only.

**Analytics → Day by day**: how the account grew each of the last 7 days: level, best stage, runs and firestones,
hero damage and gold against the day before, honor, void crystals, jewel, soulstone and strange dust, beasts,
artifacts, guardians and war machines, and how many enchants, trainings and upgrades were made. All of it comes
from the game's own messages the bot already keeps; the materials are what the game sent at its last load that day. **Choose what to show** keeps only the stats you want, and **Days as rows** turns the table round.
Every card in Analytics, War machines and Help folds away by its title.

![Machine priority: the machines in order, each with its measured strength and its job](docs/screenshots/machine-priority.png)
**War machines → Machine priority**: put the machines in the order you want with the arrows and give each a job,
Damage or Sustain; the first machine picks its crew first. The percentage is each machine's measured strength.

![Jewel upgrades: each war machine's job, crew, crew bonuses and best next jewel enchants](docs/screenshots/next-upgrades-jewels.png)
**War machines → Jewel upgrades**, by war machine: each machine's job, its crew and crew bonuses, which jewels
help that job, and its best next jewel enchants, with "can afford" for each one as the game's green Enchant
button shows it.

![War machine crews: the crew now and the best crew for your jewels](docs/screenshots/crews.png)
**War machines → War machine crews**: the crew each machine has and the one your jewels and priority make best; **Apply
best crews now** puts them on. A machine takes 4 heroes, 5 from engineer level 30 and 6 from level 60 (worked out
from the machines' experience); a new seat is filled on every machine that has a crew.

**War machines → Machines**: every machine you own, its kind (damage, healer, tank), level, damage blueprints and
strength, and whether it belongs in the squad. Strength is measured in the campaign battles; a machine that
hasn't fought is estimated from its level, damage blueprints and rarity (the wiki's 5% each and base damage), and
one the bot can't name shows the most it could be. A machine is only swapped for one of the same kind; an
estimated one must be 25% stronger. Settings → War machines → *Choose the machines too* lets the bot swap them
(off by default).

![Goal: Titan map missions: gear power now, the enchants and seals that reach 5 billion, with dates](docs/screenshots/goal-titan.png)
**Analytics → Goal: Titan map missions**: the way to 5,000,000,000 gear power, where the game unlocks Titan map
missions: the enchants with the most power per crystal first, milestones with dates at the void crystals you
earn, then which maxed items to seal.

![Goal: next map rank: honor still needed, honor a day, and every rank with its squads, missions and expected date](docs/screenshots/goal-rank.png)
**Analytics → Goal: next map rank**: when your next map rank comes (honor still needed, honor a day, what the
rank brings), with every rank known and the date each is expected as your squads grow. Each rank's squads,
missions and honor effect come from the game's Rank List, and the honor where it starts from the map once you
reach it; ranks further on are marked as estimates.

![Team: each party hero's share of party damage and gear](docs/screenshots/team.png)
**Analytics → Team**: each hero's share of party damage, and every gear piece
with its picture, its enchant level and what the next enchant adds. A round badge and "Legendary seal" mark a
slot that holds the seal: it raises the item by itself at enchant 6 (9 for mythic). Under the gear: the war machine
the hero crews with the bonus they give it, and their jewels and soulstones. **Analytics → War machines** lists
every machine with its rarity, experience, blueprint levels and crew.

![Heroes to develop: heroes ranked by the beast and artifact bonuses that boost them](docs/screenshots/heroes-to-develop.png)
**Analytics → Heroes to develop**: your heroes ranked by how many of your beast and artifact bonuses boost them
(by specialization, resource, class or attack style), with each boosted stat's total and the beasts and
artifacts behind it (pictures and values). Party heroes are marked.

**Knowledge**: everything the bot knows of the game before reading it (all beasts, ancient artifacts, heroes and
war machines, from the community wiki), searchable, with what you own marked: its level, rarity, today's
bonuses and picture.

**Analytics → Bonuses by stat**: every bonus of your beasts and artifacts added up by stat, which heroes it helps (or
every hero and the account), and which beasts and artifacts it comes from.

![Your beasts and artifacts with their bonuses](docs/screenshots/beasts-artifacts.png)
**Analytics → Your beasts and artifacts**: each one's rarity, level and bonuses as the game shows them; bonuses
for some heroes only are in bold, with the heroes they help.

![Runs: the best stage per run, and one row per run](docs/screenshots/runs.png)
**Runs**: the best stage of each run as a chart with a forecast, how each run went (length, best stage, speed, firestones gained, experience gained), and in its details your lasting
buffs: hero damage, health, armor, guardian damage, gold, firestones found and more, from the stat summary the
game sends each time your best stage passes a multiple of 25.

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

## How it works

- **Seeing:** screenshots of the game canvas, taken through Chrome's DevTools protocol (works when the window
  is covered). Screens are recognised by small reference images (`firebot_web/vision/templates`), timers are
  read with OCR, buttons are judged by colour (green = free action, grey = not ready).
- **Acting:** synthetic mouse events sent into the page; your real mouse is never moved.
- **Listening:** the game's WebSocket messages are read (never sent) to confirm actions, to know your level,
  stage and empowerments, for the run summaries and analytics, and for timers the server states exactly (map
  mission ends and new missions, free pickaxes, quests left to claim, the war machine dailies), so the bot
  doesn't open a screen just to read a timer. They are logged to `logs/ws-<day>.jsonl`
  (the Messages tab) with the session and user ids and the login messages removed. They still hold your game
  data: don't share them publicly.
- **Scheduling:** one task at a time, earliest due first; after each task the bot closes windows until it is
  back on the main screen. When something unexpected is on screen it saves a screenshot to `logs/shots/`.
  A task that fails is retried after 5 minutes, then 10, 20, 40 and at most every hour until it works again.
  Pause stops a task at its next click or wait and leaves the game as it is; that task runs first after
  Resume. A "NEW HERO!" banner is clicked away, and when the game asks for a restart ("Restart needed" after
  empowering) the bot reloads the page itself. Screenshots older than 3 days and message logs older than 14
  days are deleted.
- **Run summaries:** worked out from the message log after each empowerment and kept in `data/runs.jsonl`;
  earlier runs found in the logs are summarised at startup.

## Running from source (macOS)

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
   <http://127.0.0.1:8787/>. Settings are created in `config.yaml` on first start. Stop it with **Ctrl+C**.

Build the app yourself with `sh packaging/build_mac.sh`, or on Windows with `packaging\build_windows.ps1`; see
[PACKAGING.md](PACKAGING.md).

## Development

```sh
.venv/bin/python -m pytest -q                       # all tests (real game screenshots, no browser needed)
.venv/bin/python -m pytest -q tests/test_vision.py  # one file at a time is quickest
.venv/bin/python -m firebot_web map_missions        # run one task once, now
.venv/bin/python tools/drive.py home click 1238 115 shot town   # drive the game by hand, save a screenshot
.venv/bin/python tools/make_templates.py            # rebuild reference images from spike_out/drive/*.png
```

Layout: `firebot_web/browser` (Chrome + canvas), `net` (WebSocket listener and message log), `vision`
(screen reading), `analytics/` (account report, run summaries, upgrade plans), `game.py` (navigation and
recovery), `tasks/` (one class per feature), `scheduler.py`, `settings.py` + `ui/` (the app's page).

Behaviour changes go into [RULES.md](RULES.md) and a plain-language section of [CHANGELOG.md](CHANGELOG.md).

Translations: `firebot_web/ui/i18n/<code>.json` maps each English text to the language (`{0}`, `{1}` stand for
numbers and names). `tools/i18n_strings.py` lists every English text the app shows; `tests/test_i18n.py` fails
when one has no translation, so add it to each file.

Changes go through a pull request; releases are tagged `vX.Y.Z`.

## Credits

The idea and the first list of routine tasks (map missions, expeditions, research, guardian training, upgrades
and skills, and a few more) were inspired by the MIT-licensed [firestone-bot](https://github.com/Myxoceph/firestone-bot)
MelonLoader mod for the desktop game (© danilogmoura). No code was copied, and everything else was designed and
written for this project: playing the browser version through its own Chrome, reading the screen and the
game's own messages, the queue and scheduling, learning new heroes, beasts and artifacts by itself, the analytics
(next upgrades, war machine crews and jewels, goals) and the app for Mac and Windows.

## License

MIT — see [LICENSE](LICENSE).
