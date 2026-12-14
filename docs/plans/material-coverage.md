# Plan: Forever source data for every material (top priority)

Saved on 2026-11-14 (usage at 77%: postponed, not cut off). Nothing runs by itself: a reminder points here.
To start, open a Claude Code session in this folder and say "Do the plan in docs/plans/material-coverage.md".

First read CLAUDE.md and docs/PROJECT_LOG.md. Standing rules apply: Forever data only (Classic only as a labelled
fallback, never in Top picks), accuracy first with tests, plain-language explanations, ask before any download,
Wowhead read slowly by hand (below), check usage before each step and postpone with a plan file + a reminder that
runs nothing. End commit messages with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>.

## What the user asked (2026-11-14)
- "'some skins not counted' should be fixed. This problem stems from not having a full db of items. Try to cover
  all materials and items, it's important, this is top priority for our app data accuracy."
- "Own per mob and per node loot tables should come from online data sources, we should not build our own loot
  tables." (Item 2 of the old to-do list is cancelled; ForeverMoneyBridge stays at 1.4.1.)
- "Most of the gold in fishing comes from floating debris which yield materials, but correct me if I'm wrong."
  Checked: likely right. Our "with pools" figure only counts pool loot that shows up in Wowhead's per-zone
  fishing counts (trunks, Stranglekelp, Rumsey Rum at the share Wowhead users happened to fish pools: Tanaris 3.6%,
  Stranglethorn 12.9%). What a pool itself yields is on the pool object's own Wowhead page, never read; zone counts
  show only traces (Bolt of Runecloth 0.01% in Stranglethorn). So pool value is undercounted.
- Got-away rate = the game's rule with effective skill (skill + pole, gear, lure) vs the zone's or pool's skill.
  Done 2026-11-14 (setting `fishing_skill_bonus`); follow-ups in step 6.

## Progress (session 2, 2026-11-14)
- Step 1 done: Everloot (everloot.app, CC BY-SA, player uploads) is the only bulk Forever source found; it covers 15%
  of the uncovered traded material value with tiny samples, so it does not replace page reading (project log).
  1b done: docs/plans/wowhead-data-request.md (the user sends it).
- Step 2 done: `wfm/wowhead_items.py`, `data/wowhead_forever_items.json`, importer `python -m wfm.wowhead_items import`,
  coverage, node yields, skinning merge, mob farming rows (to-do item 4, first version).
- Step 3: 76 of the top 100 read at one a minute (plus 6 earlier pages); **Wowhead returned 403 at 15:28 on page 77
  (12804 Powerful Mojo)**. Back-off check at 15:59 (30 minutes later): one page (12804) loaded normally, so the
  block had lifted. 16:01-16:08: 4 more at 2 minutes apart, no block (12803 248815 3712 8836), then 4236 Cured Heavy
  Hide at 16:21 (it had been skipped on an assumption; the user: never skip, check everything in order. Its page has
  no loot source, only "Created by": crafted-only, now confirmed). Left, in order: 1206 15419 12800 3820 13546 249428 2842
  8154 12203 6471 3864 249391 249427 12184 4232 6037 13464 1529 4387 3182 3356 5500, then the skinning items
  7286 8165 15412 15423. Next sessions (pace decided 2026-11-15): one page every 2 minutes, at most 20 a session; at a 403 stop, then try one page after 30 minutes, 2 hours, the next day; after a second block, 5 a session.
- Session 3 (2026-11-15): 20 pages at 2 minutes apart, no block: 1206 15419 12800 3820 13546 249428 2842 8154 12203
  6471 3864 249391 249427 12184 4232 6037 13464 1529 4387 3182 (102 item pages in all). Left of the top 100: 3356
  Kingsblood, 5500 Iridescent Pearl; then the skinning items 7286 8165 15412 15423, the pools (step 3 list), Javnir
  Nashak (checklist A7). A saved batch is checked against a SHA-256 of the tab's store before importing.
- **Reading order from 2026-11-20:** the Data health check "Wowhead reading queue" (`coverage.reading_queue`): items
  and mobs together, by the gold a day the app can't see yet x a level weight (level 60 in full, 30 half, at least a
  fifth). A mob: an hour of it by the WoW Classic loot table (`wfm/classicmobs.py`, a guide only) at today's prices,
  the market limit and its kill speed, minus what Forever data shows; rare and named mobs (under 5 spawn points in
  QuestieDB) left out. An item without Forever source data: your share of the region's trade in it a day; items only
  dungeon mobs drop are left for the Dungeons view (C4). Read it from the top, skip pages read in the last month.
- Session 17 (2026-12-14; the user: "Reading session 17"): 20 requests, 2 minutes apart, no block. First the two mobs
  session 16 named: npcs 8539 Eyeless Watcher (75 Forever drop rows, 1,949 kills, 5s 26c a kill) and 8542 Death
  Singer (126 rows, 4,783 kills, 5s 22c). One pool: object 186283 Shipwreck Debris has no Forever page at all (Wowhead
  shows its "Forever Objects" list instead): not in Forever; the entry was taken out of the batch. Then the reading
  queue's top 17, which since this session moves a mob in the way at a farm area up by half again
  (`coverage.AREA_BOOST`): items 940 Robes of Insight (45 drop rows), 15564 Rugged Armor Kit (one container: crafted),
  12555 Battlechaser's Greaves (14), 6149 Greater Mana Potion (83 drop rows, 15 objects, 10 containers, 9 fishing), 7070
  Elemental Water (32, fishing 5), 18332 Libram of Rapidity (49), 9061 Goblin Rocket Fuel (2, 2 containers), 12436
  Frostmaul E'ko (3), 273120 Blueprint: Seed Hybridizer (1), 14500 Pattern: Wizardweave Robe (1), 3369 Grave Moss (one
  herb node, one object); npcs 5990 Redstone Basilisk (76 rows, skinned 3,622), 6518 Tar Lurker (202), 5992 Ashmane Boar
  (78, skinned 3,674), 7101 Warpwood Shredder (162), 5983 Bonepicker (no Forever data at all: re-read later), 6519 Tar
  Lord (183). The tab's storage was empty: reader set up from the file (SHA-256 284332420e... matched), `wfm_go3` written
  again. Batch saved with `tools/receive_batch.py` (54,883 characters, SHA-256 128714ea... matched the tab's), kept as
  `wfm_pages_saved_017`; `wfm_pages` NOT cleared (clear it on the next session's first page). Pages: 268 items, 15
  objects, 62 npcs. Results (`tools/compare_pages.py`, same prices): Death Singer 2g 04s -> 12g 43s an hour (steady 1g
  83s -> 4g 27s), Eyeless Watcher 2g 03s -> 8g 89s (steady 2g 03s -> 5g 52s), Tar Lord steady 14s -> 6g 75s; traded
  materials with Forever data for every way 125 -> 127 of 346, looted items 209 -> 218; mob rows 1,507 -> 1,541. Next:
  the queue from the top (it puts farm areas' unread mobs higher now), the next pool (School of Fish 180184).
- Session 15 (2026-12-11; the user: "Reading session 15"): 20 pages, 2 minutes apart, no block. First the re-reads
  session 14 asked for: Dreamfoil 13463 (now 8 Forever drop rows, 8 chests, 5 containers, 3 fishing, and the Marefoil
  node 566788: 361 of 391 gathers with stack sizes, 1/2/3 at 34/30/36%) and Death Lotus 248822 (4 nodes: on the
  Marefoil node 24 of 391 gathers, no stack sizes). Then the reading queue's top 17 (it changed with the prices: mobs
  first): npcs 11740 Dredge Striker, 11741 Dredge Crusher, 7431 Frostsaber (skinned 1,239 times), 9695 Deathlash
  Scorpid (skinned 327), 11881 Twilight Geolord (5s 47c a kill); items 10137 High Councillor's Boots, 10310 Scroll of
  Strength IV, 11733 Libram of Constitution, 20424 Sandworm Meat, 13070 Sapphiron's Scale Boots, 1713 Ankh of Life,
  13003 Lord Alexander's Battle Axe, 9155 Arcane Elixir, 13036 Assassination Blade, 7909 Aquamarine (every way:
  mobs, containers, chests, fishing, 8 veins, pickpocketing), 3914 Journeyman's Backpack, 867 Gloves of Holy Might.
  One pool, object 180751 Floating Wreckage (not checked before): no Contains tab (A3 stays paused). The tab's storage
  was empty again: reader set up from the file (SHA-256 3a63f75e... matched), `wfm_go3` written again. Batch saved
  with `tools/receive_batch.py` (62,868 characters, SHA-256 1d1102ab... matched the tab's), kept as
  `wfm_pages_saved_015`; `wfm_pages` NOT cleared (clearing needs a Wowhead page open). Pages: 243 items, 10 objects,
  54 npcs. Still no Forever data on Wowhead (re-read later): Ankh of Life's and Sapphiron's Scale Boots' chests and
  their disenchanting, Lord Alexander's Battle Axe's, Assassination Blade's and Gloves of Holy Might's disenchanting,
  Arcane Elixir's mob drops (3 rows, small). Coverage: traded materials with Forever data for every way 120 -> 122 of
  346, looted items 195 -> 204 of 3,083, dropped by mobs 123 -> 129, objects 49 -> 55. Results in
  `docs/plans/mob-farming-review.md`. Next: the queue from the top (Winterfall E'ko 12431, Gryphonwing Long Bow 13022,
  Cursed Mage 8524, Greater Mana Potion 6149, Plans: Mithril Spurs 7989, Superior Healing Potion 3928, ...) and the
  next pool, 180901.
- **First in session 16 (2026-12-11, checklist B4; the user: box pages first, to replace your own openings):** the boxes
  valued partly from your own few openings, each its own item page (Contains tab): Heavy Junkbox 16885, Sturdy Junkbox
  16884, Thorium Lockbox 5759, Reinforced Steel Lockbox 4638, Mithril Lockbox 5758, Steel Lockbox 4637, Pirate's
  Footlocker 9276, Oozing Bag 20768 (Data health, "Possibly undervalued items", lists them live: "contents_own"). Then
  re-read Deadwind Warlock, npc 7372 (the user, 2026-12-11: "seems incomplete in GEA"): read 2026-11-20 from 160 kills,
  174 of its 193 drop rows were Classic Era then, so only 19 count; its Forever sample has likely grown. Worth doing for
  other mob pages read in November from small samples too. Then the four high-level chests (the user, 2026-12-11: "zones
  where I can combine mob farming and chest opening ... as a rogue"), each an object page: Solid Chest 153454 (Eastern
  Plaguelands 17 spots, Winterspring 12), Solid Chest 153453 (Burning Steppes 19, Western Plaguelands 14, Azshara 12,
  Eastern Plaguelands 8), Solid Chest 153451 (The Hinterlands 20, Azshara 13, Tanaris 13, Blasted Lands 5), Large
  Mithril Bound Chest 153468 (Western Plaguelands 3, Lockpicking 250). The app values them at 10-25s an opening (only
  the materials whose pages list them); WoW Classic's tables say about 3-5g, mostly world-drop greens. Then the queue.
- Session 16 (2026-12-11; the user: "Yes, read now"): 20 pages, 2 minutes apart, no block. The 8 boxes (Heavy Junkbox
  16885: Contains from 9,177 openings, 14 Forever rows; Sturdy Junkbox 16884: 6,302; Thorium Lockbox 5759: 1,526;
  Reinforced Steel 4638: 704; Mithril 5758: 876; Steel 4637: 939; Pirate's Footlocker 9276: 7,110; Oozing Bag 20768:
  2,028; the junkboxes' pages also list 120 Forever mobs each under "Pick pocketed from"), Deadwind Warlock npc 7372
  (80 Forever drop rows from 1,803 kills, was 19 from 160; 4 pickpocket rows), the four chests (objects 153454: 89
  Forever rows of 226, 153453: 90 of 167, 153451: 81 of 139, 153468 Large Mithril Bound Chest: 120+ of 172), one pool,
  object 180901 Floating Wreckage (no Contains tab: A3 stays paused), and the queue's top 6 (items 15410 Scale of Onyxia,
  9036 Magic Resistance Potion, 9179 Elixir of Greater Intellect: no Forever mob drops yet; 12799 Large Opal, 12431
  Winterfall E'ko, 15772 Pattern: Devilsaur Leggings). The tab's storage was empty: reader set up from the file
  (SHA-256 3a63f75e... matched), `wfm_go3` written again. Batch saved with `tools/receive_batch.py` (82,805
  characters, SHA-256 46eaa5b0... matched the tab's), kept in the tab as `wfm_pages_saved_016`; `wfm_pages` NOT
  cleared (clear it on the next session's first page). Pages: 257 items, 15 objects, 54 npcs. Found: the importer kept
  60 rows a tab, which cut 20-40% of a box's or chest's worth (its long tail of rare items); tabs of items now keep 300
  and the reader keeps 300 of them (its SHA-256 is now 284332420e...), and the batch was imported again. Results: the
  high-level Solid Chests are worth about 50s an opening in Forever (WoW Classic's tables said 3-5g), the Large Mithril
  Bound Chest 62s, Thorium Lockbox 1g 48s, Mithril Lockbox 1g 28s, Heavy Junkbox 9s; Deadwind Warlock steady 41g 77s ->
  12g 14s an hour (a recipe that looked common in 160 kills is rare in 1,803). Coverage 122 -> 125 of 347 traded
  materials; mob rows 1,472 -> 1,506. **Next:** Eyeless Watcher and Death Singer (Eastern Plaguelands; the user farms
  them: grey items and Thorium Lockboxes, about 2g an hour in the app from item pages alone), then the queue from the
  top (Robes of Insight 940, Pattern: Mooncloth Bag 14499, Rockshard Pellets 11630, Greater Mana Potion 6149, ...)
  and the next pool.
- Session 14 (2026-12-10, to-do C1, started from another session): 20 pages, 2 minutes apart, no block. First object
  566788, the Marefoil herb node in Mount Hyjal: gathered 368 times, Dreamfoil 341, Marefoil 323, Stranglevine 45,
  Death Lotus 23 (one gather in 16); its tab is called Herbalism, not Contains (the importer reads both). Then the
  reading queue's top 18 (it had changed since 12-09 with the prices): items 18414 Pattern: Belt of the Archmage, 273113
  Blueprint: Master Forge, 10309 Scroll of Agility IV, 19268 Ace of Elementals, 9187 Elixir of Greater Agility, 15272
  Razor Axe, 15271 Colossal Great Axe, 15422 Frostsaber Leather, 6367 Big Iron Fishing Pole, 273101 Blueprint: Expert
  Campfire, 6046 Plans: Steel Weapon Chain, 15257 Shin Blade, 10249 Master's Cloak, 13018 Executioner's Cleaver; npcs
  15201 Twilight Flamereaver, 11883 Twilight Master, 15213 Twilight Overlord, 11882 Twilight Stonecaller. One pool,
  object 180685 Floating Wreckage (not checked before): no Contains tab (A3 stays paused). The pane had been closed, so
  the tab's storage was empty: reader set up from the file (SHA-256 3a63f75e... matched), `wfm_go3` written again;
  `wfm_pages` held only this session's pages. Batch saved with `tools/receive_batch.py` (33,445 characters, SHA-256
  d678a90c... matched the tab's), kept as `wfm_pages_saved_014`; `wfm_pages` NOT cleared. Pages: 231 items, 9 objects,
  49 npcs. Still no Forever data on Wowhead (re-read later): Pattern: Belt of the Archmage's mob drops (its only Forever
  source is Knot Thimblejack's Cache in Dire Maul, 10 of 417), Elixir of Greater Agility's (one row, Batrider
  Pele'keiki, with no loots behind it: -1 of 0, set aside), Shin Blade's and Executioner's Cleaver's containers,
  Executioner's Cleaver's disenchanting. The four Twilight mobs' pages also have Pickpocketing tabs (13-21 picks):
  saved, not used by the app. Coverage: traded materials with Forever data for every way 118 -> 120 of 346, looted
  items 184 -> 195 of 3,083, dropped by mobs 117 -> 123, herbs 23 -> 24, objects 43 -> 49, skinned 25 -> 26. Found: the
  node page's rows have no stack sizes (the reader keeps none for them), and its 368 gathers beat the Marefoil item
  page's 348, so Marefoil counts 0.88 a gather where the item page said 1-3 each (1.81 a gather): an undercount (A4).
  Fixed the same day: the other page's average stack is used where the bigger sample gives none (1.81 again).
  Results in `docs/plans/mob-farming-review.md`. Next: first re-read Dreamfoil 13463 and Death Lotus 248822 (read
  2026-11-14, before the Marefoil node had Forever gathers: their "Gathered from" rows give its stack sizes), then
  the queue from the top (High Councillor's Boots 10137, Scroll of
  Strength IV 10310, Libram of Constitution 11733, Sandworm Meat 20424, Sapphiron's Scale Boots 13070, Ankh of Life
  1713, ...), one pool page (e.g. 186283 Shipwreck Debris).
- Session 13 (2026-12-09, the user: "Reading session 13"): 20 pages, 2 minutes apart, no block. The reading queue's
  top 19: items 287014 Krol'dok Warplate Pauldrons, 252891 Pattern: Living Crown, 3819 Wintersbite, 252888 Pattern:
  Blue Suede Bracers, 18296 Marksman Bands, 15256 Massacre Sword, 18363 Frost Shock and You, 248823 Marefoil, 15278
  Solstice Staff, 12364 Huge Emerald, 9224 Potion of Demon Slaying, 252885 Pattern: Tooled Leather Bracers, 13040
  Heartseeking Crossbow, 13888 Darkclaw Lobster, 13495 Recipe: Greater Frost Protection Potion, 13067 Hydralick Armor,
  4402 Small Flame Sac, 1973 Orb of Deception; npc 7376 Sky Shadow. One pool, object 180657 Firefin Snapper School
  (not checked before): no Contains tab (A3 stays paused). The tab's storage was empty: reader set up from the file
  (SHA-256 3a63f75e... matched), `wfm_go3` written again. Batch saved with `tools/receive_batch.py` (28,159
  characters, SHA-256 b6a82b30... matched the tab's), kept as `wfm_pages_saved_013`; `wfm_pages` NOT cleared. Pages:
  217 items, 7 objects, 45 npcs. Still Classic only on Wowhead (re-read later): Heartseeking Crossbow's, Hydralick
  Armor's and Orb of Deception's containers and disenchanting, Marksman Bands' disenchanting. One row of Potion of
  Demon Slaying's "Dropped by" has no loots behind it (count -1 of 0, npc 15184 in Silithus): set aside as no data.
  Coverage: traded materials with Forever data for every way 114 -> 118 of 345, looted items 170 -> 184, dropped by
  mobs 109 -> 117. Results in `docs/plans/mob-farming-review.md`. Next: object 566788 (the Marefoil node: how often
  it gives Death Lotus), the queue from the top (Ankh of Life, Blueprint: Arcane Forge, Twilight Flamereaver, Arcane
  Elixir, ...), one pool page.
- Session 12 (2026-12-07, the user: "Yes, start it"): 20 pages, 2 minutes apart, no block. The reading queue's top 19:
  items 248821 Demonsage, 15281 Glowstar Rod, 15238 Warlord's Axe, 870 Fiery War Axe, 15324 Burnside Rifle, 15219
  Dimensional Blade, 252893 Pattern: Timbermaw Tunic, 15255 Gallant Flamberge, 15265 Painbringer, 15325 Sharpshooter
  Harquebus, 15276 Magus Long Staff, 248820 Torbernite, 15264 Backbreaker, 15218 Crystal Sword, 15282 Dragon Finger,
  13889 Raw Whitescale Salmon; npcs 8602 Monstrous Plaguebat, 8600 Plaguebat, 8601 Noxious Plaguebat. One pool, object
  180712 Stonescale Eel Swarm (not checked before): no Contains tab either (A3 stays paused). The reader and `wfm_go3`
  were still in the tab this time (SHA-256 matched the file); `wfm_pages` cleared first. Batch saved with
  `tools/receive_batch.py` (72,394 characters, SHA-256 804ab362... matched the tab's), kept as `wfm_pages_saved_012`;
  `wfm_pages` NOT cleared. Pages: 199 items, 6 objects, 44 npcs. Coverage: traded materials with Forever data for
  every way 112 -> 114 of 344, looted items 156 -> 171, found in objects 28 -> 39. On the same prices (TSM updated
  between the two snapshots, so both page sets were run on today's prices): mob rows 1,359 -> 1,375, with a gold an
  hour 750 -> 762; only 6 rows changed: the three Plaguebats (about 18-21g an hour with skinning, 2,737-10,469 kills),
  Hyjal Stag 12g 76s (new), Chillwind Chimaera and Cold Eye Basilisk (small). Found: the world-drop weapon pages carry
  a Forever **Disenchanting** tab (Glowstar Rod disenchanted 59 times: Greater Eternal Essence 46, Illusion Dust 12,
  Large Brilliant Shard 1); 21 read items have one, saved but not used yet (checklist B15). Next: the queue from the top
  (Colossal Great Axe, Sky Shadow, Frost Shock and You, Ankh of Life, ...), one pool page. Worth adding (2026-12-07):
  the enchanting materials' own pages, starting with Nexus Crystal (20725): their "Disenchanted from" tabs give
  Forever disenchant rates for many items at once (TSM and the Classic table disagree on epics: 1.67 vs 1.5
  crystals); the reader keeps such tabs but the app doesn't use them yet.
- Session 11 (2026-12-06, the user: "Yes, start it"): 20 pages, 2 minutes apart, no block. The 14 material pages
  first read on 2026-11-14, now with samples 10-50 times bigger (Essence of Water: Toxic Horror 592 of 4,023 kills, was
  17 of 129; Runecloth: 120 Forever mobs): items 7080 7082 7076 7078 7068 7067 12803 14047 14256 14227 12804 20520
  18512 12207. One pool, object 180655 Floating Debris: still no Contains tab (A3 stays paused). Then the reading
  queue's top 5: items 18401 Nostro's Compendium (no Forever chest data yet), 18357 Codex of Defense, 13493 Recipe:
  Greater Arcane Elixir, 9206 Elixir of Greater Strength, 13467 Icecap. The tab's storage had lost the reader again:
  set up from `tools/wowhead_reader.js` (SHA-256 matched the file) and `wfm_go3` written again (waits until 2 minutes
  since the last page, at most 40 s, else throws). Batch saved with `tools/receive_batch.py` (28,917 characters,
  SHA-256 d79ef98a... matched the tab's), kept in the tab as `wfm_pages_saved_011`; `wfm_pages` NOT cleared (clear it
  before the next session's first page). Pages: 183 items, 5 objects, 41 npcs. Coverage: traded materials with Forever
  data for every way 108 -> 112 of 343, looted items 153 -> 158, dropped by mobs 107 -> 110. Mob rows 1,293 -> 1,359,
  with a gold an hour 717 -> 750. Results: `docs/plans/mob-farming-review.md`. Next: the queue from the top (Glowstar
  Rod, Warlord's Axe, ... and the Plaguebats), one pool page.
- Session 10 (2026-11-28, the user: more mob farming entries, consistent farms like Essence of Water, then a 100g an
  hour target): 20 pages, 2 minutes apart, no block, picked by hand for steady drops that sell (not from the queue):
  items 8394 8392 8393 20404 10593 4337 4589 8146 7972 19933 10285 5117 10286 8391, npcs 9878 9879 6520 6521 7032 5982.
  Saved with `tools/receive_batch.py` (SHA-256 checked, 34,894 characters), kept in the tab as `wfm_pages_saved_010`;
  `wfm_pages` NOT cleared (clear it before the next session's first page). Pages: 178 items, 5 objects, 41 npcs.
  Coverage: dropped by mobs 95 -> 107 of 1,664, looted items covered in full 139 -> 153. Found: the 2026-11-14 item
  pages have tiny samples next to today's (Entropic Beast's Essence of Fire 8 of 60 then, 36 of 694 now; Essence of
  Water's page lists 2 mobs, Essence of Air's none). Next session: re-read those (7080 7082 7076 7078 7068 7067 12803
  14047 14256 14227 12804 20520 18512 12207), then the queue (now ranked by steady drops only).
- Session 9 (2026-11-27 late evening to 2026-11-28, to-do C1; the user chose the reading session over the Dungeons
  view): 20 pages, 2 minutes apart, no block. One pool first: object 180662 Floating Wreckage, no Contains tab, so
  Wowhead still has no Forever pool loot (A3 stays paused). Then the reading queue's top 19: npcs 8522 Plague
  Monstrosity, 8520 Plague Ravager, 8519 Blighted Surge, 8562 Mossflayer Cannibal, 1812 Rotting Behemoth; items 11302
  284871 2824 1981 13446 273128 287040 11207 17007 248825 287013 287021 287034 287019. The first batch saved without
  copying by hand: the tab went to `tools/receive_batch.py` (127.0.0.1) with the batch in the URL fragment (SHA-256
  checked, 19,289 characters); kept in the tab as `wfm_pages_saved_009`. Only this session's pages were imported: the
  tab's working copy of session 8 still said Fizzlefuse's and Javnir Nashak's stock is unlimited (-1), where the import
  says unknown on purpose. Reader fix: a name with " - " in it (Formula: Enchant Weapon - Fiery Weapon) was cut at the
  page title, since item pages' heading is `h1.wh-heading-responsive`, not `h1.heading-size-1` (that page's name was
  set right before saving). Pages: 164 items, 5 objects, 35 npcs. Coverage: items dropped by mobs with Forever data
  82 -> 95 of 1,638, looted items covered in full 126 -> 139; mob farming rows 1,079 -> 1,142 (results in
  `docs/plans/mob-farming-review.md`). Fel Leather now has 13 Forever "Skinned from" rows. Next: the queue from the top
  (Blackrock Slayer, Sky Shadow, Anguished Highborne, Thaurissan Firewalker, Wolfrunner Shoes, ...), one pool page.
- Session 8 (2026-11-27, to-do C1): 20 pages, 2 minutes apart, no block. Item 9149 Philosopher's Stone (B10), npcs
  248200 Fizzlefuse, 15012 Javnir Nashak (A7), 2685 Mazk Snipeshot, 251365 Jolee Brightmeadows, 2997 Jyn Stonehoof
  (A0), objects 180655 Floating Debris, 693670 Strange Debris, 630533 Fresh Wreckage, 180582 Oily Blackmouth School
  (A3: no Forever pool loot on Wowhead yet, so the pools stopped there), then the reading queue's top 10: items 647
  11737 252894 7077 252892 18360 11370 18364 273122, npc 8521. The reader is now kept in the repo,
  `tools/wowhead_reader.js` (set it up in the tab with `localStorage.wfm_fn = <the file's text>`, check its SHA-256
  against the file; `wfm_go3` as before); fixed on the way: a vendor's stock (`avail`), cost options, purchase size,
  object pages' counts per mode. Fizzlefuse and Javnir were read before the stock fix: their stock is saved as unknown.
  Batch checked with SHA-256 (13,096 characters), kept in the tab as `wfm_pages_saved_008`. Pages: 150 items, 4
  objects, 30 npcs. Next session: the reading queue from the top (Data health), one pool page to see whether Wowhead
  has started recording pools.
- Session 7 (2026-11-26; the user: "Yes, read them", after asking whether mob farming counts skinning): 4 mob pages,
  2 minutes apart, no block: npcs 2731 Ridge Stalker, 2734 Ridge Stalker Patriarch, 2732 Ridge Huntress, 976 Kurzen
  War Tiger: beasts the WoW Classic dump calls skinnable that no leather page lists. All four have a Forever Skinning
  tab (skinned 1,221 / 778 / 1,516 / 159 times). The tab's storage had lost the reader again: set up again (`wfm_fn`
  keeps every listview with item, npc, object or zone rows, so a mob's Skinning tab too; `pctstack` gives the stack
  spread; `wfm_go3` as before). Batch checked with SHA-256 (10,102 characters; the copy written with three special
  characters as themselves matched once re-encoded with \u escapes), kept in the tab as `wfm_pages_saved_007`.
  Pages: 140 items, 25 npcs. Mob pages' Skinning tabs now feed skinning (`wowhead_items.mob_skins`).
- Session 6 (2026-11-20, late evening, the first from the reading queue; the user: "Do it now"): 20 pages, 2 minutes
  apart, no block, the queue's top 20: items 13486 16713 287020 4500 16723 12692 12809 16710 12820 13047 18362 16673
  273127 13443 287033 13466 18333 13444, npcs 11745 8546. The coins ("Worth") now come from the coin icons (Dark
  Adept 5s 82c). Saved with every special character as a \u escape, so the copy was exact the first time (SHA-256,
  15,467 characters); kept in the tab as `wfm_pages_saved_006`. No Forever drops recorded yet: Cyclone Warrior.
  Pages: 140 items, 21 npcs.
- Session 5 (2026-11-20, evening, the mob farming review): 20 pages, 2 minutes apart, no block. Items 7081 16252
  14505 13499 12808 16246 15753 7069 7079 13496, npcs 8667 4494 8526 8550 14455 8525 7372 6138 7132 9397 (order: the
  user asked for high-level, high-interest pages first). The reader now keeps an npc page's Quick Facts (`facts`:
  health, level, the coins a kill gives as "Worth", read from the coin icons from the next session on; this batch's
  Worth was taken from the text, two numbers = silver and copper). Batch checked with SHA-256 (13,200 characters;
  a non-breaking space in "React: A H" had to be restored), saved in the tab as `wfm_pages_saved_005`. No Forever
  drops recorded yet (re-read later): Shadowmage, Whirling Invader, Living Storm, Recipe: Greater Shadow Protection
  Potion, Recipe: Greater Nature Protection Potion. Next: a reading queue ranked by gold at stake and mob level.
- Session 4 (2026-11-20, just after midnight): 20 pages at 2 minutes apart, no block: spell 1289305 (B10), items
  274964 13545 18335 8396 (B9), vendors 3364 15419 4453 260565 16015 248200 2664 265346 2832 (checklist A0), 3356
  5500 (the top 100 is done), 7286 8165 15412 15423 (the skinning items are done). The tab's storage had lost the
  reader: set up again (`wfm_fn` now also keeps a vendor's Sells tab: [item, stock (-1 = unlimited), price, standing,
  1 if it costs a currency or items]; `wfm_go3` waits until 2 minutes since the last page and throws if more than 40 s
  are left). Batch checked with SHA-256 (16,481 bytes), saved in the tab as `wfm_pages_saved_004`. Next: the
  Philosopher's Stone page (B10), more vendors (A0), Fizzlefuse again, Javnir Nashak (A7), then the pools (step 3).
- How to read (works): in the Wowhead tab, `localStorage` keys `wfm_fn` (reader: throws on a blocked or non-Forever
  page, stores the page under `wfm_pages`) and `wfm_go2` (waits until 60 s since the last page, at most 40 s);
  per page a batch of [wait 10, wait 10, run wfm_go2, navigate, run wfm_fn]; 3 pages per batch (the tool stops a call
  after about 4 minutes; 25 actions max). Every 10-15 pages read `wfm_pages` out, save it to a file and run the
  importer, then clear it. Saved copies stay in the tab as `wfm_pages_saved_00N`.
  Since session 9 (2 minutes apart): per page one batch of [8 x wait 10 s, run `wfm_go3`, navigate, run `wfm_fn`]
  (the page's scripts time out after 45 s, so never wait longer inside one). At the end, put only the session's pages
  in `wfm_pages_saved_00N` (special characters as \u escapes), start `python tools/receive_batch.py <file>`, set the
  tab's `location.href` to `http://127.0.0.1:8799/#` + the encoded batch (a fetch from the Wowhead page to this PC is
  blocked, a navigation is not), check the printed SHA-256 against the tab's, import, clear `wfm_pages`.
  Back up `data/wowhead_forever_items.json` before the import; after it, `python tools/compare_pages.py <the backup>`
  shows what changed on the same prices (since session 14).

## Order to work in (decided with the user, 2026-11-14)
The user's goal: all the Forever data, the only way to accurate numbers. Reading the top of the queue covers most of
the value: the top 10 / 30 / 50 / 100 material pages cover 37% / 59% / 72% / 88% of the uncovered traded material
value (331 materials uncovered). Claude advised a slow pace (bulk reading goes against Wowhead's blocking and, as
far as known, its terms, and could block the user's own connection); the user decided (2026-11-14): **if steps 1
and 1b find no bulk source, read the top 100 at one page a minute** (step 3).
1. **Other Forever data sources first** (step 7 below): one web search for WoW: Forever loot databases, exports or
   addons with Forever loot data; ask before downloading anything. A bulk source would replace most page reading.
   1b. Draft a short email for the user to send to Wowhead asking for Forever data access (personal gold tool).
2. **Item-page data format and its use** (no Wowhead needed): a tracked `data/wowhead_forever_items.json` with each
   read page's source tabs (dropped-by, skinned-from, mined/gathered-from, fished-in, contained-in), its ids passed to
   `coverage.audit` as `pages`, and the engine using it: value per kill for mob drops, node yields replacing Classic
   ones. Test data: the 5 pages already saved in the Wowhead tab's localStorage (`wfm_pages`).
3. **Read the top 100 of the coverage queue at one page a minute** (user's decision; only if no bulk source), then
   the 7 skinning items left (step 2 below). In the built-in browser as now; stop at the first 403 or challenge page
   and never get around a block (no other browser, proxy or sign-in); keep each page in the tab's localStorage
   (`wfm_pages`), read out and save to data/ every 10 pages, and check usage every 10 pages. If it gets blocked,
   back off (30 min, 2 h, next day) and fall back to about 5 pages a session.
4. **Pools** (step 3 below): first find the Forever pool objects' Wowhead pages (e.g. from a zone's fishing tab or
   an item's "Fished in"/"Contained in" tab, which names the pool), then read them.
5. **Mob farming** (to-do item 4), then the rest of the to-do list.

## Steps (reference)
1. **Done 2026-11-14: coverage audit** (`wfm/coverage.py`, Data health "Forever source data for every material",
   tests/test_coverage.py). First result: 17 of 351 traded materials and 20 of 2,437 traded looted items fully
   covered; dropped by mobs 0 of 1,333, objects 0 of 1,536, herbs 0 of 39, veins 0 of 23, skinned 5 of 48, fished
   37 of 65. Queue top: Dark Rune, Runecloth, Arcane Crystal, Righteous Orb, Mageweave, Silk. To make a read count,
   save full item pages to a tracked `data/wowhead_forever_items.json` and pass their ids as `pages`. Original
   brief: **Coverage audit (code, no Wowhead).** New `wfm/coverage.py` + a Data health check "Forever source coverage":
   every material (trade goods: cloth, leather, hides, scales, herbs, ore, bars, stone, gems, elemental, meat,
   fish; raw fish/meat of class 0/5 that recipes use; openable containers) with a TSM price, and for each which
   Forever source data we have: skinned from (`data/wowhead_forever_skinning.json`), dropped by (none yet),
   gathered from nodes (none: Classic yields), fishing (zone counts), container contents, pool contents. Output a
   ranked reading queue (AH value x region sold/day) of Wowhead Forever pages, each with what it fixes.
   Tests: a fake item set -> the right gaps and order.
2. **Skinning (fixes "some skins not counted").** Progress 2026-11-14: 5 more read 40 s apart with no block
   (4235 Heavy Hide, 8169 Thick Hide, 8171 Rugged Hide, 15417 Devilsaur Leather, 8368 Thick Wolfhide): 12 of 19.
   Their other tabs (dropped-by, contained-in) are kept in the Wowhead tab's localStorage key `wfm_pages`
   (built-in browser profile) for step 4: read them out from there instead of reloading the pages. Left: 8167,
   8154, 7286, 8165, 15412, 15419, 15423. Original brief: Read each item's full page (every source tab, not only Skinned
   from) for the 12 items left: 4235 Heavy Hide, 8169 Thick Hide,
   8171 Rugged Hide, 15417 Devilsaur Leather, 8368 Thick Wolfhide, 8167 Turtle Scale, 8154 Scorpid Scale,
   7286 Black Whelp Scale, 8165 Worn Dragonscale, 15412 Green Dragonscale, 15419 Warbear Leather,
   15423 Chimera Leather, plus any skinnable material the audit lists. Then set `skins_partial` per spot only when
   an unread skinnable item could come from its mobs (so it disappears once all are read).
3. **Pools.** Reading list ready 2026-11-14 (QuestieDB Forever objects checked against the Classic fishing holes; pool
   variants of one name have different loot tables per tier, so every id gets its own page,
   `https://www.wowhead.com/forever/object=<id>`), in this order: Floating Debris 180655; Floating Wreckage 180662,
   180685, 180751, 180901; possibly Forever-only: Strange Debris 693670 (Durotar), Shipwreck Debris 186283 (Dustwallow
   Marsh), School of Fish 180184 (Elwynn); Oily Blackmouth School 180582, 180664, 180682, 180750, 180900; Firefin
   Snapper School 180657, 180683, 180752, 180902; Stonescale Eel Swarm 180712; Greater Sagefish School 180684; Sagefish
   School 180656, 180663; Oil Spill 180661; Patch of Elemental Water 180753; School of Deviate Fish 180658; School of
   Tastyfish 180248; Muddy Churning Waters 180369 (Zul'Gurub). 26 pages. QuestieDB has spawn points for only 9 of
   them (pools move), so zones come from the pages. The reader stores object pages as `object=<id>`; their "Contains"
   tab feeds `wowhead_items.object_yields` (complete). Original brief: Find the Forever pool objects (Floating Debris, Floating Wreckage, Oily Blackmouth School, Firefin
   Snapper School, Stonescale Eel Swarm, Greater Sagefish School, Oil Spill, any Forever-only pool) and read each
   object page's "Contains" tab (opened N times, rows with count and stack). Save as
   `data/wowhead_forever_pools.json` (tracked). Model: gold/hour with pools = open water + pools fished per hour
   (new setting, explained) x catches per pool (from Wowhead's counts) x value per pool catch, with each pool's
   required skill in the got-away roll; pool loot leaves the open-water share. Recheck the user's claim with the
   numbers and tell them. Tests with hand-worked numbers.
4. **Mob drops ("Dropped by").** Cloth 2589, 2592, 4306, 4338, 14047, 14256; elementals 7067-7070, 7075, 7077,
   7079, 7081, 12803, 12808, 7972, 12811; then the audit's next most valuable drops. Feeds mob farming (to-do item 4):
   value per kill from drop rates x the kills-per-hour setting (never your own logged time).
5. **Herb and ore nodes, fishing zones, containers.** Node object pages ("Contains") replace Classic yields (drop
   `classic_yields` where read); fishing zones not read yet (Arathi 45, Hinterlands 47, Western Plaguelands 28,
   Felwood 361, Un'Goro 490, Swamp of Sorrows 8, Desolace 405, Thousand Needles 400, Alterac 36, Hillsbrad 267,
   Wetlands 11, Moonglade 493, Winterspring 618, Eastern Plaguelands 139, Burning Steppes 46, Silithus 1377,
   Forever-only zones); containers Data health lists as "contents unknown" (13881, 21243, 8366, 13874, 13875, 6355,
   6357).
6. **Got-away follow-ups.** Gear checked 2026-11-14 from Forever tooltips (Wowhead's tooltip service): 14 of 15
   bonuses match (all lures, poles, hat, boots); Darkwood Fishing Pole has no Forever tooltip (Classic +15, labelled);
   Aquadynamic Fish Attractor lasts 5 min, the other lures 10 (`fishing.LURE_MINUTES`). Lure cost per hour done
   2026-11-14 (`Engine.fishing_lure`, `fishing.lure_pays`): a spot uses your best lure only where it pays.
   Earlier: partly done 2026-11-14: `Engine.fishing_bonus` = best pole + best lure + fishing hat and
   boots found in bags, bank and equipped (`fishing.FISHING_GEAR`, Classic values, an id counts only if Forever's
   name matches); a number in Settings overrides. Left: confirm each value from its Forever tooltip (the tooltip
   API, `wfm/tooltips.py`), lure cost per hour, more gear. Original brief: Fill `fishing_skill_bonus` automatically: the equipped pole and fishing gear
   (Syndicator's equipped items) and the best lure in your bags, with bonus values from Forever's game data
   (SpellEffect on wago.tools: ask before downloading) or labelled Classic values; subtract the lure's cost per hour
   (one lure per 10 minutes). Check whether Wowhead Forever zone pages state a fishing skill (Forever zone skills
   instead of Classic ones).
7. **Other online sources.** One web search for other WoW: Forever loot databases or exports; ask before
   downloading anything.

## Wowhead pace (unchanged rules)
About 5 pages per session, 30-60 s apart; spread the list over days; only re-read pages whose data is getting old.
On a 403 stop at once and back off one single page per check: 30 minutes, then 2 hours, then the next day. Never
get around the blocking. Compact extract: top 40 rows, outof >= 50, skip rows with `classicEra`; collect in the tab's
localStorage and read it out once; the stop check THROWS on a non-Forever or blocked page so a batch halts.
Save to the tracked `data/wowhead_forever_*.json` files in the same formats as now.
