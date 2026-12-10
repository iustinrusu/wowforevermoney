# Mob farming review (2026-11-20, the user: "double check that the current mob farming ranking is accurate and profits are precise, then look for any missing data, because I have a feeling farming toxic horrors in felwood is not the best mob farm in the game")

## What was checked
- **The math is right as designed.** A mob row = for each drop, Wowhead Forever's count / times looted x the stack
  size x what one is worth (the app's value, never above the buy price since 2026-11-20), plus the skin if you can
  skin it; gold an hour = that x the kills-per-hour setting (60). Recomputed by hand for the top rows: Toxic Horror,
  Essence of Water 17 of 129 loots (13.2%) x 3g 79s 98c = 50s 08c a kill, x 60 = 30g 05s an hour. Same for Entropic
  Beast, Entropic Horror, Diseased Black Bear (skin 19s 20c), Angerclaw Grizzly.
- **The ranking is sound.** Hourly Top picks only take mobs you can do now (level), backed by Forever data, with a
  solid sample, not elite or dungeon; each is scored by gold an hour x how sure the data is. 880 mob rows (177 dungeon,
  320 elite, 660 doable now).

## What is missing (why Toxic Horror probably isn't the best)
1. **Every mob row is a floor.** All 880 count only the drops whose *item* pages were read ("Dropped by" tabs of the
   traded materials in the coverage queue). No mob's own page has been read, so grey items, coins, gear, recipes and
   materials outside the queue are missing. Mobs that drop none of the read items have no row at all.
2. **Coins and grey items.** From the WoW Classic database (cMaNGOS 1.12, labelled, not Forever data): a level 50-60
   humanoid drops a median of 1s 30c in coins, and greys add about 4s a kill. Beasts and most elementals drop no coins
   (Toxic Horror: none). So coins and greys add about 3g an hour for humanoids: they don't decide the ranking.
3. **Kill speed is the same for every mob** (the 60 kills an hour setting). A level 45 elemental with 2,100 health
   dies much faster for a level 51 than a level 54 Toxic Horror with 3,240.
4. **No market limit on farmed loot.** An hour of farming assumes everything sells at today's lowest listing. Fine
   for Toxic Horror (7.9 Essences of Water an hour; your share of the realm's sales is 13.4 a day), wrong for Breath of
   Wind (about 50 an hour from Tanaris elementals; your share is 9.9 a day).

## Candidates the Classic tables point to (value per kill at today's prices; Classic rates, not Forever)
Toxic Horror is 17th of 554 open-world, non-elite mobs level 45+ by Classic value a kill (43s; Forever data says 50s),
21st per 1,000 health. Above it, among others:

| Mob | Zone, level | Classic value a kill | Mostly from | Forever data now |
|---|---|---|---|---|
| Scarlet Spellbinder | Western Plaguelands 57-58 | 2g 43s | Formula: Enchant Weapon - Crusader (0.7%, 293g; sells 0.3 a day in the region) | 3s 78c (Runecloth only) |
| Dark Caster | Eastern Plaguelands 56-57 | 1g 36s | Pattern: Wizardweave Turban (2%, 41g) | no row |
| Shadowmage, Dark Adept | Eastern Plaguelands 58-60 | 1g 15s-1g 18s | Recipe: Greater Shadow Protection Potion (1.9%, 47g) | no row |
| Deadwind Warlock | Deadwind Pass 57-58 | 92s | Formula: Enchant Bracer - Superior Strength (77g) | no row |
| Arkkoran Oracle | Azshara 54-55 | 89s | Pattern: Stormshroud Armor (35g) | no row |
| Gusting Vortex | Tanaris 43-45 | 86s | Breath of Wind (84% a kill, 95s) | no row |
| Whirling Invader, Cyclone Warrior | Silithus 57-59 | 76s-78s | Essence of Air (12%, 4g 61s) | no row |
| Living Storm | Tanaris 47-49 | 74s | Breath of Wind (67%) | no row |
| Scourge Warder | Eastern Plaguelands 55-56 | 57s | Essence of Undeath (85%, 44s) | no row |

The recipe drops are lotteries (a rare drop worth a lot, selling less than once a day). For a level 51, Tanaris air
elementals (Gusting Vortex, Living Storm) look strongest, but the realm only takes about 10 Breaths of Wind a day at
your share, so an hour of them would flood it (point 4).

## Progress
- **2026-11-20 Reading session done (step 1, 20 pages, no block).** The user: "Reading session first", then "maybe
  start with reading high interest, high level items and mobs first" (the order was changed to that). What Forever
  says, with each mob's own page now counting every drop and its coins:

  | Mob | Gold an hour (60 kills) | From | Sample |
  |---|---|---|---|
  | Arkkoran Oracle, Azshara 54-55 | 221g | Pattern: Stormshroud Armor 3 of 29 loots (34g) | tiny |
  | Dark Caster, Eastern Plaguelands 56-57 | 140g | Pattern: Wizardweave Turban 2 of 37 (42g) | tiny |
  | Scarlet Spellbinder, Western Plaguelands 57-58 | 101g | Crusader formula 5 of 955 (0.52%, 293g); Runecloth | solid |
  | Deadwind Warlock, Deadwind Pass 57-58 | 83g | Superior Strength formula 2 of 160 (77g), EZ-Thro Shell schematic | fair |
  | Gusting Vortex, Tanaris 43-45 | 53g | Breath of Wind 33 of 41 (80%), Elemental Air | small |
  | Toxic Horror, Felwood 53-54 | 36g | Essence of Water 85 of 617 (13.8%) and the rest of its loot | solid |

  The recipe drops sell less than once a day in the whole region (Crusader 0.3, Stormshroud 0.4): without a market
  limit (step 2) these rows promise gold nobody would pay. Coins from the pages' Quick Facts ("Worth"): about 5s a
  kill for the level 55-60 humanoids (Classic table: about 1s 30c), none for elementals. Scourge Warder drops no
  Essence of Undeath in Forever (Classic: 85% a kill); in Forever it comes mostly from Stratholme and Scholomance.
  Elemental Air's lowest listing jumped to 1g 20s (16:23) and 70s (17:23) while it sells for about 22s, which lifts
  the Desolace and Thousand Needles air elementals for now: step 2 should value an hour's loot at what it sells for.

- **2026-11-20 Market limit built (step 2; the user: "let's not forget about the other two gaps").** An hour's loot
  goes to the best way first, each only as far as it takes them in a day (`valuation.Valuer.lanes`, `unit_worth`):
  crafting as many as the recipe uses, the AH your share of the region's daily sales, the rest at a vendor's price.
  And a lowest listing 3x or more above what the item sells for counts at the sale price (`ah_price_doubtful` now
  includes `listed_far_above_sales`): Breath of Wind was listed at 98s 99c but sells for 9s 50c (realm average
  14s 48c). Result: 202 of 1,437 farming rows changed. Arkkoran Oracle 221g -> 11g an hour, Scarlet Spellbinder 101g
  -> 25g, Deadwind Warlock 83g -> 13g, the Desolace and Thousand Needles air elementals about 27g -> 6g, Gusting
  Vortex 12g -> 6g. Toxic Horror stays at about 35g an hour and is the best open-world mob farm the app has Forever
  data for; the hourly Top picks are Toxic Horror, Entropic Horror, Entropic Beast, Diseased Black Bear, Angerclaw
  Grizzly. Bags and the farm meter are unchanged (they value what you hold, not an hour a day).

- **2026-11-20 Kill speed built (step 3).** The kills-per-hour setting is for a typical normal mob of your level;
  each mob's pace = setting x typical health at your level / its health, between 0.5x and 1.5x (`Engine.kill_pace`).
  Its health: its Wowhead Forever page (Quick Facts) where read, else the typical health at its level (`MOB_HEALTH`,
  the median normal mob of the WoW Classic database, labelled a Classic rule; it matches Forever where a page shows
  health). A mob above your reach is paced at the level it needs (its "needs level" note). Final ranking, open world:
  Toxic Horror 32g an hour (54 kills: 3,293 health), Scarlet Spellbinder about 28g once you are 55+, Rock Stalker and
  Desert Rumbler (Silithus, small samples) 22-23g, Entropic Horror 15g. **Answer to the user's question: with Forever
  data, realistic prices and the market limit, Toxic Horror is the best open-world mob farm the app knows of.** Still
  open: mobs whose own page isn't read (most rows are a floor), and a reading queue ranked by gold at stake and level.

- **2026-11-28 Five more mobs' own pages (reading session 9, the queue's top five mobs).** Gold an hour at the
  2026-11-27 22:22 scan, with the market limit and kill speed (before: from item pages only, or no row):

  | Mob | Gold an hour | Kills an hour | Mostly from | Kills on the page |
  |---|---|---|---|---|
  | Plague Monstrosity, Eastern Plaguelands 57-58 | 50.40g (was 0.48g) | 61 | Essence of Water 12 of 75 (16%), 44.94g | 75 |
  | Plague Ravager, Eastern Plaguelands 55-56 | 43.08g (no row) | 65 | Essence of Water 6 of 60 (10%), 37.39g | 60 |
  | Blighted Surge, Eastern Plaguelands 54-55 | 26.62g (no row) | 70 | Essence of Water 3 of 59 (5%), 20.49g | 59 |
  | Mossflayer Cannibal, Eastern Plaguelands 57-59 | 21.18g (no row) | 74 | Powerful Mojo 18 of 305, 9.74g; Runecloth; 5s 30c a kill | 305 |
  | Rotting Behemoth, Western Plaguelands 55-56 | 16.91g (was 1.79g) | 65 | one Recipe: Greater Nature Protection Potion of 99, 6.74g; 4s 51c a kill | 99 |

  Plague Monstrosity and Plague Ravager are now 2nd and 4th of all mob farming rows (Wandering Skeleton first, 78g
  with drops partly known; Toxic Horror 3rd, 48.51g at this scan). Second-guessed: the three water elementals' samples
  are small (59-75 kills, just over the app's 50 for a solid rate), and no second source has them (Everloot: none of
  the five). Forever does drop Essence of Water more often than Classic on every mob read: Toxic Horror 85 of 617
  (13.8%, Classic 7.2%), Blighted Horror 7.8% (5.8%), Plague Monstrosity 16% (4.8%), Plague Ravager 10% (3.2%),
  Blighted Surge 5.1% (2.9%), so the higher rate is real, about twice Classic's on the solid sample. Plague
  Monstrosity's 16% is likely the high end: at twice its Classic rate (9.6%) it would make about 30g an hour. A
  re-read later (more kills recorded) settles it. The market limit is working: Essence of Water counts 4g 58s each
  from Plague Monstrosity's 10 an hour and 5g 77s from Blighted Surge's 3.5. Rotting Behemoth rests on one recipe drop
  in 99 kills (a guess, not a rate).

- **2026-11-28 Steady farms (reading session 10; the user: "consistent farms, not extremely low drops", target 100g an
  hour).** Rows are now ranked by their steady gold an hour (drops that come at least once an hour; rare ones shown
  apart), and unbound quest items (Vulture Gizzard, Basilisk Brain, Blasted Boar Lung, Scorpok Pincer) finally count at
  their AH price. Steady gold an hour, open world, 60 kills an hour for a typical level 60 mob paced by its health:

  | Mob | Steady / hour | + rare | Mostly from | Kills on the page |
  |---|---|---|---|---|
  | Toxic Horror, Felwood 53-54 | 60g 86s | 1g 34s | Essence of Water 9.9 an hour | 617 |
  | Plague Monstrosity, Eastern Plaguelands 57-58 | 60g 80s | 2g 53s | Essence of Water 9.8 an hour | 75 |
  | Plague Ravager, Eastern Plaguelands 55-56 | 44g 66s | - | Essence of Water 6.5 an hour | 60 |
  | Black Slayer, Blasted Lands 46-48 | 40g 49s | 2g 51s | Vulture Gizzard 26 an hour (90 kills: 2,578 health) | 4,578 |
  | Blighted Horror, Eastern Plaguelands 56-57 | 32g 90s | - | Essence of Water 4.9 an hour | 64 |
  | Rock Stalker, Silithus 57-58 | 32g 61s | - | Ironweb Spider Silk 40 an hour | 1,075 |
  | Greater Obsidian Elemental, Burning Steppes 55-57 | 30g 32s | 2g 10s | Essence of Earth 7.2 an hour | 466 |
  | Entropic Beast, Felwood 51-52 | 30g 1s | 4g 9s | Heart of Fire 15, Essence of Fire 4 an hour | 694 |
  | Redstone Crystalhide, Blasted Lands 51-52 | 29g 54s | - | Basilisk Brain 32 an hour | 1,208 |
  | Redstone Basilisk, Blasted Lands 47-48 | 26g 46s | - | Basilisk Brain 33 an hour | 1,597 |
  | Ashmane Boar, Blasted Lands 48-49 | 26g 4s | - | Blasted Boar Lung 44 an hour | 1,196 |
  | Scorpok Stinger, Blasted Lands 50-51 | 21g 44s | 1g 20s | Scorpok Pincer 31 an hour | 2,382 |

  None reaches 100g an hour at 60 kills. Ways toward it, for the user to weigh: kill faster (the setting is the user's
  real pace; every row scales with it), a zone with several steady sellers side by side (Blasted Lands: gizzards,
  brains, lungs and pincers), or skinning on top where the mob can be skinned. The market limit caps the essences (your
  share of 110 Essences of Water a day in the region), so two essence farms in one day share it. Second-guessing:
  Plague Monstrosity, Plague Ravager and Blighted Horror rest on 60-75 kills.
- **2026-12-06 Bigger samples (reading session 11: the 14 Nov material pages again).** The essence and cloth pages now
  carry 10-50 times the kills, and some farms came down to earth: Rock Stalker 28g 88s -> 13g 43s an hour (Ironweb
  Spider Silk 366 in 2,695 kills, was 1,075), Desert Rumbler 19g 28s -> 9g 98s, Blazing Invader 29g 98s -> 20g 76s,
  Legashi Satyr 12g 15s -> 7g 78s. Up: Dust Stormer, Silithus, 20g 50s -> 45g 86s (Essence of Air 121 in 511 kills,
  about 15 an hour), Timberweb Recluse 0g 77s -> 10g 75s, Withered Protector 2g 60s -> 9g 21s. New rows: Watery
  Invader, Winterspring, 51g 56s, but from 2 Essences of Water in 15 kills (marked small sample: out of Top picks),
  Desert Rager 13g, Felguard Sentry 9g 75s and Felwood's named demons. The top three are unchanged: Toxic Horror
  63g 91s, Plague Monstrosity 63g 75s, Black Slayer 63g 17s.
  Second-guessing: a mob's own page replaces what item pages say about it, whatever the sample. Essence of Water per
  kill, own page (read 2026-11-27) vs today's Essence of Water page: Plague Monstrosity 12 in 75 (16.0%) vs 43 in 398
  (10.8%); Blighted Horror 5 in 64 (7.8%) vs 53 in 399 (13.3%); Blighted Surge 3 in 59 (5.1%) vs 54 in 639 (8.5%);
  Plague Ravager 6 in 60 (10.0%) vs 61 in 623 (9.8%); Toxic Horror 85 in 617 (13.8%) vs 592 in 4,023 (14.7%). So the
  bigger, newer sample is ignored: Plague Monstrosity is probably overrated and Blighted Horror underrated. Worth
  changing so the larger sample wins per item (the user decides).
  **Done the same day (the user: "Yes, fix it here"):** per drop, the page with more kills wins (project log,
  Decisions 2026-12-06). Steady gold an hour now: Toxic Horror 68g 9s, Black Slayer 63g 18s, Blighted Horror 55g 50s
  (was 34g 18s), Plague Ravager 46g 7s, Dust Stormer 45g 86s, Plague Monstrosity 44g 10s (was 63g 75s), Blighted
  Surge 42g 51s (was 27g 98s), Ashmane Boar 35g 94s; Dark Caster (51g 88s) and Watery Invader (51g 56s) rest on small
  samples and stay out of Top picks.
- **2026-12-07 The Plaguebats' own pages (reading session 12).** The reading queue's three bat mobs in Eastern
  Plaguelands, with skinning: Plaguebat 20g 64s an hour (10,469 kills on Wowhead Forever; Evil Bat Eye, Large Bat Fang
  and Sleek Bat Pelt about 14 an hour each), Monstrous Plaguebat 20g 42s (2,737), Noxious Plaguebat 18g 53s (3,468).
  Hyjal Stag is new at 12g 76s. Same prices before and after (TSM updated in between). Steady farms, but about a third
  of the top essence farms.
- **2026-12-09 Reading session 13 (the queue's top 19).** Same prices before and after: mob rows 1,375 -> 1,402.
  Sky Shadow (Deadwind Pass, level 55-56) is now a steady farm from its own page: 18g 85s an hour (was 2g 60s from two
  item pages), 2,149 kills, Mysterious Unhatched Eggs, Elegant Writing Tools, Feathery Wings, Vibrant Plumes and more,
  each 15-65 an hour. Two rows rest on one pattern each: Blackrock Soldier (Burning Steppes) 30g 90s an hour, almost
  all from Pattern: Blue Suede Bracers (35 of 2,211 kills, 28g 70s, about 1.03 an hour), and Putrid Gargoyle (Eastern
  Plaguelands) 17g 91s from Pattern: Tooled Leather Bracers (35 of 1,505, 11g 79s, 1.5 an hour). Both pass the "at
  least once an hour" bar for a steady drop and fit the market (your share sells more than an hour's loot), so the
  rules count them; but an hour gives one or two of a single item, so a real hour swings between nothing and double.
  Worth a thought (the user decides): count a drop as steady only from 2 or 3 an hour, or show a range for rows
  that rest on one item.
- **2026-12-10 Reading session 14 (the Silithus Twilight mobs).** Both page sets run on the same prices and the same
  code: mob rows 1,402 -> 1,428 (with a gold an hour 777 -> 783); 214 rows changed (204 mob, 8 object, 1 herb, 1
  skinning). The four Twilight mobs' own pages make them steady farms in one camp: Twilight Stonecaller 16g 50s an hour
  (10g 53s steady; 472 kills on Wowhead Forever), Twilight Master 12g 74s (11g 17s; 563), Twilight Overlord 12g 20s
  (10g 16s; 781), Twilight Flamereaver 10g (8g 67s; 806); they were 11s to 1g 9s from item pages. An hour: about 12-15
  Encrypted Twilight Text (25s each), 41-55 Runecloth (1-3 a drop, from the pages' stack spreads), 5s 21c-6s 6c coins a
  kill at 58-72 kills (paced by their 3,297-4,120 health). The rest of each total is gear and potions under once an
  hour. Well below the best steady farms (Black Slayer 66g 93s, Toxic Horror 47g 31s, Ashmane Boar 43g 18s on the
  same run). Frostsaber Leather's page adds
  skinning to the five Winterspring Frostsabers (35% of Frostsaber Huntress kills skinned it, 1,004 of 2,863):
  Huntress 2g 88s -> 5g 17s, Stalker 2g 32s -> 4g 60s, Pride Watcher, Cub; their other drops still rest on 15-27 kills
  (small sample). Young Diemetradon (Un'Goro) is new at 1g 77s, steady 1g 52s from skinning. Second-guessed:
  - **Shellfish Trap (Desolace), an object row, 18s -> 5g 92s an hour**: 96% of it is Big Iron Fishing Pole, in 320 of
    21,240 opened traps (1.5%, a big sample) at 12g 70s; at the assumed 30 traps an hour that is one pole every 2.2
    hours. Mob rows split steady from rare drops; object rows don't yet, so this one reads like a steady 5g 92s. Worth
    a thought (the user decides): the same steady rule for object rows.
  - **Mount Hyjal herbs 27g 69s -> 29g 04s an hour**: the Marefoil node's own page adds Dreamfoil (0.93 a gather) and
    Death Lotus (1 in 16, 7g 71s), but drops Marefoil from 1.81 to 0.88 a gather: node pages give no stack sizes and
    its bigger sample wins (checklist A4). Fixed the same day (the user: "Yes, fix it here"): the item page's average
    stack is used, Marefoil 1.81 a gather again; on the afternoon's prices the row is 27g 23s -> 29g 26s an hour.
    Dreamfoil and Death Lotus still count one each until their pages are read again.
- **2026-12-11 Reading session 15 (the Silithus Dredge, Frostsaber, Deathlash Scorpid).** Both page sets on the same
  prices and code: mob rows 1,428 -> 1,470 (with a gold an hour 783 -> 802); 381 rows changed (320 mob, 28 mining, 22
  object, 9 herb, 2 skinning). New from their own pages, ranked among all 1,470 mob rows: Deathlash Scorpid (Burning
  Steppes) 3g 52s -> 20g 20s an hour, 24th (18g 58s steady: Large Scorpid Claw 297 of 596 kills at 14s, Glowing
  Scorpid Blood 100 at 34s, Mystery Meat; skinned 327 times); Frostsaber (Winterspring) 16g 06s, 36th (13g 98s steady:
  Tiger Meat, Long Soft Tail, Sabertooth Fang, Patch of Fine Fur; 1,896 kills, skinned 1,239 times); Dredge Striker
  (Silithus) 15g 63s, 40th (10g 56s steady: Sandworm Meat 1,749 of 4,644 kills at 34s); Twilight Geolord 2g 24s ->
  13g 07s, 55th (7g 79s steady, 5s 47c coins a kill); Dredge Crusher 11g 33s, 62nd (8g 86s). Still well below the best
  steady farms (Scarlet Spellbinder 89g, Wandering Skeleton 76g, Black Slayer 61g an hour on the same run). Second-guessed:
  - **Mount Hyjal herbs 28g 98s -> 37g 59s an hour**: Dreamfoil's re-read page gives its stack sizes on the Marefoil
    node (361 of 391 gathers, 1, 2 or 3 in about equal shares: about 2 a gather, was counted 1). Death Lotus's page
    (24 of 391 gathers) gives none, so it still counts one a gather. Herbs elsewhere rise 2-6% (Dreamfoil's bigger
    sample).
  - **Irontree Wanderer (Felwood) 10g 45s -> 8g 60s**: its Dreamfoil drop rested on 1 kill in 21 on the old Dreamfoil
    page; the new page no longer lists it. Its other herbs still rest on that same 21-kill sample (a floor, flagged).
  - Rows for mobs that appear on the read items' pages (Libram of Constitution, Scroll of Strength IV, world-drop gear)
    rise a little: their rare gear now counts, all flagged rare, so the steady rate doesn't move.

## Proposed next steps (the user decides)
1. **Wowhead reading session, 20 pages** (pace in CLAUDE.md): item pages Breath of Wind (7081), Essence of Undeath
   (12808), Elemental Air (7069), Globe of Water (7079), Formula: Enchant Weapon - Crusader (16252), Pattern:
   Wizardweave Turban (14505), Recipe: Greater Shadow Protection Potion (13499), Pattern: Stormshroud Armor (15753),
   Formula: Enchant Bracer - Superior Strength (16246), Recipe: Greater Nature Protection Potion (13496); mob pages
   (complete drops, greys too, and health) for Gusting Vortex, Living Storm, Toxic Horror, Scarlet Spellbinder,
   Scourge Warder, Whirling Invader, Dark Caster, Arkkoran Oracle, Deadwind Warlock, Shadowmage. Mob page ids: look up
   on the item pages' "Dropped by" tabs (QuestieDB has them too).
2. **Market limit on farmed loot**: an hour of farming a day counts at the AH price only as many as your share of the
   realm's daily sales; the rest at the next best price (vendor). Same idea as crafted worth (2026-11-15). Affects all
   farming rows (mobs, skinning, nodes, fishing, Farm rows).
3. **Kill speed from mob health and level** (from the mob pages as they are read; Forever data), instead of one pace
   for every mob.
4. Dungeon farms stay apart: to-do C4 (Dungeons view).

The analysis script (Classic dump, one-off): scratch only; rebuild from `wfm/classicdb.py` (`parse_tuples`,
`expected_items`) and the dump's `creature_template` (MinLootGold, MaxLootGold, LootId, health) and
`creature_loot_template` if needed again.
