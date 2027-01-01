# Bot behaviour spec

What the bot decides to do in Firestone Idle RPG. This is a behaviour spec only: it says *what* to do,
not how any existing implementation does it. All code in this project is written from this document.

Terms:
- **Task**: one game feature the bot looks after (e.g. "Oracle rituals").
- **next_run**: the moment a task wants to run again.
- **Free window**: `free_speedup_seconds` (default 170, range 0–180). The game finishes a timer for free
  when less than about 3 minutes remain, so the bot plans to come back that much *earlier* than the timer
  ends and uses the free speedup instead of waiting.

## 1. Scheduler

1. Every `scan_interval` seconds (default 5, range 5–3600) the scheduler looks at all tasks and runs **at
   most one**.
2. A task is **eligible** only if it is enabled in config **and** the character level is known **and** the
   level meets the task's minimum (table below). An unknown level blocks every task that has a minimum
   above 1.
3. Among eligible tasks:
   1. If any task's **notification badge** is visible on screen, the first such task runs.
   2. Otherwise, the task whose `next_run` is in the past and is the earliest runs.
4. Before and after every task, **recovery** runs: close stray popups, event windows and menus (clicking
   "collect" on popups that offer it) until the main screen is recognised.
5. A task must set its `next_run`. If it doesn't, the scheduler sets `now + scan_interval` and logs a
   warning once, so a broken task can't monopolise the loop.
6. A task that makes no progress for `max_task_runtime` seconds (default 120, range 10–3600) is aborted.
7. Fillers (AutoUpgrade, AutoSkill, §3) run only when no task is ready, showing a badge, running, or due
   within 30 seconds.
8. **Pause** stops a running task or filler at its next click, drag, key press or wait; the game is left as it
   is (no recovery), and the task is due again, so it runs first after Resume.
9. Queue edits from the queue view (time, +15/+1 h, drag before/after, hold, release) apply at once, also while a
   task runs.

### Startup and reloads

- Attaching to the game never reloads it.
- Whenever the game has (re)loaded, before any task runs: press the game's start screen button, then
  close every popup that appears on entry (offline rewards, events, offers, news) until the main battle
  screen is recognised. Popups offering a free "collect" are collected, never a paid option.
- Reloading the page is a last resort, only when the game is frozen (no frames drawn, picture unchanged
  for several minutes) or disconnected. After a reload, the startup steps above run again.
- A game page that has loaded for 3 minutes without showing the game is stuck: empty Chrome's cache of
  downloaded files and reload, at most once every 30 minutes. (The game can be updated under the same file
  names; Chrome then mixes its old cached code with the new data and the game crashes at 90% on every
  reload. Logins, cookies and the game's saved settings are kept.)
- A run on one stage for 30 minutes, with no forward arrow to press, gets one reload (at most one in two
  hours). If a reload has already been made on that very stage, there is no other: that stage is where the
  run stops. The stage is remembered across restarts.

### Level requirements

| Feature | Min level |
|---|---|
| Daily rewards (Mystery Box, Check-in), Expeditions, Map missions, Firestone research, Guardian training, Open chests | 1 |
| Free pickaxes, Arcane crystal, Engineer tools, Warfront campaign loot, War machine daily missions, War machine campaign, War machine crews, Enchant jewels | 50 |
| Scarab's game free Pharaoh's token | 60 |
| Alchemist experiments | 120 |
| Oracle rituals, Oracle's gift (part of Daily rewards) | 200 |

## 2. Tasks

### Daily rewards
1. Open the store, claim the **Mystery Box**, close.
2. Open the store, claim the daily **Check-in**, close.
3. If level is unknown: `next_run = now + scan_interval`, stop.
4. (The Scarab's game free token is its own task, below.)
5. If the server says the **Oracle's gift** was last claimed before the daily reset (the game loads the Oracle's
   data by itself once the Oracle is unlocked, level 200): Oracle → Market → Daily deals, press the green (free)
   card, confirmed by `OraclesGiftDailyClaimReply`. The paid deals have orange price buttons and are never pressed.
   No green card while the gift is waiting: keep a screenshot (`oracle-gift-not-found`). After a restart of the
   bot, the last claims (mystery box, Oracle's gift, Scarab's token) come from today's and yesterday's message logs.
6. `next_run` = the earlier of the check-in timer and 5 minutes after the next daily reset. Only when the box or
   the gift was waiting but not claimed is there a retry in between, after 6 hours.

### Expeditions (guild)
1. Open expeditions. Claim a finished expedition, then start a new one.
2. `next_run` = remaining time of the running expedition if one is running, otherwise the "next
   expedition" timer.

### Tavern: beer for game tokens
0. Go only when the game's data says there are at least 1500 beer: the currency list (currency 14, at login and
   after the daily reset) plus the beer delivered while playing, minus 1500 a trade. Unknown (no list yet):
   go. Beer from rewards shows only in the next list (the game sends one at every load and daily reset), so
   look anyway when the count hasn't been exact for 12 hours. The count is kept across restarts, and when the
   market offers no trade, believe it (less than 1500).
1. At most every 4 hours: Town → Tavern → Tavern card, the "+" next to the game tokens opens the Tavern's market.
2. Press the beer offer (5 game tokens for 1500 beer) while its button is green, each confirmed by
   `TavernTradeBeersReply`. The two offers paid with gems are never pressed.

### Scarab's game: free Pharaoh's token
1. Due when the game's data says the token waits (`LoadScarabGameReply` `dailyFreePharaohTokenAvailable`, which
   the game reloads by itself after the daily reset), or, when that is unknown, once 10 minutes after each reset.
2. Town → Tavern → Scarab's game → Market → Daily deals: press the first card's green **Free**, confirmed by
   `ScarabGameDailyPharaohTokenClaimReply`. The deals after it cost money and are never pressed. The flag
   said it waits but there is no Free button: keep a screenshot (`scarab-token`).

### Scarab's game: play the coins
Every 3 hours: Town → Tavern → Scarab's game. While the coin count (top, middle) covers the Play button's cost
and the button is green, press Play, confirmed by `ScarabGameRollReply`, and wait for the reels (about 3 s).
The bet per spin (x5 button) stays as the player set it.

### Chaos rift: free hits
Once a day, 10 minutes after the daily reset: Town → Guild → Chaos rift. While there are free hits (the moon
count) and the Hit button costs moons, press Hit, confirmed by `DarkGodHitReply` (the hit sent says how many
were free). The button never asks for more moons than there are; rift tokens are never spent.

### Free pickaxes (guild shop)
0. The server says how many pickaxes are waiting and when the last was made (`UpdateFreePickaxesStateReplyNew`,
   which the game asks for by itself each time one is made, every 96 minutes). If fewer than the threshold are
   waiting: no visit, `next_run` = when the threshold is reached. Unknown: go and look as below.
1. Open the guild shop, read the free pickaxe count.
2. Claim only if count ≥ `pickaxe_claim_threshold` (default 30, range 1–30).
3. `next_run` = the pickaxe refill timer.

### Arcane crystal (guild)
Every hour: Guild -> Arcane crystal. If its Hit button is grey there are no pickaxes: done. Otherwise set the
pickaxes per hit to x20 (the button on the bottom right cycles x1 -> x5 -> x10 -> x20), then press Hit while it
is green; each press must go to the server (ArcaneCrystalHit, which says how many pickaxes it spent). If
another window opens (the crystal broke), close it and go on. At most 40 presses a run.

### Map missions
1. Open the map.
2. For each **active** mission: if it is completed, open and collect it. Otherwise open it and, if the free
   speedup is offered, use it and close the rewards popup. Close the preview.
   Then, if the orange button above the "New missions in" timer says "Free" (no gem, the word read off it),
   press it: the next set of missions comes at once. The game shows that button only when no mission waits or
   runs; it costs gems (about 1 per 35 s left) until the last 3 minutes. The paid one is never pressed.
3. Frame the map: zoom fully out (until the slider's knob is at its left end; even a slight zoom hides the
   known places) and drag it to its known position (the "World of Alandria" label; when
   it is off-screen, the map is lined up with a reference picture of the framed map). A drag always
   starts on open sea (pressing a pin opens its preview); a preview left open is closed first, and
   nothing is looked for while one is open.
4. Start **idle** missions, ordered by duration (`mission_time_order`: `desc` = longest first, default;
   `asc` = shortest first), while the "squads are idling" banner shows:
   - The server's mission list (from the game's messages) says which missions wait and how long each
     takes. A mission whose pin was seen before (data/map_pins.json: mission id → place on the framed
     map, learned from each start the server confirms) is opened straight away.
   - Missions not known yet are found by looking: each pin candidate is opened, and only a real mission
     preview with the free Start counts. Pins of missions known to be running are skipped.
   - Fully zoomed out, the bottom coast hides under the banners and the northern islands under the
     currencies, so pins are looked for in five views: framed, the map raised 200 px, lowered 200 px,
     then moved 250 px right (framed and raised), for pins under the running missions panel (west of the
     Trinity Islands). The map may refuse to move right; that pin then shows in the raised view, just right
     of the panel. Only pins clear of every bar are opened (30 px away; 15 px from the panel's straight edge).
     Pins are kept in framed-map coordinates.
   - After a restart of the bot, the waiting and running missions come from the message logs: the last list,
     if under 6 hours old, and every start and end after it.
   - If Start gets no reply (not enough squads), close it and move on.
5. `next_run` = the earliest end time among active missions (the server's start time plus duration when
   its mission list has arrived; otherwise read off the running list) minus the free window. If none are active, use
   the map's own refresh timer: with no mission waiting either, minus the free window, for the free button of step 2.
6. The game fetches a new mission list by itself every 6 hours. When a list brings missions that weren't
   waiting before, map_missions becomes due at once, so the new missions start right away instead of at the
   next planned visit (seen 2026-12-20: the list came at 22:10, the bot had planned 22:44).

### Quests (character window)
Every hour: open the character window (portrait), Quests tab; on Daily, then Weekly, press each green
Claim (finished quests are listed first), each confirmed by the server. Grey Claims (unfinished) and the
orange arrows (shortcuts to a quest's screen) are never pressed.
The game lists the unclaimed quests when it loads (`QuestLoadReply`, ids and progress, no targets). When every
quest listed since the last daily reset has been claimed, there is no visit until 5 minutes after the next reset.

### Battle pass
When to look: after each daily reset (+10 min), when the pass challenges' counters change in the game's own
save (`loclaPogChallenges`; at most hourly), and otherwise every 12 hours. The pass's points are not in the
game's data, so whether a reward waits can't be known without opening it.
A finished pass is left alone: when the last view shows the track green to its end (no dark-blue part not
reached yet) and nothing left to claim, it's remembered (`data/battle_pass.json`) and the bot doesn't look
again until the next pass. A new pass starts with the first daily reset of each month; the game's
`LoadPathOfGloryReply` also says so (`monthlyReset`, or fewer claimed rewards than before), which ends the wait early.
Open the battle pass, Rewards tab, scroll to the first milestone, then step right to the
last. A milestone is reached when its hexagon on the track is green; each reached reward (golden pass
above the track, free below) without a green tick is pressed, confirmed by the server. Challenges count
by themselves.

### Event prizes
Every 2 hours, and 5 minutes after each daily reset (monthly passes and leaderboard prizes arrive as mail then):
1. Mailbox (leaderboard event prizes and other rewards arrive as mail): opened only when the server's
   mail list has unclaimed rewards (or no list has arrived yet). Click each mail whose row has the yellow "!"
   (a claimed mail stays in the list, darker and without it) and press its green Claim.
2. Events window: each active event with a red bell is opened; if it has a Challenges tab, press the
   green claim of each finished challenge.

### Open chests (bag)
Every hour: open the bag (key B), Chests tab. While a cell holds something: click it; in the chest's window press
the rightmost green button (one chest, or all of that kind), confirmed by the server's Open…Reply; close the
rewards and go on. A gear chest that brought better gear shows "New items" with an Equip button and no X: press
Equip (the game offers it only for an upgrade), then close. The log line and the run summary say what the chests
held (gear, jewels and soulstones by rarity, glyphs, and other rewards by the game's code). No green button, no reply, or rewards that won't close:
keep a screenshot and stop.

### Warfront campaign loot (map)
Claim the loot. `next_run` = the loot timer.

### War machine daily missions (map -> campaign)
1. If the server's campaign data (LoadWarfrontReply, since today's reset at 09:00 UTC) lists all five
   liberation missions done: `next_run` = next reset + 5 min.
2. Campaign -> Daily missions -> Liberation "Open". Press each green Liberate (the battle plays by itself,
   confirmed by StartCampaignBattleReply), then the rewards popup's green OK. Cards whose Liberate is still
   there afterwards were lost and are not retried this run. Drag the cards left once for the fifth.
3. Dungeon (once a day, after Liberation): Daily missions -> Dungeon "Open" (green from 70 campaign stars;
   locked: nothing to do). Press each green button under the dungeon cards (DM0, DM1 at 120 stars) and the
   rewards popup's OK, as for Liberation; "Dungeon has been cleared" cards have none. No button although the
   server lists no dungeon done today: screenshot `war-missions-dungeon-no-button`.
4. `next_run` = next reset + 5 min, or 3 h if a battle was lost.

### War machine campaign (map -> campaign)
On by default, every 3 hours. Battles cost nothing.
1. The next mission of each difficulty comes from the server: LoadWarfrontReply [1] lists the won missions per
   difficulty ({"easy": ["0", ...], "normal": ..., "hard": ...}; a difficulty's place there is its number in
   StartCampaignBattle), plus the battles won since (StartCampaignBattleReply [3] {"lvl", "dif"}). Kept from the
   message logs of today and yesterday across a restart of the bot. Unknown: open the campaign and wait for it,
   else try again in an hour.
2. A mission whose chance to win is 0% (worked out below, as the page shows it) is not fought; when that is all of them
   the campaign isn't opened. An unknown chance is fought. For each other difficulty in the server's order: choose it on the campaign map with the arrows beside its name
   (read at the top). The map opens centred on that difficulty's current mission: click it.
3. The mission window's title must read "<Difficulty> - Mission <next + 1>"; otherwise screenshot
   `war-campaign-other-mission` and leave that difficulty. Never fight another mission.
4. Fight. The server works the battle out at once and sends it whole (StartCampaignBattleReply: both squads and
   every hit); the side whose machines all reach 0 health lost. Wait out the battle and press the result
   popup's green button (in the mission window: close it, never Fight again).
5. Won: go on to the next mission (at most 10 wins a run). Lost: try again, up to "Tries per difficulty" (3)
   losses in a row, then the next difficulty. Report each result, with the smallest share of the enemy's
   health left after the losses.

The page also works battles out (`analytics/campaign.py`): the enemies follow the wiki's formula (exact in 20 logged
missions), the squad's numbers come from its battles. It shows the chance to win each next mission and the upgrades
that help most. A 0% chance stops the bot from fighting that mission; tools and blueprints are only advice, never spent.
Tools, blueprints, jewel dust and soulstone dust are counted between game loads (`analytics/purse.py`).

### War machine crews (map -> campaign -> Battle formation)
Off by default: then it runs only when asked (the Analytics tab's "Apply best crews now"). On: every hour.
1. Nothing to do unless the crew advice (Analytics) has better crews.
   Seats per machine: 4, 5 from engineer level 30, 6 from level 60. The engineer level comes from the machines'
   xp (100 engineer xp per machine level; 600 xp for level 2, 50 more per level), upgrades since the load counted.
   A machine with a crew and a free seat gets one more hero; an empty machine stays empty.
   With "Choose the machines too" (off by default): a squad machine is first swapped for a stronger owned one
   of the same kind (damage, healer, tank). Strength: the game's power rating, (10 x damage)^0.7 +
   health^0.7 + (10 x armour)^0.7, with the squad's average crew. Damage and health are measured per crew point in the battles; for a machine that hasn't
   fought (and for every armour but Goliath's), the wiki's base x 1.05 per level, blueprint level of that stat
   and rarity level, scaled by the measured machines (median). An estimate must be 25% stronger, a measured one 2%. A machine the bot can't
   name is never swapped. The incoming machine is crewed like the others.
2. Campaign: click the current mission (the map is centred on it), never its Fight button; "Battle formation"
   opens the Squad screen. Each machine has a fixed spot there and a green pencil opening "Select crew".
   Machine swaps first, in "Choose your war machines" on the right: one card per owned machine, by the game's
   code, two per row, a green tick on those in the squad. Untick the outgoing card, then tick the incoming one;
   each click is checked by the tick. It takes the free spot. More than 8 machines: stop (the list scrolls).
3. In each machine that loses heroes: click them among its "Selected heroes" (takes them off), then the
   window's Save changes. Then in each machine that gains heroes: click them among the heroes below, then
   Save changes. Last, the Squad screen's Save changes.
4. Heroes are found by their portraits, learnt from a machine's "Selected heroes" only while the crews are
   as the game loaded them (then they show in the data's order). A needed hero never seen makes the bot
   reload the game once first.
5. Success only if the machines and crews the game sends to the server (ChangeWarMachinesFormation) are the
   planned ones; otherwise the learnt portraits are dropped and the problem is reported with a screenshot. On any
   problem, close the windows without saving.

### War machines: enchant jewels (town -> Hall of heroes -> Enchanting -> Jewels)
Off by default: then it runs only when asked (the War machines tab's "Enchant now"). On: every 3 hours.
1. The enchants are the War machines tab's Jewel upgrades list, best for the dust first, following the
   machines' jobs (Machine priority). Heroes the bot has no name for yet are skipped.
2. The Enchanting tab is found by its wand picture (it moves with the hero's number of tabs); Jewels is its
   middle side tab. The hero is found by the name above it, with the arrows beside it: the list does not
   wrap, so right to its end, then left.
3. The jewel's row is found by what it raises (damage / health / armor of the war machine), scrolling the list
   for the lower rows. It is clicked only if its cost matches the plan (each level has its own price), it does not
   need a higher rarity, and its button is green. A grey button (too little dust) ends the run quietly: the
   dust waits for the best enchant rather than going to a lesser one.
4. Each enchant must come back from the server (EnchantJewelReply, same hero and jewel) before the next one;
   anything else stops the run with a screenshot. At most "Enchants per visit" per run.
5. "Upgrade now" beside a jewel makes that one enchant with the same checks, whatever the plan's order, and only
   if the jewel still has the level it had when asked. Paused: it waits for Resume. This is the pattern for upgrades
   on request of any kind: an order (`analytics/enchants.py`) goes to the task whose `upgrades` names its kind.

### Engineer tools (town)
Claim the tools. `next_run` = the engineer timer.

### Alchemist experiments (town)
Config `resource_type`: list of 0 = Dragon blood, 1 = Strange dust, 2 = Exotic coin. If empty, the task
turns itself off.
1. For each of the 3 experiment slots: if the free speedup is offered (the orange button reads only "Free" and
   shows no gem), use it and wait for `DoExperimentSpeedUpReply`; if claimable, claim. If a timer is inside the free
   window and no free button was found, save a screenshot (`alchemist-no-free`).
2. Keep only configured resources whose quantity covers the experiment's cost (shown on the slot's start
   button, e.g. Strange dust 40, Exotic coin 1250 — "more than 0" is not enough). If none remain:
   `next_run = now + 1h`, stop.
3. Start an experiment for each remaining resource whose slot is not already running.
5. `next_run` = the earliest end time among the configured slots minus 50 s: an experiment's button turns into
   an orange "Free" only in its last minute or so (free with 33 s and 41 s left; nothing free with 2:01 left). If no
   timer can be read, `now + 1h`.

### Firestone research (library)
The library has several trees (Tree I, II, III … switched by the arrows at the top); each is wider than
the screen and scrolls sideways. The library reopens on the tab used last; the gold ring around a tab's icon says
which one is open, and on Meteorite the bot presses Firestone first. A talent is locked (grey) until the one before it in the tree reaches a
level (see the wiki's unlock needs); maxed talents are light blue, running ones gold, researchable ones deep blue with a level bar.
1. Claim finished research in every slot; use the free speedup on any slot that offers it.
2. While a research slot is empty (both slots are kept busy):
   1. With priorities set (`priority`: research kinds, most wanted first, one list for every tree), rank
      the tree's researches from the game's own list (`LoadFirestoneResearchReply`: the tree, numbered
      from 0, and its levels in the wiki's order, firebot_web/data/firestone_research.json). Each
      priority in turn: the research itself when its column is open, else the researches holding back
      the first locked column on the way (every research of the column before must have the level the
      wiki names). The game sends that list only now and then, so every research finished since
      (claimed, or ended by a free speedup) adds one level to its kind (the kind each slot runs comes
      from the list and from each start reply). After a restart of the bot the list and the researches
      finished since come back from the message logs of today and yesterday. A research kind the index
      has no number for is learned the first time the bot starts its card read by name (the game's start
      reply names the kind; data/research_ids.json). Read each researchable card's name off the screen and
      take the best-ranked one.
   2. Otherwise, or when no ranked card is researchable: scroll the tree shown to its left end, then step
      right to its end; take the first researchable talent (left to right, top to bottom) whose preview
      offers the free green Research.
      A start the game doesn't confirm within 8 s may have worked all the same: try no other card, look again in
      5 minutes.
   3. If the tree has none, go back to Tree I and try each tree in turn. A tree not unlocked yet answers
      "You need to complete tree … first": close it and stop.
   4. If nothing could be started (everything locked, maxed or running), stop.
3. `next_run` = the earliest slot end time minus the free window.

### Guardian: Ankaa early in a run (magic quarters)
Config `switch_stage` (1300), `late_guardian` ("strongest", or the game's number of a guardian: 0 Grace, 1 Vermilion, 3 Azhar; Ankaa
is 2. The saves number them so, not in the order of the portraits, Vermilion, Grace, Ankaa, Azhar). Decided from the game's own data (stage and
`curGuardian` in its saves), checked every few seconds without touching the screen; the Magic quarter opens only
when a switch is due.
With `follow_pace` (on), when to hand over follows Ankaa's damage instead of `switch_stage`: the game's saves
say how many seconds each stage took; the late guardians' time per stage is learned per 50 stages from the last
3 runs (jumps faster than 1.5 s a stage are offline progress, not climbing). From stage 200 on, Ankaa hands
over when her last 5 minutes took over 1.1 times the late guardians' time at that stage, or when she has been
on one stage for 3 minutes. Where nothing was learned she stays. Once she has handed over, the run never goes
back to her (remembered across restarts); a new run starts with her again.
1. Stage below `switch_stage` (or, following her pace, a new run) and Ankaa not active: show Ankaa, press **Set active**.
2. From `switch_stage` on (or when she falls behind) and Ankaa active: show Vermilion, Grace and Azhar, read each one's damage (Main
   attributes), and set the highest active (or the configured guardian).
3. Then on the main screen buy the guardian's card (6th on the bottom bar) in "Upgrade max" mode, if the gold
   pays for it; the upgrade button goes back to its previous mode.
4. A guardian that can't be chosen (locked) or a screen that can't be read: screenshot, and no more tries this run.

### Guardian training (magic quarters)
Config `guardian_index`: 0 = Vermilion, 1 = Grace, 2 = Ankaa, 3 = Azhar (default 0). `use_strange_dust`
(default false).
1. Pick the configured guardian if it is unlocked; otherwise the first unlocked guardian in order 0–3.
2. Select it and press **Train**.
3. If `use_strange_dust`: press **Enlightenment** as long as it can be pressed.
4. Close any "guardian locked" popup. `next_run` = the training timer.

### Oracle rituals (town, level 200)
Claim every finished ritual, then start every available ritual. `next_run` = the first running ritual's
timer, otherwise the "next ritual" timer.

### Temple: new run (prestige)
- Off by default. Never before `min_run_hours` (default 1) into the run; the run's start comes from the game's data.
- `slowdown` on (default): wait until the run's best stage has not risen for 10 minutes (from the game's messages,
  no trip). Then open the temple's Empower popup every 15 minutes, read the offered gold gain, close it, and keep the
  reading. Empower when the last ≥25 minutes grew log10(1 + gain) by less per hour than the run has on average
  (gain ÷ run time), and the gain is at least `min_gain_percent` (default 50). With fewer than two readings 25 minutes
  apart it only measures. At `max_run_hours` (default 8) empower if the gain reaches the minimum, growing or not.
- `slowdown` off: empower as soon as the gain reaches `min_gain_percent`, checking every 30 minutes.
- Never on an unreadable gain or a grey button; only the plain green "Empower now" (never the 2x one), then Confirm.

## 3. Fillers

### AutoUpgrade
- Config `slots`: cards along the bottom bar, left to right (0–6). `interval_seconds`: pause between bursts.
- Spend the gold in two passes, each time on the cheapest affordable chosen card: first in "Upgrade x100"
  mode (100 levels a click: the bulk), then in "Next milestone" mode (what is left), until nothing is
  affordable. An unreadable price puts the card last, never leaves it out. A burst lasts at most 30 s; if
  time ran out first, the next burst follows at once; otherwise after `interval_seconds`. The scheduler wakes up for it whatever the
  check interval is.
- Early in a run (for `max_minutes_after_empower` minutes after an empowerment, default 15; 0 = never),
  gold grows so fast that a hero can take thousands of levels at once: put the button in "Upgrade max" mode
  instead and click every chosen card that can be paid, once per round.
- Stop at once if the main screen is covered (a popup).
- After every upgrade round, whether or not it bought anything: if the run is farming below its boss (a
  forward arrow shows right of the stage bar after a lost boss fight), press the arrow to fight the boss
  again, at most every 3 minutes.

### AutoSkill
- Config `combo_sequence`: up to 10 steps, each 1, 2 or 3 (the hero skill buttons). Default "1".
- Press the buttons in order, forever. Before each press, wait up to 60 s for that button to be ready; if it
  never is, skip it. Wait 1 s after each press.

## 4. Settings summary

| Key | Default | Range |
|---|---|---|
| `scan_interval` | 5 | 5–3600 s |
| `max_task_runtime` | 120 | 10–3600 s |
| `free_speedup_seconds` | 170 | 0–180 s |
| `interaction_delay` | 1.0 | 0.5–5 s |
| per task `enabled` | false | |
