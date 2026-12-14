# To-do list (in order)

**The user's checklist of all open work and decisions: `docs/plans/open-items-and-decisions.md`.** When the user
asks what's left or about the decisions, go through every item there.

When the user says "start doing the things on the todo list" (or similar), work through this list top to bottom.
Each item points to a plan file or carries the full brief. Follow CLAUDE.md's standing rules, check usage before each
step, commit and push each finished piece, tick it off here and note it in docs/PROJECT_LOG.md. If usage gets
tight: finish the current piece, commit, update this list, and set a reminder that runs nothing.

**Next: part C.** H1 was built on 2026-12-14 (addon 1.6.13); only its check in game is left. Parts A and B are done (B2, the UI overhaul, signed off by the user on
2026-11-20).

## H. High priority (the user, 2026-12-11)

H1. [x] (built 2026-12-14, addon 1.6.13, 8 Lua tests; left: the check in game, `/gea start`, loot in a fight,
       `/gea stop`, `/reload`, then Claude reads the log. The saved log showed no loot wrongly at 0: details in
       `docs/plans/farm-meter.md` and the project log of 2026-12-14)
       **Farm meter: loot picked up in combat may count no gold** (the user, 2026-12-11: "potential gea farm meter
       issue when looting in combat, gold might not add correctly because tsm tooltip is not displayed in combat ...
       maybe add to a queue to check price after leaving combat"; "save it as todo and we do it later").
       What the code does (checked 2026-12-11, ForeverMoneyBridge 1.6.12): the meter doesn't read TSM's tooltip. At
       loot time `Meter.lua` `price(id)` takes the app's price (Prices.lua, while under 12 hours old), else
       `TSM_API.GetCustomPriceValue`, else the vendor price from `GetItemInfo` (field 11), and the loot is counted
       with that number at once (line ~188); a price of 0 ("none") is counted as 0 and never looked at again. The
       cache is skipped while `GetItemInfo` has no data, but the loot already counted stays at 0. Likely causes to
       confirm: an item seen for the first time (item data not loaded yet: no vendor price), or TSM's API answering
       nothing in combat or while it loads.
       Steps: (1) read the log the user saved for this with a `/reload` on 2026-12-11 (13:24): a copy of the whole
       SavedVariables file is kept in `data/meter_log_2026-12-11.lua` (not read yet; the live log keeps only its last 600
       lines), `ForeverMoneyBridgeDB.log` (CLAUDE.md: addon logs first), for loot counted at 0 or "none" and whether it
       happened in combat; (2) fix: keep
       loot priced 0 or "none" in a queue (item, count, when) and price it again on `GET_ITEM_INFO_RECEIVED` for that
       item, on leaving combat (`PLAYER_REGEN_ENABLED`) and on a short timer, then add the difference to the session's
       totals (gold an hour, items, the top items list) and log it; keep the cache only for real prices; (3) tests in
       `tests/test_meter_lua.py` with `tests/addon_harness.lua` (loot in combat with no price, then combat ends and the
       price arrives: the total goes up once, not twice); (4) bump the addon version (1.6.13), note it in README and
       `docs/plans/farm-meter.md`, run `python -m wfm.profile` right after so the game gets it, and check in game with
       the user (`/gea log` or a screenshot after a fight with loot).


**Order (the user, 2026-11-19, end of day): first the topics of the 2026-11-19 session (part A), then the
comprehensive app review (part B), then the rest (part C).** What that session did, all pushed: Salt Shaker and
every item interaction, ForeverRecipes as a second recipe source, disenchanting from a labelled Classic table, Biggest
markets (complete, ranked, glowing border), the levelling planner overhaul and then every recipe in the game with
where to learn it, farm meter 1.6.x (XP; the app's prices while fresh, else TSM in game), vendor prices from TSM first
(addon 1.6.2). Details: PROJECT_LOG decisions and change log of 2026-11-19.

## A. The 2026-11-19 session's topics (highest priority)

A0. [x] (done 2026-11-19: TSM's vendor prices saved, 22,265 sell and 87 buy; the meter's XP line and "the app's,
       from 2.0 h ago" shown in the user's screenshot. Left in checklist B8: XP counted after kills.)
       **The user, in game (no Claude needed, 2 minutes, any time):** log in, wait a minute, /reload. That saves
       TSM's vendor prices (addon 1.6.2; Data health "Vendor prices from TSM" then fills in) and lets Claude check the
       farm meter (checklist B8: /gea start, kill a few mobs, a screenshot with the XP line).
A1. [x] (built 2026-11-19, addon 1.6.3, 5 Lua tests; left: a screenshot folded and open in game, checklist B8)
       **Collapse / minimize the farm meter** (the user, 2026-11-19: "collapse feature / minimize feature for the gea
       farm meter", high priority). The window (`addon/ForeverMoneyBridge/Meter.lua`, `makeWindow`, 320x340, resizable,
       min 260x290) has only Pause and Stop; it always shows everything. Build:
       - a small "–" button on the title bar (left of Pause) collapses it to one title-height bar that still shows the
         headline: gold an hour, total, time (e.g. "12g 30s an hour · 45g 10s · 23 min"); "+" opens it again; the
         session keeps counting while collapsed (collapse is not pause or stop);
       - remember it: `ForeverMoneyBridgeDB.meter.collapsed`, like `pos`, `w`, `h`; save the position anchored at the
         top left so collapsing doesn't make the window jump (today `pos` keeps whatever `GetPoint` returns); the
         resize bounds and grip must not stop the collapsed height (hide the grip while collapsed);
       - slash commands: `/gea min` (toggle), and say it in `/gea` help; maybe `/gea hide` / `/gea show` to hide it
         completely while it keeps counting;
       - tests in `tests/test_meter_lua.py` with `tests/addon_harness.lua` (lupa): toggling, the saved state, the
         one-line text; bump ForeverMoneyBridge's version (1.6.3) and note it in README and docs/plans/farm-meter.md;
       - check in game with the user (a screenshot collapsed and open).
A2. [x] (done 2026-11-19: 2 days, setting levelling_ah_days; lower of listing and usual sale; "slow: about 1 sale
       every N days" under Back; before/after on every profession in the project log's change log)
       **Slow sellers must not drive the levelling route** (the user: "slow sells should not rank that high in the
       algorithm deciding best route"; agreed 2026-11-19, to be built after the usage reset). Today `levelling.WEEK`
       lets the AH take a week of your share of a product's sales, at the lowest listing (`ah_sell` in
       `Engine.levelling`). Living Shoulders 255-257 earns 61g only from 2 slow sales at 37g (one every 3-4 days at a
       20% share; at the vendor price those 2 points cost about 7g); Devilsaur Leggings -113g the same. Change:
       (1) the AH takes only about 2 days of your share (a constant, or a setting "count AH sales within N days",
       default 2); (2) price each sale at the lower of the lowest listing and the region's actual sale average
       (`pricing.usual_sale`, as Big flips do); (3) the Back column says when a sale is slow ("about 1 sale every 4
       days"). Update tests (`test_the_ah_takes_only_so_many_then_the_vendor_price`), re-run every profession 1->300 on
       real data and compare totals before and after; update the "How this is worked out" text.
A3. [x] (done 2026-11-19: rank training rows, "may have to wait" on patterns, "yours" from Forever data only,
       find-it row checked in the browser; details in the project log's change log, eighth part)
       **The rest of the levelling work** (every recipe in the game and where to learn it: done 2026-11-19):
       - rank training (Journeyman, Expert, Artisan): fee, the skill and character level each needs, at 75/150/225 the
         path must stop for it (ForeverRecipes `Trainers` may hold the rank spells; check, never assume Classic fees);
       - a recipe whose pattern is only on the AH at "market value (none listed now)" or "region market value": say
         you may have to wait for one (the price is shown; nothing flags it yet);
       - materials marked "yours" that aren't gathered (Ironfeather, Cured Rugged Hide showed "yours" on the
         Leatherworking path: GATHER_PROFESSION by trade-goods subclass is too wide; check it);
       - check a "find it" row in the browser: none came up on real data (every path uses buyable recipes).
A4. [x] (done 2026-11-19: TSM matches your client on 2,966 of 2,969, the game files are wrong on 393 of 3,274; the
       files stay only as the fallback for 15 items; disputes go first in the in-game checks; Data health compares all
       three. Project log, change log tenth part)
       **Compare TSM's vendor prices with the game files** (after A0; "TSM is the king"): the addon checks up to 800
       items a login; once TSM's vendor prices arrive, compare them on Data health and decide whether the game files
       are still needed for vendor sell prices at all.
A5. [x] (done 2026-11-20: 20 pages, 2 minutes apart, no block: B10's spell, B9's 4 items, 9 vendors for A0, A1's 2,
       A2's 4. Details in the project log, change log eleventh part, and the checklist.)
       **Wowhead reading session** (pace in CLAUDE.md, at most 20 pages): checklist B10 (one Power Crystal
       transmutation spell page: who casts them?), B9 (Mote of Unstable Magic, Shellfish, Pristine Black Diamond,
       Vulture Gizzard: the biggest markets the app has no way into), A0 (vendor stock for flips), then A1, A2.

## B. Then: the comprehensive app review

B1. [x] (done 2026-11-20: report and every part in docs/plans/comprehensive-review.md; project log, change log)
       **Comprehensive review** (UI, UX, logic, accuracy, how all systems work together; the user's request,
       2026-11-15): `docs/plans/comprehensive-review.md`. Include what 2026-11-19 added: the levelling planner (new
       algorithm, every recipe, where to learn, slow sellers) on every profession, item-use crafts, Biggest markets,
       disenchant labels, TSM vendor prices.
B2. [x] (done 2026-11-20: the Night watch look, signed off by the user; docs/plans/ui-overhaul.md Progress)
       **UI overhaul: a more modern, flashy WoW look** (the user, 2026-11-20: "more wow themes, more animations and
       effects, parallax, whatever is needed for a more modern and flashy app"; the next high-priority to-do, in a new
       chat): `docs/plans/ui-overhaul.md`. Readability first, own WoW-inspired CSS (no Blizzard art or fonts),
       reduced motion respected plus a "less motion" setting, phones keep working; the user picks a direction from
       mock-ups first.

## C. Then the rest

C1. [ ] (in progress: the top 100 and the 4 skinning items done 2026-11-20; 2 minutes apart, at most 20 a session.
       2026-11-27, session 8: the Philosopher's Stone (B10, still open), Fizzlefuse, Javnir Nashak (A7 done), 3
       vendors (A0), 4 pools (A3 paused: Wowhead has no Forever pool loot yet), the reading queue's top 10.
       2026-11-28, session 9: Floating Wreckage (still no pool loot), the queue's next 19 (5 mobs, 14 items); batches
       now saved exactly with `tools/receive_batch.py`.
       2026-11-28, session 10: 20 pages picked for steady mob drops that sell (Blasted Lands quest drops, silks,
       Encrypted Twilight Text, 6 elemental and beast mobs' own pages).
       2026-12-06, session 11: the 14 material pages of 2026-11-14 re-read (samples 10-50x bigger), Floating Debris
       (still no pool loot), the queue's top 5.
       2026-12-07, session 12: the queue's top 19 (world-drop weapons, Demonsage, Torbernite, the three Plaguebats),
       Stonescale Eel Swarm (still no pool loot); found Forever disenchant counts on item pages (checklist B15).
       2026-12-09, session 13: the queue's top 19 (patterns, world-drop weapons, Marefoil, Sky Shadow), Firefin
       Snapper School (still no pool loot); the app had frozen on the new client build's hotfix cache, fixed.
       2026-12-10, session 14: the Marefoil node (Death Lotus on 1 gather in 16; its page has no stack sizes), the
       queue's top 18 (four Silithus Twilight mobs, world-drop gear, patterns, Frostsaber Leather, Big Iron Fishing
       Pole), Floating Wreckage 180685 (still no pool loot).
       The same day: stack sizes from the other page where the bigger sample has none (Marefoil 1.81 a gather again).
       2026-12-11, session 15: Dreamfoil and Death Lotus re-read (Mount Hyjal herbs 28g 98s -> 37g 59s an hour), the
       queue's top 17 (Dredge Striker and Crusher, Frostsaber, Deathlash Scorpid 20g 20s an hour, Twilight Geolord,
       world-drop gear, Aquamarine, Sandworm Meat), Floating Wreckage 180751 (still no pool loot).
       2026-12-11, session 16: the 8 boxes valued from your own openings (their own pages now), Deadwind Warlock again,
       four high-level chests (about 50s an opening in Forever), pool 180901 (no pool loot), the queue's top 6; tabs of
       items now keep their long tail (300 rows, was 60).
       2026-12-14, session 17: Eyeless Watcher and Death Singer (the user's Eastern Plaguelands farm: 2g an hour ->
       about 9g and 12g), Shipwreck Debris (not in Forever), the queue's top 17; the queue now moves farm areas' unread
       mobs up.
       Next: the reading queue from the top; see the plan's Progress section)
       **Forever source data for every material** (fixes "some skins not counted", pool loot, mob drops, node
       yields; the user's top priority for data accuracy, 2026-11-14): `docs/plans/material-coverage.md`. Work in the
       order at the top of that file: other Forever data sources, the item-page data format, 5 top pages a session
       (target: top 50), pools, mob farming.
C2. [ ] (first version done 2026-11-14: Gathering -> Mob farming, one row per mob, drops read so far = a floor; left:
       mobs' own pages for complete loot, coins. 2026-11-20 review: math and ranking right; gaps and a 20-page reading
       list, a market limit on farmed loot and kill speed by mob health proposed: `docs/plans/mob-farming-review.md`;
       all three done the same day, and the reading queue the user suggested: Data health "Wowhead reading
       queue", items and mobs by gold a day the app can't see yet, high levels first; 2026-11-28: 5 more mobs' own
       pages, Plague Monstrosity and Plague Ravager now 2nd and 4th of all mob rows, small samples; 2026-11-28 later: ranked by steady drops, rare ones apart, a 100g an hour target in Settings; quest
       drops like Vulture Gizzard count; best steady farm Toxic Horror 61g an hour) **Mob farming**: `docs/plans/forever-data-next.md`, section 3, with
       drop rates from Wowhead Forever ("Dropped by", material-coverage step 4) and the kills-per-hour setting, never
       your own logged time.
C3. [ ] (2026-11-15: items 1 (profession advisor), 2 (levelling planner), 3 (vertical integration, "With your own
       materials") and 10 (Niches tab) done; 2026-12-07: 7 (alt planner, Professions tab) done; 2026-12-10: 9 (demand trends, Market tab), 5 (peak and fade) and 4 (phase
       tracker, Investments tab) done; 2026-12-11: 6 (recipe finder, Professions tab) done; left 8, raid-week rhythm
       (needs weeks more history: 1-3 days of each weekday on 2026-12-10). Item 6, the recipe finder, is partly there since 2026-11-19:
       every recipe's sources in the levelling path) **Strategy features**, items 1-10: `docs/plans/strategy-features.md`
C4. [x] (skipped by the user on 2026-12-11: "I think we can skip raids", then "actually let's skip dungeons too";
       researched first, model and findings kept in `docs/plans/dungeons-view.md`; on the way, the instance check now
       comes from Forever's own tables: its 9 new dungeons had counted as open world, open-world Westfall as a dungeon)
       **Dungeons view** (the user's idea; 2026-11-15: build it, at a lower priority): a "run <dungeon>" row = trash +
       bosses from their own Wowhead Forever pages, your share of a group's loot, runs per hour from Settings, the
       instance limit; dungeon mob rows already exist (flag `dungeon`). Raids later, if at all (shared raid loot).
       Dark Rune and Righteous Orb (#1 and #4 of the missing materials by traded value) drop only in Scholomance and
       Stratholme. Dungeon gear also tops Biggest markets.

C5. [x] (first version built 2026-12-14: Gathering, "Farm areas", 120 areas on real data; not in Top picks or the plan
       yet; details in the plan's Progress)
       **Farm areas, "goldilocks farms"** (the user's idea, 2026-12-11: "a system that also takes spawn coordinates
       and finds concentrated areas that contain multiple mobs, chests, etc."; the user: "Later"):
       `docs/plans/farm-areas.md`. Dense spots per zone from Forever spawn points, kills spread over what spawns there
       and capped by respawn (the cap on mob rows is done), chests and nodes shown beside, centre coordinates for a
       waypoint. A prototype ran on Eastern Plaguelands.

## Done (details in the project log's change log)

- 2026-11-19: every recipe in the game in the levelling path with where to learn it; levelling overhaul; Biggest
  markets; vendor prices from TSM (addon 1.6.2); farm meter XP and TSM prices (1.6.x); disenchanting (Classic table,
  labelled); ForeverRecipes; every item interaction (Salt Shaker, poisons, essences, decks, tools).
- 2026-11-15: farm meter in ForeverMoneyBridge (addon 1.5.0); realm prices, own materials, three profit views;
  character names removed from GitHub's history; "worth if crafted" capped at what sells; Everloot cross-check;
  GatherLite node locations; review of the 2026-11-13/14 work.
- 2026-11-14: plan for today on the main page; addon 1.4.1 gold check. Cancelled: own loot tables from the addon
  (loot tables come from online sources only, never our own logs).
- Earlier: investments tab, skinning spots, cooldowns, ranking, effort, Market tab, and the rest in the change log.
