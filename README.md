# Firestone Web Bot

Bot for **Firestone Idle RPG** in the browser (Armor Games). Does the routine: map missions, daily rewards,
research, guardians, war machines, temple and more. Plays in its own Chrome window. Window can sit behind
others, screen can be off. Steps aside while you play. Shows what to upgrade next.

<p align="center">
  <img src="docs/screenshots/bot-light.png" alt="The Bot tab: what the bot does now and next, the queue and the activity" width="860">
</p>

**[Website](https://karol-pietrzak.github.io/firestone-web-bot/)** · **[Download for Mac or Windows](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest)** ·
[Quick start](#quick-start) · [What it does](#what-it-does) · [The app](#the-app) ·
[Screenshots](#screenshots) · [Something wrong?](#reporting-a-problem) · [Privacy](#privacy) ·
[Changelog](CHANGELOG.md)

> **Unofficial. Use at your own risk.** Not affiliated with Holyday Studios or Armor Games. Automating a game
> may break its terms of service and could get an account restricted. The bot never spends gems or real money:
> it presses only the game's green "free" buttons and a few known free buttons. How you use it is on you.

## Quick start

1. **Download** the latest release from the
   [Releases page](https://github.com/karol-pietrzak/firestone-web-bot/releases/latest). Needs Google Chrome
   (on Windows, Microsoft Edge works too).
   - **macOS:** open `FirestoneBot-mac.dmg`, drag **Firestone Bot** to Applications, open it. First time macOS
     may say it can't check the app: right-click it → **Open** → **Open**. (No paid Apple certificate yet.)
   - **Windows:** unzip `FirestoneBot-windows.zip` anywhere, run `Firestone Bot\Firestone Bot.exe`. First time
     Windows may say "Windows protected your PC": **More info** → **Run anyway** (app not signed). Windows
     version is new: report anything odd (Help → Make a report).
2. **Press Open game** in the app. Chrome opens on the game. Log in on Armor Games, start the game.
3. **Done.** App connects by itself and shows **Playing**. Put the Chrome window anywhere, even behind others.
   Most tasks are on from the start. Tasks that change your account in bigger ways (temple, alchemy, crews,
   jewel enchanting, auto upgrade, skills) stay off until you switch them on in **Settings**.

**Play whenever you like.** You play, bot waits. Game left alone 10 minutes, bot carries on. **Pause** stops it
at once, even mid-task, and stays paused across restarts. Closing the app stops the bot; Chrome and the game
keep running. Game's Chrome window closed? Bot opens the game again by itself.

## What it does

Each task waits for its own in-game timer, so the bot idles most of the time. A task starts only once your
level unlocks it in the game ([level table](RULES.md#level-requirements)).

**Every day**

| Task | What happens |
|---|---|
| Map missions | Collects finished missions. Starts new ones while squads are idle, longest first (or shortest first). Remembers each mission's pin; looks under the bars and beside the missions list too. Knows what waits and runs even after a bot restart. Comes back when the first mission ends (server's end times) and as soon as the game brings fresh missions (every 6 hours). All done early: gets the next set with the free button (last 3 minutes), never with gems. Special (Mystery) missions go first once a squad is free. Bot tab counts specials seen, taken by bot or by you, and missed; after the event that card moves to the Archive |
| Daily rewards | Free mystery box, daily check-in, Oracle's gift |
| Quests | Claims finished daily and weekly quests. Nothing left to claim: stops looking until the daily reset |
| Battle pass | Claims every reached reward, golden and free |
| Event prizes | Claims mailbox rewards (leaderboard prizes) and finished event challenges |
| Open chests | Every hour opens everything in the bag's Chests tab: gear, jewel, celestial chests, mystery boxes, Oracle's gifts, Pharaoh's vaults. Equips better gear from gear chests |
| Engineer tools | Claims tools when ready |
| Tavern: beer for game tokens | Trades beer for Tavern game tokens when there is enough |
| Scarab's game: free token | Claims the daily free Pharaoh's token in its market (never paid offers) |
| Scarab's game: play the coins | Every 3 hours spins while there are coins for a spin |

**Town, library and guardians**

| Task | What happens |
|---|---|
| Firestone research | Claims finished research, keeps both slots busy. Your priorities first (unlocks a locked one on the way), then left to right. Tree done: next tree |
| Alchemist | Starts experiments with resources you choose, only when affordable. Optional free speed-up in an experiment's last minutes (off by default) |
| Oracle rituals | Claims and starts rituals |
| Guardian training | Trains the chosen guardian with the free Train button. Comes back when the game's timer ends, event-shortened timers included |
| Guardian: Ankaa early in a run | Early in a run: Ankaa active (area attack clears waves). Keeps her while the run climbs as fast with her as with your other guardians (learned from the game's saves); option off: switch at a fixed stage (1300). Then: guardian with most damage, or one you pick. Each new guardian upgraded to max |

**Guild**

| Task | What happens |
|---|---|
| Guild expeditions | Claims and starts expeditions |
| Free pickaxes | Claims once at least N built up. Game says how many wait, one comes every 96 minutes: bot goes only at N, no market visit to count |
| Arcane crystal | Every hour hits the guild's arcane crystal with all pickaxes, 20 per hit |
| Chaos rift: free hits | Uses the day's free hits in the guild's Chaos rift |

**War machines**

| Task | What happens |
|---|---|
| Daily missions | After daily reset plays the campaign's liberation missions and the dungeon (unlocked at 70 stars), takes rewards. Skipped when the server lists all done. Lost one: tried again 3 hours later |
| Campaign | Every 3 hours tries the next campaign mission of each difficulty (easy, normal, hard, any new one). Up to 3 losses in a row each (setting). Win: on to the next mission. 0% chance to win: not fought. Result comes from the server's battle data |
| Warfront loot | Claims campaign loot when ready |
| Adjust crews | Puts heroes on war machines as the crew advice says, by your machine priority, checked against the game's save (off by default; **Apply best crews now** on the War machines tab does it once). *Choose the machines too*: first swaps a squad machine for a clearly stronger owned one of the same kind |
| Enchant jewels | Spends jewel dust on planned jewel enchants, best value first. Next one too dear: saves up, no lesser buys. Each enchant checked against the on-screen price and confirmed by the game (off by default; **Enchant now** does it once, **Upgrade now** beside a jewel does only that one) |

**Runs and heroes**

| Task | What happens |
|---|---|
| Temple: new run (prestige) | Empowers once the offered gold gain stops growing fast. After the stage stalls, reads the offer every 15 minutes; empowers when the last half hour added less than an average half hour of the run (or at your longest run). Never below your minimum gain (off by default) |
| Auto upgrade | Between tasks spends gold on chosen hero cards, cheapest first, 100 levels at a time, then milestone by milestone. First minutes after empowerment: "Upgrade max". Retries a blocking boss every few minutes (off by default) |
| Auto skill | Between tasks presses hero skills in your order (off by default) |
| Level experience | Every 30 minutes and after empowerment: reads the experience bar on your profile (game doesn't send it), for each run's experience gained |
| Beasts, artifacts and heroes | Every beast, ancient artifact and hero (class, attack style, role, resource) is built in, from the community wiki. Bonuses follow level and rarity from the game's own data, no screen to open. Bot takes each picture from your screens once and reads only new content in game. Never presses Upgrade or Rarity |

Moves with the game's keyboard shortcuts (T town, M map, L library, G guardians, …) where it can, clicks
otherwise. Stage stuck 30 minutes: says so, reloads the game once unless a boss is just too strong. Still stuck
after: run ends there, no second reload. Full behaviour: [RULES.md](RULES.md). Not automated yet: start screen
after a game reload.

## The app

- **Bot:** connection, what the bot does now and next, level and stage, 3-hour timeline of every task, activity
  log (routine steps only with **every step**), and the **queue** with task icons. In the queue: set a task's
  time, push it 15 minutes or an hour, drag to reorder, drop on **Held** to keep it out until dragged back.
  Changes count at once. **▶** runs a task as soon as the bot is free. **Resume now** lets the bot act while you
  play, until you next stop.
- **Runs** (Bot tab): chart of each run's best stage with a trend forecast. One row per run (empowerment to
  empowerment): end, length, best stage, stages per hour, firestones, versus the run before, level, experience.
  10 newest first (**Show all** for more). Click a row: what was done, buffs, milestones, peak gold, chest
  contents, lasting buffs and their change. Same summary goes to the log after each empowerment.
- **Analytics:** your account, day by day, next upgrades, goals (next kind of map mission, next map rank), where your
  buffs come from, team and bench, war machines, recent gear changes, every enchant ranked, items waiting for a
  seal, heroes to develop, bonuses by stat, your beasts and artifacts, how it's calculated. Follows the game's
  saves live (**Refresh data** reloads the game for the rest).
- **Knowledge:** every beast, ancient artifact, hero, war machine, map mission, map rank and campaign unlock the
  bot knows (community wiki). Search, *only what I own*.
- **War machines:** **machine priority** (order and a job each: Damage or Sustain), crews now versus best crews
  for your jewels (**Apply best crews now**), chance to win the next campaign missions, upgrades that help most, next jewel enchants per machine (**Enchant now**, or **Upgrade now** for one jewel).
- **Settings:** each task on or off, with its options. Saves as you go (switches and lists at once, numbers on
  leaving the box). One tab per group (general, missions and timers, daily and free rewards, war machines, run
  and heroes), each showing how many tasks are on. **General**: language, number format, update checks, "Wait
  while I'm playing". Research order by drag: from the list on the right into the order, within it to move,
  back to remove (click on the right adds last).
- **Help:** getting started, app version, **Make a report** when something goes wrong.
- **Messages:** newest messages between game and server, live, with a filter. Click one for all of it.

Warm parchment by day, dark embers by night, following your system. Longer explanations hide behind the **?**
next to each card title.

**Updates:** checks GitHub every 6 hours (one anonymous request; off in Settings → General). New version: a note
at the top with what's new and **Update now**. App downloads it, checks GitHub's checksum, swaps itself, restarts.
Settings, logs and queue stay. (Mac: works once the app is in Applications or another folder of yours, not run
from the disk image.)

**Languages and numbers:** Settings → General → *Language*: English, Polski, Português, Español, Deutsch,
Українська, tlhIngan Hol (Klingon). Game names (heroes, beasts, items) stay as the game writes them. *Big
numbers*: scientific (3.80e990) or the game's letters (K, M, B, T, then aa = 1e15, ab = 1e18 …: 3.8mn), following
the game's own *Scientific notation* setting unless you pick one.

**Screen and sleep:** bot keeps the computer awake while it runs. Displays may sleep: the bot's Chrome keeps
drawing the game. Log says the game isn't drawing? Turn on Settings → General → *Keep the screen on*. Closed
laptop lid still sleeps a Mac, unless on power with an external display.

Settings and logs live in `~/Library/Application Support/FirestoneBot` (macOS) or `%APPDATA%\FirestoneBot`
(Windows). One copy of the bot at a time.

## Screenshots

| | |
|---|---|
| ![Dark mode](docs/screenshots/bot-dark.png) | ![Help tab: getting started and problem reports](docs/screenshots/help.png) |
| **Bot**, dark mode: 3-hour timeline, queue reordered by dragging | **Help**: getting started, privacy-safe problem report |

![Your account: void crystals, gold, temple firestones, max stage, empowerments, leader and party](docs/screenshots/account.png)
**Analytics → Your account**: void crystals, gold, temple firestones, max stage, empowerments, leader, party, and
when the data was read. **Refresh data** reloads the game once (bot presses Play, claims the offline reward).

![Next upgrades: what to enchant next and the next ten enchants in order](docs/screenshots/next-upgrades.png)
**Analytics → Next upgrades**: what to enchant next, in large print. Then the next enchants, most gain per
crystal or dust first: item effect before and after, cost, running totals (dashed line = how far you can go).
Gear and soulstones count party damage (each item its own multiplier: doubling an item's effect doubles damage)
and gold, on par: ×2 gold = ×2 damage. Filter above ranks by damage only or gold only.

![Day by day: the account's growth over the last days](docs/screenshots/daily.png)
**Analytics → Day by day**: account growth over the last 7 days. Level, best stage, runs, firestones, hero damage
and gold versus the day before, honor, void crystals, jewel, soulstone and strange dust, beasts, artifacts,
guardians, war machines, and counts of enchants, trainings and upgrades. All from the game's messages the bot
already keeps; materials are what the game sent at its last load that day. **Choose what to show** picks stats;
**Days as rows** turns the table. Every card in Analytics, War machines and Help folds by its title.

![Machine priority: the machines in order, each with its measured strength and its job](docs/screenshots/machine-priority.png)
**War machines → Machine priority**: order the machines with the arrows, give each a job (Damage or Sustain).
First machine picks its crew first. Percentage = measured strength.

![Jewel upgrades: each war machine's job, crew, crew bonuses and best next jewel enchants](docs/screenshots/next-upgrades-jewels.png)
**War machines → Jewel upgrades**, per machine: job, crew and crew bonuses, jewels that help the job, best next
jewel enchants, and "can afford" as the game's green Enchant button shows it. **Upgrade now**: that one jewel, out of order too.

![War machine crews: the crew now and the best crew for your jewels](docs/screenshots/crews.png)
**War machines → War machine crews**: each machine's crew now and the best one for your jewels and priority.
**Apply best crews now** puts them on. A machine seats 4 heroes, 5 from engineer level 30, 6 from level 60
(worked out from the machines' experience). New seat gets filled on every crewed machine.

![Machines: every owned war machine, its kind, level, blueprints, strength and place](docs/screenshots/machines.png)
**War machines → Machines**: every owned machine: kind (damage, healer, tank), level, damage, health
and armour blueprints, strength, squad or not. Strength: the game's power rating (all three stats), measured in
campaign battles. Machine that hasn't fought: estimated from level, all three blueprints and rarity (wiki's 5% each and base damage); unnamed one shows its maximum. Swaps only within
a kind; an estimated machine must be 25% stronger. Settings → War machines → *Choose the machines too* allows
swaps (off by default).

![Goal: Titan map missions: gear power now, the enchants and seals that reach 5 billion, with dates](docs/screenshots/goal-titan.png)
**Analytics → Goal: Titan map missions**: path to 5,000,000,000 gear power, where the game unlocks Titan map
missions. Most power per crystal first, dated milestones by the void crystals you earn, then which maxed items to
seal.

![Goal: next map rank: honor still needed, honor a day, and every rank with its squads, missions and expected date](docs/screenshots/goal-rank.png)
**Analytics → Goal: next map rank**: when the next map rank comes: honor missing, honor a day, what the rank
brings. Every rank so far and the next four, with expected dates as squads grow. Squads, missions (silver ones
too), honor effect and start honor from the wiki; start honor read off the map once reached.

![Where your buffs come from: hero damage, gold and firestones split into their sources](docs/screenshots/buffs.png)
**Analytics → Where your buffs come from**: the game's own totals (hero damage, gold, firestones found, firestone
effect) from its latest stat summary, split by source (damage: wrists, talos,
all-heroes soulstones; gold: rings, gold soulstones; plus everything else the game sums without saying). Each part's share counted in powers of ten (items multiply). Open a part for its items, hero by hero.

![Team: each party hero's share of party damage and gear](docs/screenshots/team.png)
**Analytics → Team**: each hero's share of party damage. Every gear piece with picture, enchant level and what
the next enchant adds. Round badge and "Legendary seal" mark a sealed slot: raises the item by itself at enchant
6 (9 for mythic). Below the gear: hero's war machine and the bonus they give it, jewels, soulstones.
**Analytics → War machines** lists every machine: rarity, experience, blueprint levels, crew and crew bonus.
**Bench**: the same gear tiles for heroes outside the party.

**Analytics → Recent gear changes**: enchants, seals and better chest items since the game last loaded, newest
first, with what each did.

![Every enchant, ranked: each item's next enchant by progress per void crystal](docs/screenshots/every-enchant.png)
**Analytics → Every enchant, ranked**: each item's next enchant on its own, ranked by progress per void crystal
(party damage; gold counted as the damage it buys). **Items waiting for a seal**: items enchanted far enough for
the next rarity whose slot has no seal yet (epic → legendary from enchant 6, legendary → mythic from 9), with
what the seal would give.

![Heroes to develop: heroes ranked by the beast and artifact bonuses that boost them](docs/screenshots/heroes-to-develop.png)
**Analytics → Heroes to develop**: heroes ranked by how many of your beast and artifact bonuses boost them (by
specialization, resource, class or attack style). Each boosted stat's total, with the beasts and artifacts
behind it (pictures and values). Party heroes marked.

![Bonuses by stat: every beast and artifact bonus combined by stat, who it helps and where it comes from](docs/screenshots/bonuses-by-stat.png)
**Analytics → Bonuses by stat**: every beast and artifact bonus combined by stat, the game's way: percentages
multiply (+100% and +100% make +300%); huge totals show as ×5.3T. Which heroes each stat helps (faces), or every
hero and the account, and the beasts and artifacts behind it (pictures, biggest first).

![Your beasts and artifacts with their bonuses](docs/screenshots/beasts-artifacts.png)
**Analytics → Your beasts and artifacts**: rarity, level and bonuses, worked out from the built-in game knowledge
and the game's own data (no misread names or values). Bonuses for some heroes only in bold, with those heroes.

![Knowledge: every beast, artifact, hero and war machine the bot knows, with what you own](docs/screenshots/knowledge.png)
**Knowledge**: everything the bot knows before reading the game: all beasts, ancient artifacts, heroes, war
machines, map missions, map ranks and the campaign, from the community wiki. Tabs per kind with counts owned, search, *only what I own*. Yours show level,
rarity, today's bonuses and picture.

![Runs: the best stage per run, and one row per run](docs/screenshots/runs.png)
**Runs**: best stage per run as a chart with forecast. How each run went (length, best stage, speed, firestones,
experience). Details hold lasting buffs: hero damage, health, armor, guardian damage, gold, firestones found and
more, from the stat summary the game sends each time your best stage passes a multiple of 25.

## Reporting a problem

Help tab → **Something wrong? → Make a report**. Saves a zip in the data folder's `reports/` and shows it in
Finder/Explorer. Inside: the bot's log and error screenshots of the last 3 days, settings, queue, a summary per
task, app version, OS, the app's crash reports. Home folder name and e-mail addresses removed; your portrait,
name and the chat blacked out on screenshots. Never inside: the game's network logs, game data, browser
profile. Look it over, then attach it to a GitHub issue (**Report on GitHub**).

## Privacy

No personal data collected. No analytics, no tracking. Everything kept (settings, logs, screenshots, queue, the
bot's Chrome profile with your game login) stays in the data folder on your computer.

Goes online only for:

- **The game.** The bot's Chrome opens Firestone on Armor Games and talks to the game like any browser when you
  play. Between you, Armor Games and the game's servers; their privacy policies apply.
- **Update checks.** Every 6 hours one anonymous request to GitHub's public API for the latest release. No
  account, nothing about you beyond what any web request shows (such as your IP address). Off in Settings →
  General → *Check for new versions*. Download only when you press **Update now**, from GitHub.
  [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement)
  applies.
- **Links you click** (Report on GitHub, Release notes) open in your own browser.

Pictures in Analytics (beasts, artifacts, heroes, gear, bonus icons) are cut from your own game screens while
the bot reads your collection. Kept on your computer, never uploaded.

A problem report is a zip made on your computer, with name, portrait, chat and home folder removed. Sent only if
you attach it to an issue yourself.

## How it works

- **Seeing:** screenshots of the game canvas through Chrome's DevTools protocol (works with the window covered).
  Screens recognised by small reference images (`firebot_web/vision/templates`), timers read with OCR, buttons
  judged by colour (green = free action, grey = not ready).
- **Acting:** synthetic mouse events into the page. Your real mouse never moves.
- **Listening:** reads (never sends) the game's WebSocket messages: to confirm actions; to know level, stage and
  empowerments; for run summaries and analytics; for timers the server states exactly (map mission ends and new
  missions, free pickaxes, quests left, war machine dailies), so no screen gets opened just to read a timer.
  Logged to `logs/ws-<day>.jsonl` (the Messages tab) without session and user ids and login messages. They still
  hold your game data: don't share them publicly.
- **Scheduling:** one task at a time, earliest due first. After each task the bot closes windows back to the main
  screen. Something unexpected on screen: screenshot to `logs/shots/`. Failed task retried after 5 minutes, then
  10, 20, 40, then at most hourly until it works. Pause stops a task at its next click or wait and leaves the
  game as is; that task runs first after Resume. "NEW HERO!" banner clicked away. Game asks for a restart
  ("Restart needed" after empowering): bot reloads the page itself. Screenshots older than 3 days and message
  logs older than 14 days deleted.
- **Run summaries:** worked out from the message log after each empowerment, kept in `data/runs.jsonl`. Earlier
  runs in the logs summarised at startup.

## Running from source (macOS)

You need Google Chrome, Python 3.11+, and Tesseract (`brew install tesseract`).

```sh
git clone <this repo> && cd firestone-web-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

1. **Open the game once and log in:** `.venv/bin/python tools/start_chrome.py`. Opens *your* Chrome with a
   separate profile (`.chrome-profile/`), nothing automated attached, so Armor Games login and captcha work
   normally. Start the game. Chrome can stay open from now on.
2. **Start the bot:** `.venv/bin/python -m firebot_web.app` opens the app window.
   `.venv/bin/python -m firebot_web` runs it with the settings page in your browser at
   <http://127.0.0.1:8787/>. First start creates `config.yaml`. Stop with **Ctrl+C**.

Build the app: `sh packaging/build_mac.sh`, or on Windows `packaging\build_windows.ps1`. See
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

Translations: `firebot_web/ui/i18n/<code>.json` maps each English text to the language (`{0}`, `{1}` = numbers
and names). `tools/i18n_strings.py` lists every English text the app shows. `tests/test_i18n.py` fails when one
lacks a translation: add it to each file.

Changes go through a pull request; releases are tagged `vX.Y.Z`.

## Credits

Idea and first task list (map missions, expeditions, research, guardian training, upgrades and skills, a few
more) inspired by the MIT-licensed [firestone-bot](https://github.com/Myxoceph/firestone-bot) MelonLoader mod for
the desktop game (© danilogmoura). No code copied. Everything else designed and written for this project: the
browser version through its own Chrome, reading the screen and the game's messages, queue and scheduling,
learning new heroes, beasts and artifacts by itself, analytics (next upgrades, war machine crews and jewels,
goals), the app for Mac and Windows.

## License

MIT — see [LICENSE](LICENSE).
