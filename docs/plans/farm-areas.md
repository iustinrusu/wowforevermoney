# Farm areas ("goldilocks farms"): mobs, chests and nodes close together

The user's idea (2026-12-11): "a system that also takes spawn coordinates and finds concentrated areas that contain
multiple mobs, chests, etc. those are the goldilock farms", from farming Eyeless Watchers, Death Singers, Blighted
Horrors and Plague Monstrosities together in Eastern Plaguelands, with Thorium Lockboxes and Solid Chests about.

## What the data has (checked 2026-12-11)

- **Where mobs and objects spawn, in Forever:** QuestieDB's spawn points with map coordinates (x, y in 0-100 per
  zone). Eastern Plaguelands: 1,062 points of mobs with a farming row, 25 chest points. GatherLite (Forever, from
  Wowhead's maps) has more chests (97 points in Eastern Plaguelands) and herb and ore nodes.
- **What each is worth:** mob rows (value per kill, Pick Pocket for a rogue, skins), chest and object rows (value per
  opening, now from their own pages for the high-level chests), herb and ore rows.
- **How fast mobs come back:** no Forever source. WoW Classic's database (cMaNGOS) has a respawn time per spawn point:
  5.75 minutes for most open-world mobs in Eastern Plaguelands. A labelled guide, like the kill pace.
- **Why it matters beyond chests:** a mob row assumes you kill that one mob 60 times an hour, whatever its number of
  spawn points. Eastern Plaguelands has 8 Blighted Horror points and 5 Plague Monstrosity points: at a 5.75-minute
  respawn the most you could kill is 83 and 52 an hour standing still, and they are spread over about 20 x 18 map
  units, so their "30g an hour" rows are an upper bound nobody reaches. An area row counts what really spawns there.

## The model (a first prototype ran on Eastern Plaguelands)

- **An area:** a circle of about 8 map units (about 300 yards) around a dense point; the best non-overlapping ones per
  zone.
- **Kills an hour:** your kills-per-hour setting, spread over the mobs in the area in proportion to their spawn points
  (you kill what is in front of you), each capped by its spawn points x 60 / its respawn minutes (WoW Classic's
  respawn, labelled); scaled by each mob's health as mob rows are.
- **Value:** each mob's value per kill (drops, coins, Pick Pocket for a rogue, a skin if you skin) x its kills; plus
  chests and objects in the area: their spawn points and worth per opening (shown; how many you find an hour is not
  known), and herb and ore nodes for a gatherer.
- **Prototype result:** around 44, 35 in Eastern Plaguelands: Monstrous Plaguebats 11 points, Blighted Horrors 5,
  Plague Monstrosities 4, Carrion Devourers 9: about 15g 50s an hour at 60 kills (Eyeless Watchers and Death Singers
  count at 3-4s a kill until their own pages are read). Around 53, 74: Plague Ravagers 10, Blighted Surges 8,
  Plaguebats 6: about 16g 60s.
- **Shown:** Gathering, a "Farm areas" choice: one row per area with its zone, the map coordinates of its centre (for
  a /way waypoint), gold an hour, what is in it (mobs with points, chests, nodes), what it rests on.

## The user's answers (2026-12-11)

1. **Build it later** (this plan and the prototype stay).
2. **Cap the single-mob rows by spawn points and respawn: yes**, done the same day (`Engine.mob_spots`).
3. **Chests in an area: shown beside its gold an hour**, not counted (how many you find an hour is not known).

## Progress

- 2026-12-14, later: **contested spots, an open question for the user.** The user: "some areas are contested, like
  areas with black slayers, everyone goes for them, so I might not get every one that spawns". Checked: Wowhead
  Forever's loot counts per spawn point (the mob's own page, else its item pages) as a measure of traffic, over 826
  open-world mob rows: median 162 kills a point, 90th percentile 783. The busiest are levelling quest mobs (Zanzil
  Hunter 5,085, Crystal Spine Basilisk 2,627). Black Slayer is 163, the median, though far above the endgame farms
  (Blighted Horror 8, Dust Stormer 3). Counts also depend on which page was read and when. So the data can't say which
  spots are contested. Proposed: a setting "where others farm too, you get about N% of the spawns" (50% by default)
  and an "Others farm here" switch per mob (its row and inside areas), saved in settings. A marked mob counts only
  that share of its respawns, on its row and in every area. Example: Black Slayer's 336-an-hour limit at 25% is 84,
  under the 90 pace. Wowhead's kills per point shown in a mob's details as a hint, not counted. The alternative,
  marking mobs automatically from that number, would often be wrong. Waiting for the user's choice.
  **The user chose "Guess from Wowhead" (2026-12-14), built the same day.** A level band was needed: among level 40+
  mobs with 3+ points Black Slayer is at the 79th percentile (median 3.8 a point a day), and against mobs within 10
  levels it is 2.3 times typical. Within 3 levels it was only 1.4 times (questers at 45-51 kill a lot): too narrow.
  Per day, not per loot: each page's count runs since Forever opened (about 6 Nov 2026), so a page read in November
  counts fewer than one read in December. The rule (`Engine.busy_share`): up to 1.25 x the median of mobs within 10
  levels (3+ spawn points, 20+ mobs) counts as typical, all spawns yours; above it 1.25 x typical / its own, at least
  10%. Applied: a mob row's kills an hour x share (looking for the rest kills nothing); in an area, points x share for
  both the sharing and the respawn limit (the mobs beside it fill the time). Flag "busy farm" under 80%. Setting
  `busy_farms` (on). On real data: 338 of 1,507 mob rows flagged, 580 with no guess (no counts read, or too few mobs
  at their levels); Black Slayer 56g 70s -> 30g 58s an hour (54%), Toxic Horror 36g 30s -> 15g 62s (43%); the quiet
  Eastern Plaguelands and Silithus farms unchanged; the plan's farming hour moves to Dust Stormers in Silithus (43g
  73s, about 19 times quieter in loots a day). Areas: Blasted Lands around 56, 18 28g 21s -> 26g 51s (Black Slayers 15
  -> 9 kills an hour). Without the 1.25 slack, 479 rows were flagged and Black Slayer came to 24g 46s.
- 2026-12-14: first version built (the user: "C5"). `wfm/farmareas.py` (the pure part: `allocate`, `evaluate`, `find`),
  `Engine.farm_areas`, kind `farm_area`, Gathering "Farm areas" and its details drawer, `/api/opps?key=` (an area's
  mobs and chests open their own rows). As planned: circles of 8 map units, at most 3 a zone that don't overlap, at
  least 4 mob spawn points; every spawn point in a 1.5-unit square tried as a centre, the best moved to the middle of its
  points. Kills shared by spawn points, each mob at its own pace before its row's spawn cap (`kill_pace`), capped by
  points x 60 / respawn, the time a capped mob leaves going to the others; when all are capped, the rest of the hour
  is waiting (flag "waiting for respawns"). Ranked by the steady part, like mob rows.
  Decided while building (Claude's calls, to look at with the user):
  - Kills are shared only between mobs with a Mob farming row. Hostile mobs without one are named in the details
    and the row is flagged "other mobs in the way" when they have half as many spawn points as the counted mobs or
    more (79 of 120 areas on 14 Dec): sharing kills with them at 0 would undercount where you can pick your targets.
  - Nodes are counted as distinct spots per kind: QuestieDB puts several ores at the same spots (Gold, Mithril,
    Truesilver and Thorium at the same 9 in Blasted Lands).
  - Chests and nodes from QuestieDB's Forever spawns (as the chest rows; GatherLite's positions are not kept in memory).
  - Not in Top picks, the plan or what your time is worth yet (a view only), since every area rests on WoW Classic
    respawn times more than a single mob row does.
  On real data (14 Dec): 120 areas in 41 zones, about 1 s of a recalculation. Best steady gold an hour: Silithus
  around 17, 26 (Dust Stormers) 42g 38s, Silithus around 36, 18 35g 77s, Blasted Lands around 56, 18 (Scorpok
  Stingers, Black Slayers) 28g 21s. Eastern Plaguelands around 45, 40, the prototype's spot, 15g 42s (the prototype:
  15g 50s). The single Black Slayer row says 56g 70s an hour, 90 kills of one mob spread over 28 points across the
  zone; the best area with Black Slayers in it (4 of their points, among 16 Scorpok Stingers) makes 28g 21s.
  Left for later, if wanted: areas in Top picks and the plan; reading the other mobs of the best areas (a reading queue
  input); GatherLite's chest positions (more points than QuestieDB).
- 2026-12-11: data checked, prototype on Eastern Plaguelands, this plan; the user's answers above; mob rows capped.
  To build later: the areas themselves (circles of about 8 map units around dense points, the best non-overlapping per
  zone, kills spread by spawn points and capped by respawn, chest and node spots beside, GatherLite for chest
  positions), shown as Gathering, "Farm areas".
