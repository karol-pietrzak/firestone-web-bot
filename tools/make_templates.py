"""Cut the reference images the bot recognises screens by, out of saved screenshots.

Every entry is (template name, source screenshot in spike_out/drive/, rectangle x1, y1, x2, y2) in the
game's 1280x720 coordinates. Re-run after re-taking a screenshot when the game's art changes.

Usage:
  .venv/bin/python tools/make_templates.py
"""

import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "spike_out" / "drive"
DST = ROOT / "firebot_web" / "vision" / "templates"

TEMPLATES = [
    # Screen anchors: a piece of each screen that is always there and nowhere else.
    ("screen_main", "back3.png", (1222, 266, 1256, 298)),         # Guild button icon (opaque part only)
    # The same icon as the game has drawn it since 2026-12-10 evening: 1 px higher and resampled, which
    # left the first one at 0.846, just under the threshold, so the main screen read as "lost".
    ("screen_main_alt", "main_shifted.png", (1222, 265, 1256, 297)),
    ("map_free_word", "map_preview_free.png", (898, 514, 958, 545)),   # running mission's "Free" (last 3 min)
    ("screen_beasts", "beasts.png", (262, 62, 398, 104)),           # Scarab's game > Beasts: "Beasts" title
    ("screen_artifacts", "artifacts.png", (168, 62, 492, 104)),     # Tavern > Ancient artifacts: title
    ("screen_hero", "gear_Talia.png", (785, 48, 935, 172)),         # a hero's window: Class / Attack style / ... labels
    ("screen_hall_of_heroes", "hall_of_heroes.png", (764, 6, 798, 40)),   # Town > Hall of heroes: the void crystal icon
    # Hall of heroes: the Enchanting tab's wand (unselected; the selected tab still scores 0.87). Its place moves
    # with the number of tabs a hero has (5 or 6), so it is searched for along the tab row.
    ("hall_enchant_tab", "hall_of_heroes.png", (845, 85, 885, 125)),
    ("screen_town", "after_close.png", (525, 2, 755, 36)),        # "Town - Irongard" banner
    ("screen_map", "map.png", (1105, 664, 1265, 706)),            # "Rank List" button
    # "Campaign level", never its number: with it, the screen was lost at level 20 (2026-12-30). The words move
    # with the number's width, so there are two cuts: at level 13 and at level 20.
    ("screen_warfront", "warfront.png", (72, 30, 246, 58)),
    ("screen_warfront_alt", "warfront_level20.png", (69, 30, 243, 58)),
    ("screen_mission_preview", "mission_preview.png", (540, 377, 740, 402)),  # "Mission Rewards"
    ("screen_library", "library.png", (1150, 268, 1266, 490)),    # Meteorite / Firestone side panel
    ("screen_meteorite", "meteorite.png", (1150, 268, 1266, 490)),  # same panel, Meteorite tab selected
    # "Strengthen guardian attributes": the panel sits elsewhere when the guardian shown is the active one,
    # so this is searched for anywhere (the Biography icon it replaced moves into the panel then).
    ("screen_magic_quarter", "magic.png", (757, 428, 1073, 452)),
    ("screen_tavern_menu", "tavern_menu.png", (585, 145, 695, 178)),   # Town > Tavern: "Tavern" popup title
    ("screen_tavern", "tavern_inside.png", (1165, 255, 1250, 302)),   # card game: "Ancient artifacts" side button
    ("screen_tavern_market", "tavern_market.png", (470, 160, 810, 207)),   # "Tavern's market" (beer -> tokens)
    ("screen_scarab", "scarab_game.png", (1160, 182, 1255, 224)),     # Scarab's game: "Pharaoh's vault" side button
    ("screen_scarab_market", "scarab_market_free.png", (858, 18, 908, 58)),  # its market: the scarab-shield currency icon
    ("screen_chaos_rift", "chaos_rift.png", (1150, 390, 1272, 416)),  # Guild > Chaos rift: "Competition" side button
    ("rift_free_hit", "chaos_rift.png", (603, 627, 637, 660)),      # the Hit button's cost: the free hits' moon
    ("screen_alchemist", "alchemist.png", (772, 122, 968, 158)),  # "Experiments"
    ("screen_oracle", "oracle.png", (78, 18, 232, 46)),           # "Oracle level"
    ("screen_engineer_menu", "engineer.png", (582, 143, 700, 176)),  # "Engineer" popup title
    ("screen_engineer", "engineer2.png", (58, 18, 200, 46)),      # "Engineer level"
    ("screen_guild", "guild.png", (585, 4, 695, 36)),             # "Guild" banner
    ("screen_expeditions", "expeditions2.png", (530, 32, 750, 60)),  # "Guild expeditions"
    ("screen_wm_daily", "wm_daily.png", (548, 46, 732, 80)),      # "Daily missions" popup (war machines)
    ("screen_wm_mission", "wm_mission.png", (820, 66, 1032, 116)),  # campaign mission window: "Battle formation"
    ("screen_wm_squad", "wm_squad.png", (960, 25, 1150, 78)),       # Squad: "Choose your war machines"
    ("screen_wm_crew", "wm_crew.png", (540, 12, 740, 48)),          # a machine's "Select crew" window
    ("screen_arcane_crystal", "arcane_crystal.png", (498, 48, 696, 90)),  # guild: "Crystal level" (number left out)
    ("screen_wm_liberation", "wm_liberation_done.png", (522, 30, 758, 64)),  # "Liberation mission" title
    ("screen_wm_dungeon", "wm_dungeon.png", (560, 28, 720, 64)),     # "Dungeon" title (war machines)
    ("screen_oracle_market", "oracle_market.png", (30, 308, 215, 346)),  # "Celestial chests" tab (Oracle's shop)
    ("screen_store", "market.png", (560, 40, 740, 95)),           # chest and backpack tabs: same on every store tab
    ("screen_bag_chests", "bag_chests.png", (1075, 38, 1160, 64)),  # "Chests" title of the bag (B)
    ("screen_bag", "bag_chests.png", (950, 185, 1000, 290)),        # the bag's chest and gem tabs: on every bag tab
    ("screen_temple", "temple.png", (765, 98, 1065, 134)),       # "Temple of eternals" title
    ("screen_guild_market", "supplies.png", (30, 302, 125, 340)), # "Market" tab label (guild shop only)
    ("screen_profile", "profile.png", (740, 8, 900, 45)),         # "Statistics" tab (character window)
    ("screen_battle_pass", "battle_pass_rewards.png", (35, 185, 180, 215)),  # "Golden pass" (Rewards tab)
    ("screen_mailbox", "mailbox_empty.png", (560, 15, 720, 55)),  # "Mailbox" title
    ("screen_events", "events.png", (575, 58, 705, 102)),         # "Events" title (list of events)
    ("event_challenges_tab", "event_packs.png", (660, 12, 865, 48)),   # an event's "Challenges" tab
    # Library: a research slot is free ("Select a firestone research").
    ("research_select", "research_claimed.png", (82, 640, 388, 672)),
    # Main screen: the hero upgrade button is in "Next milestone" mode.
    ("upgrade_mode_milestone", "upgrade_milestone.png", (1135, 632, 1245, 690)),
    ("upgrade_mode_x100", "upgrade_x100.png", (1150, 660, 1230, 688)),  # "x100" only (x10 scores 0.77)
    ("upgrade_mode_max", "upgrade_max.png", (1150, 660, 1230, 688)),   # the word "max" only: "Upgrade" is on x1/x10/x100 too
    # Main screen: the run is farming below its boss (forward arrow right of the stage bar).
    ("stage_forward", "main_farming.png", (792, 6, 826, 46)),
    # Map: squads are idle (banner text).
    ("map_idle_banner", "map.png", (318, 674, 808, 704)),
    # Map, fully zoomed out: the "World of Alandria" label, to drag the map to one known position.
    ("map_label", "map_framed.png", (170, 512, 308, 590)),
    ("map_reference", "map_framed.png", (200, 60, 1170, 660)),   # the framed map, to locate a moved one
    ("map_zoom_knob", "map_framed.png", (877, 678, 904, 704)),   # the zoom slider's knob
    # "Restart needed" popup (after empowering, sometimes): its Refresh Now button does nothing in the
    # browser, so the bot reloads the page itself.
    ("restart_needed", "restart_needed.png", (670, 192, 915, 230)),
    # "NEW HERO!" banner over the main screen: no X, no button, Escape doesn't close it; a click does.
    ("new_hero", "new_hero.png", (555, 82, 728, 122)),
    # A gear chest that brought a better item: "New items" with an Equip button and no X of its own.
    ("gear_new_items", "gear_new_items.png", (482, 120, 640, 180)),
    # The sword before a guardian's damage under "Main attributes": the panel's layout changes with the
    # guardian's evolution and with whether it is the active one, so the damage is found next to this.
    ("guardian_damage_icon", "magic_grace.png", (610, 316, 640, 346)),
    # The void crystal icon at the top of the Hall of heroes (every tab): the balance is written right of it.
    ("void_crystal_icon", "hall_of_heroes.png", (764, 6, 798, 40)),
    # Close buttons, large (full screens) and small (popups).
    ("close_large", "town.png", (1203, 15, 1250, 62)),
    ("close_small", "engineer.png", (995, 137, 1042, 183)),
]


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    for name, src, (x1, y1, x2, y2) in TEMPLATES:
        img = cv2.imread(str(SRC / src))
        if img is None:
            sys.exit(f"Missing screenshot {SRC / src}")
        cv2.imwrite(str(DST / f"{name}.png"), img[y1:y2, x1:x2])
    # Where each screen anchor sits, so the bot looks for it there and not across the whole picture.
    anchors = {name: rect for name, _, rect in TEMPLATES if name.startswith("screen_")}
    (DST / "anchors.json").write_text(json.dumps(anchors, indent=1, sort_keys=True) + "\n")
    print(f"Wrote {len(TEMPLATES)} templates to {DST}")


if __name__ == "__main__":
    main()
