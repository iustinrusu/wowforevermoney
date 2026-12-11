# Dungeons view (to-do C4, checklist C1): skipped by the user on 2026-12-11

**Status: not built.** After the questions below, the user said "actually let's skip dungeons too" and chose
"Nothing more: just the bug fix". This file keeps the research and the model in case it comes back. The bug fix (the
instance check from Forever's own tables) is done; see the project log, 2026-12-11.

The user's idea (2026-11-14), decided 2026-11-15: "build it, at a lower priority". Started 2026-12-11. The server is
at "many players at 60, next Molten Core and Onyxia" (Investments tab), so dungeon farming matters now.

## What the app already has (checked 2026-12-11)

- **456 dungeon mob rows** (Gathering, Mob farming, flag `dungeon`, value per kill only). **None has its own Wowhead
  Forever page read**: every value is a floor, built only from the item pages read so far (243). Dire Maul has the
  most counted (53 mobs), then Stratholme (51), Blackrock Depths (51), Blackrock Spire (68), Scholomance (38).
- **20 dungeon object rows** (chests, Gordok Tribute, Knot Thimblejack's Cache, A Dusty Tome), value per opening.
- **Forever's own game tables** (wago.tools, build 1.60.1.71346), not read by the app yet:
  - `Map`: every instance and its type (1 dungeon, 2 raid, 3 battleground);
  - `MapDifficulty`: each instance's player cap and reset interval (MC, BWL, AQ40, Naxx weekly; Onyxia and ZG/AQ20
    on their own shorter codes; dungeons no lockout);
  - `DungeonEncounter`: every boss by name and dungeon (BRD 22, Stratholme 20, Dire Maul 20, Scholomance 14).
    Matched by name to QuestieDB's mobs in the same dungeon: all but a few group fights ("The Seven", "Ring of Law").
  - **Forever's 9 new dungeons**: City of Dalaran, The Drowned City, Blackmaw Hold (55-60, Azshara), Alcaz Prison
    (48-53), Excavation Site: Wetlands, Ruins of Lordaeron, The Shaper's Terrace (58-60), Krol'dok Stronghold, The
    Hall of Thanes. QuestieDB has their mobs (Blackmaw Hold 33, all 7 bosses).
- **Bug found:** `gamedata.is_instance` uses a fixed list of Classic instance maps, so Forever's 9 new dungeons count
  as open world: their mobs get gold an hour and can reach Top picks ("Blackmaw Devotee in Blackmaw Hold" was called
  the best open-world farm for Mote of Unstable Magic). Fix: read instance maps from the game's `Map` table.
- **How many of each mob a run kills: no Forever source.** QuestieDB records one placeholder point per dungeon mob
  (no positions inside instances). The cMaNGOS Classic dump the app already has lists every spawn (Stratholme 472,
  BRD 1,120, Dire Maul 1,045, critters included): a WoW Classic fallback, labelled. None for the 9 new dungeons.
- **Instance limit:** reported for Forever as **5 instances an hour since the 2026-11-20 hotfix (10 before)**
  (MeinMMO, Guided News, Timesaver; Blizzard's own note not found; whether per character or account, and whether
  there is a daily cap, is not known). Shown with that source.
- **Pickpocketing:** Wowhead's Pickpocketing tab is already read with each mob page (13 mob pages have one) but not
  used. Junkboxes (Heavy Junkbox and the rest): no page read yet. Coins: Wowhead pages don't show them.

## The model

One row per dungeon (Dire Maul and Scarlet Monastery wings apart later, when spawns can be split by wing).

- **A run's loot** = every mob of the dungeon x how many a run kills x its value per kill, plus the dungeon's
  objects. Value per kill as mob rows have it (Wowhead Forever drops, coins from the mob's own page, Everloot gaps).
  Bosses from `DungeonEncounter`, counted once. Trash count: Classic spawns (labelled) where no Forever count exists;
  critters (no loot) drop out by value.
- **Your share:** coins and each tradeable item at 1 / group size (one player wins each roll). Skins in full when you
  skin (nobody else usually does). Bind-on-pickup gear: per the user's answer.
- **Steady and rare apart,** as mob rows: a drop that comes at least once an hour at your pace (your share) is steady;
  rarer ones (boss gear, recipes) are shown apart. Ranked by steady gold an hour.
- **Pace:** per the user's answer; capped by the instance limit (5 runs an hour).
- **Raids** (if the user wants them): the same rows with the raid's own cap from `MapDifficulty` as the group size,
  one run per lockout, so gold a run and a week, never an hour; never Top picks.
- **Pickpocketing** (if wanted): a "Pickpocket <dungeon>" row for rogues: each humanoid's pickpocket loot (its
  Wowhead Forever page) weighted by how many there are, x pickpockets an hour (a setting, never your logged pace),
  junkboxes valued by their contents. Coins not counted (no source): a floor, said on the row.
- **What it rests on:** each row names its sources (Wowhead Forever pages read, Classic spawn counts, the reported
  instance limit) and **lists the pages still unread**, by gold at stake.
- **Never Top picks** while trash counts are Classic, like dungeon mob rows today.

## Gold at stake per page (for the reading list; Classic loot and spawns only order it, never a value)

Top dungeon mobs (5-player only) by Classic loot x Classic spawns, none read yet: Whip Lasher (DM, x134), Scarshield
Legionnaire (LBRS, x48), Anvilrage Footman (BRD, x55), Gordok Mastiff (DM, x65), Firebrand Invoker (LBRS),
Anvilrage Guardsman (BRD), Skeletal Guardian (Strat), Petrified Treant (DM), Blackhand Elite, Blackhand Veteran,
Blackhand Assassin (UBRS), Mana Remnant (DM), Rage Talon Dragonspawn, Quartermaster Zigris (boss), Plague Ghoul
(Strat), Gordok Brute, Blackhand Iron Guard, Firebrand Pyromancer, Mangled Cadaver (Strat), Fireguard Destroyer
(BRD). Scholomance Necromancer (Dark Rune) is 23rd, Crimson Guardsman (Righteous Orb) 30th. The view will keep this
list live (`coverage`'s queue leaves dungeon-only items out "for the Dungeons view").

## The user's answers (2026-12-11)

1. **Group size: a setting, 5 by default** (1 for solo farming).
2. **Run time: guessed per dungeon from its size, editable** (your own minutes for any dungeon).
3. **Bind-on-pickup gear** (the user: "when you vendor items you don't share with others, but chance you get the item
   is 1/5 if all greed, and different if combination of needs and greeds"): its full vendor price x your chance to win
   it, 1 / group size when everyone greeds; the row says needs change it (less when someone else needs it, more when
   you need it and they greed). The same chance for every rolled item.
4. **Raids: skipped** ("I think we can skip raids"). **Rogue pickpocket runs: in.**
5. The reading list: to be proposed once the view shows what is unread.

## Progress

- 2026-12-11: research and this plan; the user's answers above; then skipped (dungeons and raids). Done instead: the
  instance check reads Forever's Map and LFGDungeons tables (the 9 new dungeons are dungeons; open-world Westfall is
  no longer one). If it comes back: build rogue pickpocket runs first (the user's main is a level 60 rogue), then
  dungeon runs; read the mobs' own Wowhead Forever pages (drops, pickpocketing, coins) by gold at stake (list above).
