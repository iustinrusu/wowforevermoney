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

- 2026-12-11: data checked, prototype on Eastern Plaguelands, this plan; the user's answers above; mob rows capped.
  To build later: the areas themselves (circles of about 8 map units around dense points, the best non-overlapping per
  zone, kills spread by spawn points and capped by respawn, chest and node spots beside, GatherLite for chest
  positions), shown as Gathering, "Farm areas".
