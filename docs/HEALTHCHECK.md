# Health check

What an agent checks when the user says "healthcheck". The check only reads: do not click in the game, restart
the app, fix anything or send a POST to the app's API unless the user asks.

## Checks

Run from the repo root on the Mac where the bot runs. The packaged app keeps its data in `$APP`; the repo's own
`logs/` and `data/` belong to runs from source.

```sh
APP="$HOME/Library/Application Support/FirestoneBot"
```

### 1. App

```sh
date
pgrep -fl "Firestone Bot.app/Contents" | cut -c1-200
defaults read "$PWD/dist/Firestone Bot.app/Contents/Info.plist" CFBundleShortVersionString
curl -s -m 5 http://127.0.0.1:8787/api/status | python3 -m json.tool | head -60
```

- Good: one `MacOS/Firestone Bot` process with one `playwright/driver/node` child, `connection` is `connected`,
  and the version matches the latest release.
- The port is `ui_port` in `$APP/config.yaml` (default 8787).
- A `node` process whose parent is 1 is a leftover of an earlier run. Report it, do not kill it.

### 2. Queue

Compare the `next` times in `/api/status` with the clock.

- A task that is `due` but not running is normal while `player_active` or `paused` is true, or while another
  task runs (`war_campaign` can take 10 minutes; `not fought, no chance to win yet` is normal).
- A task overdue for several minutes with none of those reasons is a problem.
- Held tasks (`held` in `$APP/data/schedule.json`) do not run until the user releases them, so their old
  `next_run` is not a fault. List them.

### 3. Log

```sh
head -1 "$APP/logs/bot.log" | cut -c1-20
tail -30 "$APP/logs/bot.log" | cut -c1-250
grep -nE "FAILED:|connection problem|recognised at only|Traceback" "$APP/logs/bot.log" | tail -30 | cut -c1-300
```

- The log has no ERROR or WARNING levels: search for the texts above.
- `FAILED:` means a task failed. Give its time and reason, and whether the same task has succeeded since. The line
  names a screenshot in `$APP/logs/shots`; open it when the reason is unclear.
- `connection problem` is a fault only if no `connected to the game` follows it.
- `recognised at only X (it needs Y)` means a screen's reference image matches poorly. The closer X is to Y, the
  sooner the tasks that use that screen fail. Below 0.86, treat it as a fault to fix now: compare the screenshot
  with the reference image, which may hold something that changes (a level number did; fixed in 0.62.4).
  Open the screenshot even when the score is steady, and check it shows the screen that is named: until 0.62.5 a
  steady `library` 0.878 was the Meteorite tab taken for the Firestone one, and research stood still.
- `firestone_research` that ends within about 10 seconds with its next run 5 minutes later, several times in a row,
  means it finds nothing to do on the screen it is on.
- A task `running` far longer than usual (research takes under a minute) is a fault even with no error line: look at
  the time of its last `running` line.
- `[jewels] stopped:` means no enchant was made. Open its screenshot: a tab the bot doesn't open (Hero rarity) means
  the player was clicking at the same time. In `ws-<day>.jsonl`, `"bot": true` only says that a task was running
  then, so the player's own clicks during a task carry it too.
- `ls "$APP/logs/shots" | grep map-not-framed`: one now and then is fine. On every map visit it means the map isn't
  lined up (zoom or position), so missions stay waiting: `squads are free but missions ... still wait`.

### 4. Repo and releases

```sh
git fetch --quiet; git status -sb; git worktree list
gh run list --limit 6; gh pr list; gh release list --limit 3
```

- Good: `main` clean and level with `origin/main`, latest runs green, the newest tag has a release.

### 5. Disk

```sh
df -h ~ | tail -1
du -sh "$APP/logs"
```

- The raw message logs (`ws-<day>.jsonl`) grow by 15-20 MB a day. Report free space below 20 GB.

### Not part of the check

The test suite (`.venv/bin/python -m pytest -q`). Run it only when asked, and say in the report that it was not run.

## Report

Verdict first, then the facts for each check, then what to watch, most serious first. Separate new findings from
the known ones below, and say what was not checked.

## Known findings

Last updated 2027-01-01 (v0.62.5).

| Since | Finding | Meaning |
|---|---|---|
| 2026-12-28 | One failure each of `tavern_beer`, `level_xp` (a screen did not open) and `war_campaign` (game larger than the browser window) | Isolated so far; a repeat of the same one needs a look |
| 2026-12-31 | One failure of `alchemist` (screen did not open, the town was still shown) | Worked at its next runs; a repeat needs a look |
| 2026-12-31 | Research: a free slot took a lower priority because one scan of the tree missed the top one's card | Seen once, lasts until that research ends (about 1.5 hours); no screenshot is kept |

## Keeping this file current

Update it in the same session, through a branch and a pull request, when:

- a check finds something new that will still matter next time: add a row to the table;
- a known finding is fixed or gone: delete its row;
- a command, path, log text, API field or threshold here no longer matches the app: correct it;
- a change to the bot alters any of those: update this file in that change's pull request;
- a real problem got past the check: add the check that would have caught it.

If nothing changed, leave the file alone: a routine clean check needs no commit. This repo is public, so keep out
personal paths, account details and process ids.
