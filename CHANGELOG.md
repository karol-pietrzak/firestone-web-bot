# Changelog

What changed in each version of Firestone Bot. Download the newest from the [releases page](https://github.com/karol-pietrzak/firestone-web-bot/releases).

## 0.63.0 — 2026-12-31

### Added
- War machines tab, Jewel upgrades: an "Upgrade now" button beside "can afford". It enchants that one jewel, even when another comes first in the list, and nothing else. It works with the automatic enchanting switched off too.

## 0.62.5 — 2027-01-01

### Fixed
- Firestone research: when the library opened on the Meteorite tab, the bot could take it for the Firestone tab, find nothing to do and leave, so research waited until you switched the tab yourself. It now sees which tab is open and switches to Firestone.
- Firestone research: if the connection dropped just as a research started, the bot kept trying other researches for minutes although both slots were busy. It now stops and looks again 5 minutes later.

## 0.62.4 — 2026-12-30

### Fixed
- Warfront: from campaign level 20 the bot no longer recognised the campaign screen, so the daily liberation and dungeon missions and the campaign loot failed ("Screen 'warfront' did not open"). The campaign level no longer matters.

## 0.62.3 — 2026-12-29

### Fixed
- Map missions: some missions could stay waiting with squads free after you zoomed the map in just a little. The bot took the map for fully zoomed out, so it couldn't find the places it had learned. It now notices the smallest zoom and zooms out first.

## 0.62.2 — 2026-12-29

### Improved
- War machines tab, upgrades that help most: every machine is listed. Steps that wait for a higher machine level come last and say which level they need, for example Goliath to Epic at level 100. Machines outside your squad are marked "on the bench".

## 0.62.1 — 2026-12-29

### Fixed
- War machines tab, campaign: a mission you had just won could still show as the next one until the game loaded again.

## 0.62.0 — 2026-12-29

### Improved
- War machines, campaign: the bot no longer fights a mission your squad has no chance to win (0% on the War machines tab). It starts again by itself when your machines are strong enough.
- Resume: the bot starts at once, even if you have just been playing. Before, it could say "you are playing" and wait 10 minutes. It keeps going until you have left the game alone for 10 minutes; after that, playing makes it wait again.

### Fixed
- War machines: every machine's rarity was shown one step too low (a Rare machine as Uncommon), so the next upgrade had the wrong name, price and level. For example, Uncommon to Rare showed 10,000 tools instead of 51,000 and machine level 50, and Rare to Epic showed 51,000 instead of 180,000 and level 100. This is right now in Analytics, Knowledge and the Campaign advice.
- War machines tab: tools and blueprints are counted as you earn and spend them. Before, the tab showed what you had when the game last loaded, and after the daily reset it could show nothing.
- Jewel dust and soulstone dust are counted the same way. Before, dust you earned was missing until the next load, and some enchants were subtracted twice, so the jewel upgrades could show 0 dust.
- The campaign win chances now use the right ability chance for each machine's rarity.

## 0.61.0 — 2026-12-29

### New
- Knowledge tab: three new sections from the community wiki. Map missions (duration, squads, rewards, honor and what unlocks each kind), Map ranks (all 40) and Campaign (how strong the enemies are in your next mission of each difficulty, and what campaign stars unlock). What you have reached is marked.
- Knowledge → War machines: each machine's ability and milestone effect, your level and rarity, how machines grow, and what each rarity costs.
- War machines tab → Campaign: your chance to win the next mission of each difficulty, and the upgrades that would help most, with their cost and when you can afford them. The bot works the battles out with the game's own rules. It only advises: it spends no tools or blueprints.

### Improved
- War machines tab → Machines: blueprints show the highest level they can have now, for example 40/55.
- Analytics → the gear power goal moves on by itself: after Titan missions come Shadow, then Sacred missions.

### Fixed
- Analytics → War machines is back. The card with every machine's rarity, blueprints and crew had been hidden since 0.56.0. It now shows each machine's level too.

## 0.60.9 — 2026-12-29

### Improved
- Analytics → Goal: next map rank: the table is complete. All 40 ranks now have their name, honor needed, missions, silver missions and honor effect, from the wiki. Before, ranks 3 to 5 had no honor, and the ranks after Conqueror had question marks and guesses.
- War machines tab → Machines: a machine's strength is now the game's own power rating, which adds up damage, health and armour.

## 0.60.8 — 2026-12-29

### Improved
- War machines tab → Machines: health and armour blueprints are shown next to the damage ones, and they count. A machine's strength is now its damage and its toughness (health and armour) together. Before, only damage counted, so a tougher machine looked no better than a fragile one. The advice on which machines to use, and the swaps when "Choose the machines too" is on, follow the new strength.
- Blueprints you upgrade show in the table at once, without refreshing the data.

## 0.60.7 — 2026-12-29

### New
- Map missions: the bot gets the next set of missions early when that is free. When every mission is done, the map shows a button for new missions above the timer. It costs gems until the last 3 minutes, then it says "Free". The bot now comes back for that moment, presses it and starts the new missions. It never presses the button while it costs gems.

## 0.60.6 — 2026-12-29

### Fixed
- The Oracle's daily gift is claimed after the bot restarts too. The game sends the Oracle's data only now and then, so after a restart the bot didn't know the gift was waiting. On 12-28 it skipped the gift, and you took it yourself at 11:15. The bot now reads the last claims from its message logs.
- Molly gets her name. The bot couldn't read her name in her hero window, so she showed as "Hero 18", for example in the war machine crews. Every hero you own now has a built-in game code. A new hero whose name can't be read is recognised by class, attack style, specialization and resource, the four labels in the hero window, matched against the game knowledge.

## 0.60.5 — 2026-12-29

### Fixed
- The Special map missions card on the Bot tab no longer says the bot checks the map every 5 minutes. Since 0.53.4 those missions come with each fresh set of missions, need one free squad and wait until taken, and the card now says so.

## 0.60.4 — 2026-12-28

### Fixed
- The map mission west of the Trinity Islands (bottom left) is started again. The map no longer moves to the right, so the fix from 0.60.1 stopped working. The bot now opens the pin in the raised view, where it shows just right of the list of running missions.
- After the bot restarts, it still knows which map missions wait and which run. The game sends that list only every 6 hours. Until then, the bot used to look for every pin again and never said when a mission couldn't be started.

## 0.60.3 — 2026-12-28

### Fixed
- The map rank is recognised when its name is misread by a letter (for example "Vanguisher" for Vanquisher), so the Analytics rank forecast keeps working.

### Changed
- The honor needed for ranks 8 and 9 comes from the game now (22,100 and 31,100 in total) instead of an estimate.
- The rank forecast knows rank 9, Conqueror, from the game's Rank List: 9 squads, up to 26 missions, honor effect +250,000%.

## 0.60.2 — 2026-12-28

### Fixed
- The bot reconnects on its own after the game's Chrome window is closed. On a Mac, Chrome keeps running with no window, and the bot kept failing with "Browser context management is not supported". It now opens the game in a new window and carries on.

## 0.60.1 — 2026-12-28

### Fixed
- Map missions near the bottom-left edge of the map are started again. A mission west of the Trinity Islands stayed hidden behind the list of running missions in every view the bot looked at, so it waited for hours with squads free. The bot now also looks at the map moved to the right.

## 0.60.0 — 2026-12-27

### Added
- The bot now plays the war machine campaign. Every 3 hours it tries the next mission of each difficulty (easy, normal, hard, and any new one the game adds). After a win it goes on to the following mission. After 3 losses in a row it waits for the next visit, when your machines are stronger. Battles cost nothing. You can turn it off or change the number of tries under War machines: campaign.
- The bot knows a battle's result as soon as it starts: the game's server works the whole battle out at once. The activity log says how close each lost battle was, for example "the enemy kept at least 18% of its health".

## 0.59.1 — 2026-12-27

### Fixed
- Firestone research keeps following your priorities after the bot restarts. Today, after the 12:42 update, it forgot the research levels and started Guardian Power and Rage Heroes instead of Tank and Healer Specialization, which unlock Damage Specialization. The bot now reloads the levels from its message logs when it starts.
- Researches the bot doesn't have a number for yet, such as Tank and Healer Specialization, are learned the first time the bot starts one. From then on their finished levels count too, so the bot moves on once the next column opens.

## 0.59.0 — 2026-12-27

### Added
- New Knowledge tab with everything the bot knows of the game: all beasts, ancient artifacts, heroes and war machines. You can search it and show only what you own. Items you own show their level, rarity, today's bonuses and picture.

### Changed
- Very large numbers use the game's short form, such as +5.3e14% or 3.6e7%. Totals are still worked out from the exact values.

## 0.58.0 — 2026-12-27

### Added
- The bot now has built-in game knowledge: all 30 beasts, all 63 ancient artifacts and all 38 heroes, taken from the community wiki. Bonuses are worked out from each item's level and rarity, so after a level-up nothing has to be read off the screen again. The bot still takes each item's picture once and reads only content the knowledge doesn't list yet.
- Names and values no longer depend on reading the screen. For example "1er of the great phc" is now Feather of the Great Phoenix, and Winter's Thorn's health bonus shows its real 35,719,611% instead of a misread 3.67%.

### Fixed
- Bonuses by stat and Heroes to develop now combine bonuses the way the game does: percentages multiply, they don't add up. Very large totals show as a multiplier, such as ×5.3T.

## 0.57.1 — 2026-12-26

### Changed
- Heroes to develop now lists, under each stat, every beast and artifact that adds to it, with its picture and value, instead of hiding them in a tooltip.
- Bonuses by stat shows which heroes each stat helps, with their faces, and each beast and artifact with its picture. Every stat has its icon.

## 0.57.0 — 2026-12-26

### Added
- Heroes to develop shows each boosted stat's total for every hero, such as "Mana heroes +114,820%". Hover a total to see the beasts and artifacts behind it.
- New Bonuses by stat section on the Analytics tab. It adds up every bonus of your beasts and artifacts by stat, says who the stat helps, and lists which beasts and artifacts it comes from.

### Fixed
- Rage heroes bonuses no longer count for ranged heroes. The bot mixed up "rage" and "ranged", so energy heroes with a ranged attack were listed as boosted by them.

## 0.56.2 — 2026-12-26

### Changed
- When the special map missions event is over, its card moves into a new Archive section at the bottom of the Bot tab. It is folded there out of the way, and comes back to the top when the event runs again.

### Fixed
- Firestone research with priorities now moves on to the next column as soon as it opens. The game sends its research levels only now and then, so the bot used to go on with old levels: today it kept raising Precision after Magic Spells had already opened. It now counts every research that finishes.
- Fist Fight, Precision and Magic Spells are now recognised by the bot when it plans research.

## 0.56.1 — 2026-12-26

### Changed
- War machines now show their real names: FireCracker, Aegis (was "Golden horned"), Curator, Sentinel (was "Healer (green crystal)") and Talos, matched by their pictures. So every machine you own now has a kind and a strength on the War machines tab. Your saved machine priority keeps working, old names included.
- All 13 war machines' base stats are known. The 5 you don't own yet (Earthshatterer, Fortress, Harvester, Hunter, Judgement) show as "War machine" plus a number until they are matched too.

## 0.56.0 — 2026-12-26

### Added
- War machines tab → Machines: every war machine you own with its kind, level, damage blueprints and strength, and whether it belongs in the squad. A machine that hasn't fought is estimated from its level, damage blueprints and rarity; one the bot can't name yet shows the most it could be.
- Settings → War machines → "Choose the machines too" (off by default): before changing the crews, the bot swaps a machine in the squad for a clearly stronger one of the same kind that you own, then crews it. What the game saves is checked as always; on any problem nothing is saved.

## 0.55.0 — 2026-12-26

### Changed
- Settings: each group of tasks now has its own tab instead of a folding section, and every task's options are shown straight away. Each tab shows how many of its tasks are on.
- Firestone research order: drag a research from the list on the right into the order, where you drop it. Drag within the order to move one, and back to the right to remove it. A filter box finds a research quickly; clicking one on the right still adds it last.

## 0.54.4 — 2026-12-25

### Fixed
- War machine crews: a machine whose whole crew moves to other machines is left empty for a moment, and the game then shows a "Select crew" button instead of its pencil. The bot didn't know that button and stopped ("no crew button"). It now uses it.

## 0.54.3 — 2026-12-25

### Fixed
- War machine crews: after taking a hero off a machine, the next hero slid under the mouse, and the game drew that card highlighted, so the bot didn't recognise it ("hero not found"). The mouse now rests on an empty part of the window after each click.

## 0.54.2 — 2026-12-25

### Fixed
- War machine crews with 5 seats: in a machine's crew window the "Selected heroes" row starts further left, so the bot didn't find the first hero there ("hero not found"). It now places the row by the number of seats.
- War machine crews: several heroes the bot has never seen can now go onto the same machine together (it used to learn only one new hero at a time). They are the cards no known portrait matches; what the game saves is checked as always.

## 0.54.1 — 2026-12-25

### Fixed
- War machine crews with 5 seats: the crew rows on the Squad screen are wider, so the green pencil that opens a machine's crew sits further right, and the bot missed it ("the crew window did not open"). The bot now looks for the pencil along the row. Nothing was changed in the game when it failed.

## 0.54.0 — 2026-12-25

### Added
- War machine crews follow the engineer level: a machine takes 4 heroes, 5 from engineer level 30 and 6 from level 60. The bot works out the engineer level from the war machines' experience, including upgrades made since the game loaded, and fills the new seat on every machine that has a crew. The War machines tab shows the engineer level and the number of seats.

## 0.53.4 — 2026-12-24

### Changed
- Map missions: the bot no longer looks at the map every 5 minutes for special (Mystery) missions. They come with the fresh set of missions every 6 hours, like the others, so the bot checks when that set arrives and when a squad comes back.

## 0.53.3 — 2026-12-23

### Fixed
- Special map missions (World Domination event) are taken now. They turned out to be ordinary missions, "Mystery mission" with a gift pin, that need one free squad and stay on the map until taken. While the event runs, the bot looks for them first whenever a squad is free and starts them before any other mission. With every squad out it no longer opens missions to look for them, and it no longer saves the "map-special-candidate" pictures.

## 0.53.2 — 2026-12-23

### Fixed
- Map missions: with no squad free while a special mission waits, the bot no longer opens the other missions it knows when it looks around the map (0.53.1 still did).
- Map missions: the first time it looks for a special mission it can't take, the bot saves a few of the previews it opened (logs/shots, "map-special-candidate"). The special mission's window hasn't been seen yet; these show which button takes it.

## 0.53.1 — 2026-12-23

### Fixed
- Map missions: when the last free squad went out while a special mission was waiting, the bot went on to open every other mission on the map, only to read "You do not have enough squads" each time. Now, with no squad free, it opens only the special mission.

## 0.53.0 — 2026-12-23

### New
- Firestone research priorities: Settings → Firestone research → Research first. Pick the researches you want most and put them in order. The list is the same for every tree. The bot takes the highest one it can. When that one is still locked, it first researches what unlocks it, so every research in the column before it reaches the level it needs. Researches not on the list follow, left to right, as before.
- The bot knows every Firestone research tree: Trees 1 to 21 and the repeating A, B and C, with each research's max level and what each column needs to open. It comes from the community wiki.

## 0.52.1 — 2026-12-23

### Fixed
- The app now remembers what you pick on its page after a restart: the rows shown in Day by day, its layout (days as rows or columns), folded cards and the upgrade focus. Until now they went back to the defaults every time the app started. They are kept with the bot's data, like its settings (data/ui_prefs.json), so the app's window and a browser show the same choices.

## 0.52.0 — 2026-12-23

### New
- Special map missions (World Domination event): the short missions with a gift pin that appear at random moments. While the event runs, the bot looks at the map every 5 minutes and takes them first, with the free speed-up when the mission offers one (this works even with every squad out).
- Bot tab → Special map missions: how many appeared, how many the bot took, how many you took, and how many were missed.

### Fixed
- Map missions: a new mission list the game sends by itself is no longer ignored. Missions in it, like the event's special ones, were never looked for.

## 0.51.0 — 2026-12-23

### New
- Runs chart: a forecast. The trend of your last 10 runs carries on as a dashed line for 5 more runs, with how many stages a day it means. Hover a forecast point for its date and stage.

### Fixed
- Runs chart: hovering a run no longer hides the runs next to it. The details now open under or over the point, not beside it, so the newest runs can be checked too.
- Experience gained: a misread size of the current level (12,555 read as 32,555) no longer counts. A level's size is the one read most often on it.

## 0.50.1 — 2026-12-22

### Fixed
- Runs → experience gained: the experience bar on the profile couldn't be read when it was mostly filled (the numbers over the green part were misread). It reads now.

## 0.50.0 — 2026-12-22

### Added
- Analytics → Runs: experience gained in each run, with experience per hour and when it was measured. The game doesn't send your level's experience, so the bot reads it off your profile every 30 minutes and right after it empowers. A * means the readings missed part of the run. A run without two readings shows it as unknown.
- Settings → The run and heroes: "Level experience: measure it per run" (on by default).

## 0.49.1 — 2026-12-22

### Fixed
- Map missions: when a press on a mission's pin opened nothing, the bot forgot where that mission was and then kept missing it, so one mission could wait for hours with a squad free. Now it waits a moment and presses once more before giving up on the place. It never presses again when a mission window opened late.
- Map missions: when missions still wait with squads free, the log also says how many pins the bot opened that had no free Start.

## 0.49.0 — 2026-12-22

### Added
- Analytics → Team: under each hero's gear, the war machine they crew and the bonus they give it (damage, health, armor), then their jewels and soulstones as chips in the rarity's colour with level / max. Hover a chip for its effect.
- Analytics → War machines: every machine with its rarity, experience, blueprint levels, crew and the crew's bonus. The game doesn't send a machine's level, so only the experience shows. A machine the bot doesn't know by name yet shows its number.

## 0.48.2 — 2026-12-22

### Fixed
- Guild expeditions after a restart of the app: the bot now reads the last renewal from today's and yesterday's game messages. Before, it knew the time only when the game next sent it, up to 6 hours later.

## 0.48.1 — 2026-12-22

### Fixed
- Guild expeditions: new ones arrive every 6 hours, but the bot sometimes came back up to 2 hours later, because it read the renew timer off the screen and could misread it. It now takes the time from the game's own messages and checks a minute after new expeditions arrive. With nothing running and no expeditions waiting, it no longer opens the guild just to look.
- The game's own 6-hourly request for new expeditions no longer counts as you playing, so it doesn't make the bot wait 10 minutes.

## 0.48.0 — 2026-12-22

### Added
- Analytics → Day by day: **Days as rows** turns the table round, one row per day and one column per stat (**Days as columns** turns it back). The choice is remembered. "Choose rows" is now **Choose what to show**, as it picks columns in that view.

## 0.47.1 — 2026-12-22

### Fixed
- The "Update to …" button in the header seemed to do nothing while the new version's download was still being built. It now shows the update card at the top of the Bot tab and asks GitHub again; the card has a **Check again** button, and the panel checks by itself every 5 minutes until the download is there.
- Help → App version: **Update now** sits next to **Check now** whenever a new version is out (greyed out, with the reason, until its download is ready).
- The update card's text was half translated in some languages.

## 0.47.0 — 2026-12-22

### Added
- Every card in Analytics, War machines and Help folds away: click its title or the arrow beside it. The panel remembers which cards you folded.
- Analytics → Day by day: **Choose rows** picks which rows the table shows (**Show all** brings them all back). The choice is remembered.

### Changed
- Analytics: the "Levels this run" chart is gone.

### Fixed
- Analytics was wider than the window since Day by day arrived, so the whole tab scrolled sideways. A wide table now scrolls inside its own card.

## 0.46.0 — 2026-12-21

### Added
- Analytics → Day by day: one column per day for the last 7 days. It shows your level, best stage, runs and firestones gained, how much hero damage and gold grew against the day before, your honor, void crystals, jewel dust, soulstone dust and strange dust, beasts, artifacts, guardians and war machines, and how many enchants, trainings and upgrades were made. Materials are what the game sent at its last load that day; a day without a load shows "–".

## 0.45.8 — 2026-12-21

### Fixed
- Run summaries called every map mission speed-up a "gem speed-up", even the free ones the bot presses in a mission's last minutes. The row is now just "speed-ups" and also counts research and Alchemist speed-ups. The bot still only presses free ones.

## 0.45.7 — 2026-12-21

### Changed
- Analytics → Team: the hero cards no longer show the level and the next ×2 milestone of the current run. They change every few minutes and the Bot tab already shows the level. The cards keep the share of party damage and the gear.

## 0.45.6 — 2026-12-21

### Changed
- The page uses more of a wide window. The Bot tab is up to 1600 px wide; Analytics, War machines and Messages are up to 1800 px.
- Analytics: the account boxes fill the row, the five party heroes sit side by side with room for their gear notes, and the bench shows two heroes per row on a wide screen.

## 0.45.5 — 2026-12-21

### Changed
- Easier to read in the light look: grey notes, orange labels, the "paused" mark and green ticks are a little darker, so they stand out properly against the cream background.
- Rarity colours on gear, jewels and chips are a shade deeper so their white text is readable. Mythic and the lighter rarities now use dark text.
- Analytics: your party gets a row of its own under the account numbers instead of stretching every box.
- The "?" buttons are a little bigger and easier to hit.
- If your system is set to reduce motion, the page doesn't animate.
- Screen readers now name every setting, the machine job lists and the message filter.

### Fixed
- Messages: the time and size of each message were drawn in large orange boxes. They are plain text again.

## 0.45.4 — 2026-12-21

### Fixed
- Map missions: the fix in 0.45.1 didn't work for the first new missions after the app restarted, so they waited for the next planned visit (at 4:10 they came and were started at 4:28). Now they start at once then too.

## 0.45.3 — 2026-12-21

### Fixed
- When a run stops moving on its last stage, the bot reloads the game once to rule out a frozen game. If the run is still on that same stage after the reload, it no longer reloads again, not even after the app restarts. Last night it reloaded twice on stage 2341 for nothing.

## 0.45.2 — 2026-12-21

### Fixed
- During an event the game asks the server for the event currency every few minutes by itself. The bot took that for you playing and waited, so it stopped doing anything from 1:34 at night. It now knows the game does this on its own.

## 0.45.1 — 2026-12-20

### Fixed
- Map missions: new missions now start as soon as the game gets them. The game brings a fresh set every 6 hours, and the bot used to wait for the end of a running mission first, sometimes over half an hour.

## 0.45.0 — 2026-12-20

### Changed
- A new look for the whole page. It uses warm colours with an ember-orange accent, a light and a dark version that follow your system, and fewer boxes and lines. Long explanations sit behind a small "?" you can open.
- Bot tab: the top now shows what the bot is doing, what comes next, your level and stage, and a timeline of the next 3 hours with every task on it. Tasks in the queue have small icons.
- Runs: a chart of the best stage of each run sits above the list. The list shows the main columns and the 10 newest runs. Buffs, milestones and peak gold are in each run's details.
- Settings save as you change them, so there's no Save button any more. Tasks are grouped (missions and timers, daily rewards, war machines, the run and heroes), and each group shows how many of its tasks are on.

### Fixed
- Languages: log lines such as "… next at 20:32 (after what you did in the game)", "paused between tasks" and the start-up and error messages are now translated too.

## 0.44.0 — 2026-12-20

### Changed
- Free pickaxes: the bot no longer opens the guild market just to count them. The game already tells it how many are waiting and when the last one came, and a new one comes every 96 minutes exactly. So the bot goes only when your "Claim when at least" number is reached. Before, 58 of 66 visits found too few.
- Quests: once every quest the game listed since the daily reset has been claimed, the bot stops opening the quest window until the next reset. Before, it looked every hour, all evening and night, with nothing left to claim.

## 0.43.5 — 2026-12-20

### Fixed
- Languages: much more of the page now follows the language you pick. Dates and times are written the way your language writes them. The Runs details (what the bot did, what the chests held), the Analytics notes, the war machine notes, some settings help and a few log lines are translated too. They had been left out because the list of texts to translate skipped them. Rank names on the map goal stay as the game writes them: "General" had become "Ogólne" in Polish. After you change the language, the Runs and Analytics are redrawn straight away.
- Daily rewards: the bot now comes back just after the daily reset (10:00) and no longer checks every 6 hours in between, because nothing new appears before the reset. It still tries again after 6 hours if the box or the Oracle's gift was waiting but couldn't be claimed.

## 0.43.4 — 2026-12-20

### Fixed
- Runs: a run that ended shortly after the bot started could go missing from the Runs list. You empowered two minutes after a restart, and the bot took the new run as the first one it knew. Now every empowerment it sees also adds any finished run from the logs that the list is still missing, so today's 02:35–08:00 run appears.

## 0.43.3 — 2026-12-20

### Changed
- Tavern: no more trips just to look. The bot already knew how much beer there is, but it also looked twice a day just in case, and again after every restart. Now it remembers the beer count across restarts. The game resends the exact count at every load and daily reset, so the bot goes only when there is enough for a trade, or in the rare case the count hasn't been refreshed for 12 hours.

## 0.43.2 — 2026-12-20

### Fixed
- The bot no longer hangs when Chrome stops talking to it. Tonight at 05:21 Chrome stopped passing on the game's messages while the connection still looked open, and the bot waited over an hour for a reply, doing no tasks. Now, after 10 minutes without a single message from the game, it drops that connection and connects again. Chrome and the game keep running.

## 0.43.1 — 2026-12-19

### Fixed
- War machine crews: a hero who has never sat on a machine (Kramatak, here) can now be put on one. The bot learns heroes' faces from a machine's crew, so it never saw his, and the crew change failed every hour since yesterday evening. Now, when every other free hero's card is known, the one card left is his.

## 0.43.0 — 2026-12-18

### Changed
- Next upgrades: gold now counts the same as damage. ×2 gold from a Ring or a gold soulstone counts as much as ×2 damage. Before, gold was counted as only the hero levels it buys (×2 gold about +21% damage), so Rings were almost never suggested. With your gear, Rings now come right after the two best Wrists.

### Added
- Next upgrades: a filter above the plan, **Damage + gold**, **Damage only** or **Gold only**, for gear and soulstones. The page remembers your choice.

## 0.42.1 — 2026-12-18

### Changed
- Map rank goal: rank 8 is now known. It's **Vanquisher**: 8 squads, 24 missions, honor effect +50,000% (Hero has +10,000%), read off the game's Rank List. The goal card now shows it as your next rank, and that reaching it makes all main attributes from honor about 5 times higher. Since you reached Hero, the map has confirmed that Hero starts at 14,600 honor and needs 7,500, so Vanquisher starts at 22,100 honor (about 2 weeks at your current pace).

### Fixed
- The map rank goal ignores map numbers the bot misread (about 1 reading in 8 had a digit too many or too few, such as "1163 / 7500" for 163). Before, one such reading could put a wrong next-rank figure on the card until the next visit.

## 0.42.0 — 2026-12-18

### Changed
- Battle pass: once every milestone is reached and claimed, the bot stops opening the pass until the next one starts (the first daily reset of each month), or earlier if the game's data says a new pass has begun. Before, it kept looking several times a day at a finished pass.

## 0.41.0 — 2026-12-17

### Changed
- Ankaa now stays as long as she keeps up, instead of handing over at a fixed stage. The bot learns from the game's saves how fast your other guardians climb at each stage, and keeps Ankaa while the run climbs at least as fast with her. She hands over when she falls behind or is stuck on one stage for 3 minutes. In a test run she kept up to about stage 1930, where the fixed switch was at 1550. New setting **Keep Ankaa while she keeps up** (on); turn it off to use the fixed stage again.
- Beer for game tokens: the bot reads how much beer you have from the game's own data and goes to the Tavern only when there is enough for a trade, plus a check twice a day for beer from rewards. Before, it went every 4 hours.
- Battle pass: checked after each daily reset, when its challenges move, and otherwise twice a day, instead of every 3 hours. The game's data doesn't say the pass points, so a short look is still needed to know whether a reward waits.

## 0.40.2 — 2026-12-17

### Fixed
- After today's game update, the game in the bot's Chrome stuck at 90% on its loading screen on every reload, while other browsers loaded it fine. The game changed its files without changing their names, and Chrome kept using its old saved copy of the game's code with the new data. Now, when the game page has been loading for 3 minutes without the game appearing, the bot empties Chrome's cache of downloaded files and reloads once (at most every 30 minutes). You stay logged in, and the game keeps its settings.

## 0.40.1 — 2026-12-17

### Fixed
- Changes to the queue (+15, +1 h, setting a time, dragging tasks into a new order, Hold) now take effect at once. Before, while a task was running they waited until it finished, so the queue looked like it ignored them.
- Pause now stops the bot at once, even in the middle of a task, instead of letting the task finish first. The game is left as it is so you can take over, and the stopped task runs first after you press Resume.

## 0.40.0 — 2026-12-17

### Changed
- The temple now empowers when your run stops paying, not at a fixed time. The gold gain the game offers keeps rising after your stage stops climbing (one run went from +246% to +619% in half an hour on a stage it was stuck on), so a fixed "3.5 hours and +300%" often ended runs at their best moment. Now, once the stage has stood still for 10 minutes, the bot looks at the offer every 15 minutes and empowers when the last half hour added less than an average half hour of the run. The log says why at each check ("growing 0.64/h, 0.21/h on average: keep going").
- New settings under Temple: **Empower when the gain slows down** (on; turn it off for the old rule) and **Run at most** (8 h: empower then even if it still grows). "Gold gain at least" (now 50% by default) and "Run lasted at least" are now only lower limits.

## 0.39.1 — 2026-12-16

### Fixed
- 0.39.0 never got a download: its Windows build stopped on a jewel-enchanting check. On Windows, the price on a grey Enchant button can't be read, and the bot stopped there instead of noticing there wasn't enough dust yet. A grey button now means "save up" before the price is read, and the price must still match before any click. Everything in 0.39.0 below comes with this version.

## 0.39.0 — 2026-12-16

### Added
- The bot can enchant jewels. It makes the enchants listed under Jewel upgrades on the War machines tab, best for the dust first, following the jobs you picked in Machine priority. It goes to Hall of heroes → Enchanting → Jewels, finds the hero and the jewel, and checks that the level and price on screen match the plan. Only then does it press Enchant, and it waits for the game to confirm each one before the next. When the next enchant costs more jewel dust than you have, it waits and saves up for it rather than spending the dust on a lesser one.
- Turn it on in Settings → War machines: enchant jewels (it then checks every 3 hours), or press **Enchant now** on the War machines tab's Jewel upgrades card whenever it shows. It is off by default.

## 0.38.0 — 2026-12-16

### Added
- A new **War machines** tab. The crews, the jewel upgrades and the new machine priority are all here now, so the Analytics tab is shorter. Jewels are no longer one of the Next upgrades choices.
- **Machine priority**, on that tab: put your machines in the order you want with the arrows, and give each one a job: **Damage** (the strongest damage heroes) or **Sustain** (the crew that lasts longest: health, and armor against each enemy hit). The first machine picks its crew first, then the next, and so on. Press Save priority. "Let the bot decide" goes back to the bot's own ranking by measured damage.
- The jewel advice follows the jobs you pick: a machine set to Sustain gets health and armor jewels recommended.

### Changed
- The Machine order setting from 0.37.0 is now Machine priority. It still works if you typed one in, and Goliath keeps Sustain unless you change it.

## 0.37.0 — 2026-12-16

### Changed
- War machine crews now follow each machine's real strength. Until now the bot only cared about Thunderclap (damage) and Goliath (toughness), and left the other machines' crews alone. Now it measures each machine's damage in the campaign battles against the weakest enemies, like the daily missions' first fights, where enemy armour doesn't get in the way. It gives the strongest damage heroes to the machines that hit hardest per crew point. Goliath's crew is still picked for toughness. The Analytics tab shows each machine's strength next to its crew.

### Added
- Settings → War machines: adjust crews → Machine order: put the machines in your own order, best first, by name or number (e.g. "Golden horned, Thunderclap"). The first gets the strongest damage heroes. Leave it empty to let the bot rank them by what it measures.

## 0.36.2 — 2026-12-16

### Fixed
- The game flickered every time the bot looked at it. On a Retina screen, Chrome redrew the whole page at half size for a moment to make each screenshot smaller. The bot now takes the screenshot at your screen's full resolution and shrinks it itself, so nothing on screen changes, and each screenshot is just as accurate.

## 0.36.1 — 2026-12-15

### Fixed
- Oracle rituals: after claiming a finished ritual, the bot sometimes didn't start the next one. It only looked at the cards after the one it had just claimed, so if the ritual on the last card finished first (for example one you started yourself), the rituals on the earlier cards were left waiting. It now checks all four cards again until there is nothing left to claim or start.

## 0.36.0 — 2026-12-15

### Fixed
- Next upgrades counted your void crystals wrong. The game sends the balance only when it loads, and gear from chests turns into crystals without telling anyone, so the bot thought you had less than you did. It now reads the balance off the top of the Hall of heroes whenever that window is open, including when you open it yourself (a screenshot only, no clicks), and takes off the enchants made since. Next upgrades says when the balance was last seen.

## 0.35.4 — 2026-12-14

### Fixed
- The bot uses far less CPU. To tell which screen the game shows, it searched the whole picture for each screen's marker, about a CPU second every time it looked. It now looks only where each marker sits, and the picture matching no longer spreads over every core.

## 0.35.3 — 2026-12-14

### Fixed
- The alchemist now recognises its "Free" button: a big orange button with only the word Free on it, unlike the map's. It never presses the gem "Speed up".

## 0.35.2 — 2026-12-14

### Fixed
- The alchemist now comes back 50 seconds before an experiment ends, when the game offers the free claim. Its free window is shorter than the map's and the library's 3 minutes, so it used to arrive too early, find nothing free, and wait for the timer to run out.

## 0.35.1 — 2026-12-14

### Fixed
- The firestone effect is shown as the Temple of eternals shows it, as a percentage (5.132e4%), not as ×513: the same number written another way.

## 0.35.0 — 2026-12-14

### Improved
- Runs: the buff columns now show your total buffs at each run (damage, gold, firestones found, firestone effect); the change since the run before is in the run's details.
- Runs: a run's details are easier to read: sections for the run, what was done (a table of each action, how many times and how many by the bot), what the bot's chests held, and your buffs.
- Analytics → Where your buffs come from: each part opens into a full list of its items, hero by hero, with what each multiplies by and its share.

## 0.34.0 — 2026-12-14

### New
- Runs: four columns show how much each run raised your damage, gold, firestones found and firestone effect buffs, compared with the run before.
- Analytics → Where your buffs come from: hero damage, gold, firestones found and firestone effect as the game totals them, and how much of each comes from your wrists, relics, rings and soulstones, hero by hero. The rest (Firestone research, beasts, artifacts, guild, honor…) is shown as one part, because the game only sends its combined total.

## 0.33.0 — 2026-12-14

### New
- Runs: each run now shows how much your lasting buffs grew: hero damage, health and armor, guardian damage, gold, firestones found, the honor effect, the class and role bonuses, enemy and boss health, critical hits and dodge. The numbers come from the game's own stat summary, which it sends each time your best stage passes a multiple of 25. The table has a new "Damage buffs" column; click a run for the full list.

### Fixed
- The alchemist now uses the free speed-up in an experiment's last minutes, as map missions and research do. Before, it came back for the free window but only looked for green buttons, so it waited for the timer to run out.
- Next upgrades no longer says "all 0 together" when you can't afford the first enchant yet: it gives the total for the whole list.

## 0.32.2 — 2026-12-13

### Fixed
- The fix from 0.32.1, published: 0.32.1's Windows build stopped on a test that needs a browser.

## 0.32.1 — 2026-12-13 (not published)

### Fixed
- Screens opened slowly after 0.32.0, and some tasks failed with "did not open". The new 60-frames-a-second limit let only one of the game's animation loops run in each frame; now every loop runs.

## 0.32.0 — 2026-12-13

### New
- Goal: next map rank now lists every rank: the names, squads, missions and honor effects the game shows (Champion to Hero), and later ranks from a walkthrough (Conqueror at 31,100 honor; silver missions from rank 10). Each future rank has its expected date, counting the extra squad each rank brings. Honor thresholds are marked as read from the game, from the guide, or estimated, and what the bot reads off the map replaces the estimates.

### Fixed
- On a Mac the game keeps running while the displays sleep, whether idle, locked, or with the lid closed and external monitors. Chrome now keeps drawing on its own, held to 60 frames a second. "Keep the screen on" is no longer needed and is off by default. To get this, the game's Chrome has to be started by the bot (Open game).

## 0.31.0 — 2026-12-13

### New
- Analytics → Goal: Titan map missions. The game unlocks them at 5,000,000,000 gear power, and this shows the way there. Your gear power now; first the enchants with the most power per crystal, with milestones and dates at the void crystals you earn; then which items to seal (and which seal each needs) once enchanting is maxed. Gear power is worked out the game's way: 100 × 3 per rarity × 2 per level, ×1.5 or ×2.5 for tiers 2 and 3.
- Analytics → Goal: next map rank. Honor still needed, the honor you earn a day, the expected date, and what the next rank brings (squads, missions on the map, honor effect, and how much that raises your heroes' attributes). The map missions task reads your rank off the map each visit.

## 0.30.0 — 2026-12-13

### New
- Next upgrades counts gold too. Rings and gold soulstones are ranked by the damage their gold buys: gold pays for hero levels, so ×2 gold is worth about +21% damage. Damage and gold together are shown as "Progress", and gold items show their gold gain beside it.

### Fixed
- Jewels: "can afford" now means that enchant on its own, as the game's green Enchant button shows it. Before, an enchant you could pay for was marked "need more" when cheaper steps on other machines came before it. Checked against the game: Muriel's jewel levels, effects, costs and your jewel dust all match.

## 0.29.1 — 2026-12-13

### Improved
- Jewels in Next upgrades are now shown by war machine. Each machine has its job (Thunderclap deals damage, Goliath takes the hits, the healer heals with its damage), its crew, its crew bonuses, which jewels help that job, and its best next jewel enchants. Each enchant is ranked by what it does for that machine's job.

### Fixed
- 0.29.0 was not published: its changelog entry was missing.

## 0.29.0 — 2026-12-13 (not published)

### New
- Analytics → Next upgrades: what to enchant next, in large print, and the next ten enchants in the best order for what they cost. Each step shows the item's effect before and after, the cost, and running totals with a line where your crystals run out.
- The same plan for soulstones (party damage per soulstone dust) and jewels (war machine strength per jewel dust).

### Improved
- An enchant that makes a held seal raise the item's rarity now counts that jump in its gain.
- Enchant costs from level 8 up follow the game (×1.5 a level instead of ×2).

## 0.28.2 — 2026-12-13

### Fixed
- The bot no longer stalls overnight when the screen goes to sleep. On a Mac the game stops whenever the displays sleep, so the app now keeps the screen on while the bot runs. A paused bot lets it sleep, and you can turn this off in Settings → General → Keep the screen on.
- When the game stops drawing, the activity log now says so plainly instead of showing a technical timeout.

## 0.28.1 — 2026-12-12

### Improved
- Release notes and the app's "What's new" are now a short, readable list of changes; the full history is in the changelog.

### Fixed
- The Windows download is back: the 0.28.0 Windows build had failed because of the new translations.

## 0.28.0 — 2026-12-12

### New
- The app speaks Polish, Portuguese, Spanish, German, Ukrainian and Klingon; pick one in Settings → General → Language.
- Big numbers are shown with the game's letters (K, M, B, T, aa …) or in scientific notation, following the game's own setting.

## 0.27.12 — 2026-12-12

### Fixed
- Heroes whose short names are hard to read (Ina, Fini, Talia) are recognised by the portrait saved on an earlier visit.

## 0.27.11 — 2026-12-12

### New
- Team: each party card and bench row shows the hero's portrait.

## 0.27.10 — 2026-12-12

### Fixed
- Seal badges on gear now show the seals a slot really holds; items still missing a seal say "needs legendary seal" in grey.
- "Seal upgrades available" is renamed "Items waiting for a seal".

## 0.27.9 — 2026-12-12

### Fixed
- Refreshing Analytics while the bot reads your collection no longer shows an empty list or broken pictures.
- A picture taken again is shown fresh instead of an old broken copy.

## 0.27.8 — 2026-12-12

### Fixed
- Hero windows are read correctly again, and misread hero names are no longer saved, which had the bot re-reading every hero every 10 minutes.
- The "does not fit" error now says the game and page sizes.

## 0.27.7 — 2026-12-11

### Improved
- Gear tiles show a wax-seal badge in the colour the seal raises the item to, with "Legendary seal" under the tile; item names are capitalised.

### Fixed
- A game page drawn far smaller than its window is reloaded once instead of the bot failing until the next scheduled reload.

## 0.27.6 — 2026-12-11

### Fixed
- A newly read hero without a known match now gets its name in Analytics anyway.

## 0.27.5 — 2026-12-11

### New
- Gear tiles show a green +L/+M when a seal can be applied now.

### Fixed
- The collection no longer reads several beasts off the same card, and duplicates are dropped.
- New heroes get their names in Analytics, matched by their gear.

## 0.27.4 — 2026-12-11

### New
- Gear pictures taken from the hero window are shown in Analytics' gear tiles, and re-taken when an item's rarity changes.

## 0.27.3 — 2026-12-11

### Fixed
- Hero names misread by one letter (like "tna" for Ina) are corrected, and entries saved under them renamed.

## 0.27.2 — 2026-12-11

### Improved
- Collection pictures use the clean large art from each card; rarity and level are drawn from the game's data so they stay current.

## 0.27.1 — 2026-12-11

### New
- Analytics shows pictures of your beasts, artifacts and heroes, taken from your own game screens, with bonus icons.

### Fixed
- What you own is remembered across restarts, Tavern included.

## 0.27.0 — 2026-12-11

### New
- The bot learns your beasts, ancient artifacts and heroes from the game, including what each bonus means.
- Analytics: new "Heroes to develop" and "Your beasts and artifacts" views, with rarity colours taken from the game.

## 0.26.4 — 2026-12-11

### Improved
- When you do research, alchemy, oracle, expeditions, pickaxes or map missions yourself, the bot re-plans those tasks to match.

## 0.26.3 — 2026-12-11

### Fixed
- Research and alchemy timing fixed after 0.26.2 misread when slots end.
- A research slot whose timer can't be read brings the bot back in 5 minutes.
- Research Speed up is pressed only when it is free and costs no gems.

## 0.26.2 — 2026-12-11

### New
- Map missions finish early for free in their last minutes, only when the speed-up costs no gems.

### Improved
- Research, alchemy, guardians and the temple are planned from the game's data, so the bot makes far fewer needless trips.
- Once a day the bot warns, with a screenshot, when it barely recognises a screen.

### Fixed
- Locked guardians are never picked, and without Ankaa there are no early-run trips to the Magic quarter.

## 0.26.1 — 2026-12-11

### Fixed
- A saved map pin that opens no mission is forgotten and the mission looked for again.
- The main screen is recognised again after the game's 10 December redraw of the Guild icon.

## 0.26.0 — 2026-12-10

### New
- The app checks for new versions every 6 hours, shows what's new and installs the update when you ask.
- The app version is shown next to its name and in Help.

## 0.25.2 — 2026-12-09

### Fixed
- A map mission preview partly hidden by a reward tooltip is closed properly instead of a click landing on its gem Speed up.

## 0.25.1 — 2026-12-09

### Fixed
- Gear tiles no longer spill out of Team cards.

## 0.25.0 — 2026-12-09

### Improved
- Clearer main view: a status strip, queue and activity side by side, a quieter activity feed, and Settings and Help in their own tabs.
- Help has a short getting-started guide and the problem report.

## 0.24.0 — 2026-12-09

### New
- Firestone Bot is available for Windows.

## 0.23.0 — 2026-12-09

### New
- Report a problem: makes a zip with recent logs and screenshots, with your name, portrait, chat and e-mails removed.

## 0.22.2 — 2026-12-09

### Fixed
- Moving between screens waits longer for slow screens before giving up.

## 0.22.1 — 2026-12-09

### Fixed
- Quitting the app no longer crashes.

## 0.22.0 — 2026-12-09

### New
- War machines: the daily Dungeon is fought once a day after Liberation, once unlocked at 70 campaign stars.

## 0.21.1 — 2026-12-09

### Improved
- Queue: drag tasks to reorder or hold them; tasks are grouped by when they run, with a countdown and a banner while paused or while you play.

## 0.21.0 — 2026-12-09

### New
- Queue view: see tasks in the order the bot runs them, run one now, move, delay, schedule or hold it.

## 0.20.1 — 2026-12-09

### Fixed
- Chaos rift free hits are counted correctly, so the bot no longer stops after 2 hits.

## 0.20.0 — 2026-12-09

### New
- Chaos rift: the day's free hits are used after each daily reset; rift tokens are never spent.
- Scarab's game: spins while you have coins, every 3 hours, keeping your bet.

## 0.19.2 — 2026-12-09

### Fixed
- Mailbox: every marked mail is claimed in one go.
- Opening chests no longer gets stuck when the new gear window appears late.

## 0.19.1 — 2026-12-09

### Fixed
- Guardian names and the "Then use" choice now match the right guardians.
- Mailbox: every mail marked with "!" is claimed, checked 5 minutes after the daily reset when monthly and leaderboard prizes arrive.

## 0.19.0 — 2026-12-09

### New
- Tavern: beer is traded for game tokens every 4 hours.
- Scarab's game: the free Pharaoh's token is claimed once a day.

## 0.18.1 — 2026-12-09

### Fixed
- Guardian switching works at higher guardian evolutions, where the Magic quarter is laid out differently.

## 0.18.0 — 2026-12-09

### New
- Guardian by stage: Ankaa below a set stage, then your strongest guardian, upgraded to max after each switch.
- The log and run summaries say what the opened chests held.

## 0.17.1 — 2026-12-08

### Fixed
- Opening chests presses Equip on the new gear window instead of getting stuck.
- The bot finds the game again right after it reloads itself.
- The temple log shows run times correctly.

## 0.17.0 — 2026-12-08

### New
- Arcane crystal: every hour the bot hits your guild's crystal with all your pickaxes.

## 0.16.0 — 2026-12-08

### New
- War machine crews: the bot can put heroes on the machines it recommends; off by default, with an "Apply best crews now" button.

## 0.15.0 — 2026-12-08

### New
- Analytics team view: hero cards with level, next milestone, damage share and gear with what each next enchant adds.
- A chart of the party's levels and stage this run, and a list of gear changes with their effect.

## 0.14.3 — 2026-12-08

### Fixed
- Battle pass rewards are claimed with the green Claim button.

## 0.14.2 — 2026-12-08

### Fixed
- Battle pass milestones 10 and up are found, so their rewards get claimed.

## 0.14.1 — 2026-12-08

### Fixed
- A long-past map mission end no longer makes the task run over and over.

### Improved
- The log says which map missions are still waiting while squads are free, and why.

## 0.14.0 — 2026-12-08

### Improved
- Runs table: firestones gained are exact, with growth, firestones per hour, stage at empowerment, milestones and more for each run.

## 0.13.4 — 2026-12-08

### Fixed
- Map missions are collected on time instead of up to half an hour late, counting your mission-time bonus.

## 0.13.3 — 2026-12-07

### Improved
- Runs table: click a row to see what the bot did in that run.

## 0.13.2 — 2026-12-07

### Fixed
- Oracle's gifts in the bag get opened too.

## 0.13.1 — 2026-12-07

### Fixed
- Gear chests are closed properly after opening, so the other chests get opened too.

## 0.13.0 — 2026-12-07

### New
- Open chests: every hour the bot opens the chests in your bag, from gear chests to mystery boxes and Pharaoh's vaults.

## 0.12.0 — 2026-12-07

### New
- War machine crews: Analytics and the log say which heroes make each war machine strongest, based on their jewels.

## 0.11.1 — 2026-12-07

### Fixed
- The free mystery box is found in the store's Daily deals tab.

### Improved
- Claims, liberations and started missions are listed in the activity log.

## 0.11.0 — 2026-12-06

### New
- The Oracle's daily gift is claimed when it is waiting.

### Fixed
- Rituals and expeditions read their timers only on their own screen.

## 0.10.1 — 2026-12-06

### Improved
- Daily rewards are collected just after the daily reset.

## 0.10.0 — 2026-12-06

### New
- War machines: daily Liberation missions are fought.

### Fixed
- The daily reset is no longer mistaken for you playing.

## 0.9.2 — 2026-12-06

### New
- "Resume now" button and a "Wait while I'm playing" setting.

### Fixed
- The NEW HERO banner is closed instead of blocking the bot.

## 0.9.1 — 2026-12-05

### Fixed
- The store is recognised on every tab, and a "Restart needed" popup is handled by reloading.
- Failing tasks wait longer between retries, up to an hour.
- Old screenshots and logs are cleaned up.

## 0.9.0 — 2026-12-04

### New
- Quests, battle pass and event prizes are claimed, and mail is collected.

### Fixed
- E-mail addresses are hidden in the message log.

## 0.8.0 — 2026-12-04

### Improved
- Research keeps both slots busy across all trees.
- Map missions are found more reliably, and popups are closed even on a dimmed screen.

## 0.7.0 — 2026-12-04

### Improved
- Map missions are found more reliably, with each mission's place on the map remembered.

## 0.6.1 — 2026-12-03

### Fixed
- Analytics shows the names of Rickie and Yamanoth.

## 0.6.0 — 2026-12-03

### Improved
- Analytics: each hero's class, role and share of party damage come from real hero data instead of an even split.

## 0.5.0 — 2026-12-03

### New
- Messages tab: a live, filterable log of the game's server messages.

### Improved
- Page columns no longer push each other down; Runs sit across the bottom.

### Fixed
- Guardian training works in both layouts of the guardian screen.

## 0.4.0 — 2026-12-03

### Improved
- Upgrades spend all your gold: x100 first, then milestones.

## 0.3.0 — 2026-12-03

### Improved
- Upgrades buy max for the first minutes after an empowerment.

## 0.2.0 — 2026-12-03

### New
- "Run now" works for auto upgrade and auto skill, even when they are off.

## 0.1.0 — 2026-12-03

### New
- First release: a Mac desktop app that plays Firestone Idle RPG's routine for you, with a settings page.
- Upgrades heroes in bursts until nothing is affordable, buys milestones and retries the boss after upgrading.
- Temple: empowers when the game's own numbers say it pays off, with a summary of each run.
- Claims and starts map missions, expeditions, research and guardian training.
- Reloads a run stuck on the same stage for 30 minutes, unless only the boss is too strong.
- Pauses while you play; the pause and the log survive a restart.
- Analytics view with hero levels and item bonuses measured in the game.
