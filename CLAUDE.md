# Gold Ever After (WoW Forever Money): notes for Claude

A local Python app (web page at http://127.0.0.1:8765) that ranks every way to make gold in **WoW: Forever**
for the user's characters, using TSM auction data plus game data and addon data. User-facing docs: `README.md`.

**Open work and decisions, the user's checklist: `docs/plans/open-items-and-decisions.md`** (when the user asks
what's left or about the decisions, go through every item). **To-do list: `docs/plans/TODO.md`.** When the user says "start doing the things on the todo list", work through it
in order (each item points to a plan file with the full brief).

**Read `docs/PROJECT_LOG.md` at the start of every session.** It holds the decisions made so far and why,
facts we verified, open items, and a dated change log. Add to it before ending any task that changed
behaviour, made a decision, or verified a fact. Earlier chats were long and got compressed, so the log is the
memory of the project, not the chat.

## Standing rules from the user

- **All data must be for WoW: Forever. This is imperative.** Prefer Forever sources (TSM Forever-EU,
  wago.tools `wowf` build, QuestieDB Forever, SkillUpForever, Wowhead `/forever/`, the user's own addon
  logs). Data from another version (Classic, cMaNGOS, Era, retail) is only a fallback. It's labelled with
  its version on every row, never presented as Forever fact, and can't reach Top picks until Forever data
  (the user's catches/logs or a Wowhead Forever check) confirms it.
- **Think broad.** Cover all items and every way to make money (crafting in any profession, vendor flips,
  AH flips, farming, fishing, snipes...). The user's examples are samples, not the scope. Never gate by level
  or skill. Show what's doable now first, but never hide the rest.
- **Accuracy first.** Data must never be silently stale. Every number shows its source. Add tests for each
  calculation. In reviews, second-guess every decision, double-check accuracy against a second source,
  and look for better alternatives.
- **Addons update almost daily.** Anything read from an addon is re-read automatically when its files change.
- **Wowhead:** never bulk-scrape or get around their bot blocking (pages return 403 to scripts). Allowed:
  linking to Wowhead, the public tooltip API (slow, cached), and reading a short list of pages in the
  browser pane when asked. The user's decision (2026-11-14): if no bulk Forever source exists, read the top 100 of
  the coverage queue at one page a minute, stopping at the first block (`docs/plans/material-coverage.md`).
  Reading order since 2026-11-20 (the user: "high interest, high level items and mobs first"): the Data health check
  "Wowhead reading queue", items and mobs together by the gold a day the app can't see yet (`coverage.reading_queue`).
  Pace from 2026-11-15 (the user left it to Claude, after one 403 at page 77 that lifted within 30 minutes):
  one page every 2 minutes, at most 20 a session; at a 403 stop, then try one page after 30 minutes, 2 hours, the next day; after a second block, 5 a session.
- **Downloads:** approved by the user (2026-11-15: "I approve downloads too"): no need to ask first; say afterwards
  what was downloaded (file name, source, size), in chat and in the project log. Addons stay the user's (CurseForge).
- **Usage limits:** when usage is getting tight, don't interrupt a task midway: finish the current piece,
  commit it, write the remaining steps into a plan file in `docs/plans/` (and note them in the project log),
  and set a one-time reminder for after the limit resets. The user said this should always be done.
- **Scheduled tasks are reminders only.** A scheduled task never does the work: it only reminds the user and
  points to the plan file. The user starts the work themselves (user's rule, 2026-11-13).
- **Explain everything plainly.** Every number, column and note in the app has a clear explanation in plain
  language (hover help, "how this is worked out", full-sentence notes); no cryptic few-word labels. UI:
  readability and usability first, then the WoW theme.
- **Addons:** public addons are installed by the user through the CurseForge app; our ForeverMoneyBridge comes
  with the app. Recommend, never download addons yourself.
- **Privacy:** never send the user's name, email, or character names to outside services (GitHub included: no
  real character names in tests, docs or commits; use made-up names). HTTP requests use
  the generic User-Agent `WoWForeverMoney/0.1 (personal gold tool)`.
- **Git:** remote is https://github.com/iustinrusu/wowforevermoney.git (branch `main`). Always commit and
  push each finished piece of work without asking (the user's standing permission for this project,
  2026-11-14). Never commit `data/` (caches, price history, logs, settings) except the
  hand-curated `data/tips.json` and `data/investments.json` (the Wowhead Forever pages, `data/wowhead_forever_*.json`,
  stay local since the repo went public on 2026-11-15: never commit them; friends get them through the encrypted
  `data/wowhead_forever.pack` (`wfm/datapack.py`, key = setting `data_key`, rebuilt by `.githooks/pre-commit`); the starter price history
  `data/market_seed.json.gz` is not on main: `.githooks/pre-push` replaces the branch `market-data` with one commit
  holding only the latest file on every push; enable per clone with `git config core.hooksPath .githooks`), and never commit the WoW account folder
  number or other account identifiers.

## Run, test, audit

Python 3.13: `%LOCALAPPDATA%\Programs\Python\Python313\python.exe` (only dependency: cbor2).

```bash
python run.py --no-browser --port 8765
python -m unittest discover -s tests -t .      # the farm meter tests need `pip install lupa` (Lua 5.1); skipped without
python -m wfm.audit
python -m wfm.anomalies
python -m wfm.classicdb --update
python -m wfm.everloot --update                # Everloot's drop rates again (the key in Settings, never logged)
python -m wfm.profile                          # copy the addon into WoW now (then /reload in game)
```

**Addon logs, read them first when the user reports an addon problem** (ask for a `/reload` so WoW writes them):
`ForeverMoneyBridgeDB.log` in `SavedVariables/ForeverMoneyBridge.lua` (Gold Ever After: the meter's every count and
skip, the box watcher, the loot log, errors; last 600 lines) and `TargetKitDB.log` in `SavedVariables/TargetKit.lua`
(every press, what it saw and chose, what came of it, settings at login, keys, errors; last 2000 lines). Always on.
In game: `/gea log`, `/tkit log`.

After every change to `addon/`, run `python -m wfm.profile` straight away. The app copies the addon only when it starts,
so while it's closed a fix never reaches the game (2026-11-27: the user tested the 1.6.4 box fix on 1.6.3).

Only one copy of the app runs at a time (it holds a mutex on port 47651). The browser pane's `preview_stop`
doesn't kill the python process on this machine, so stop it by PID.

## Code map

| File | What it does |
|---|---|
| `wfm/paths.py` | finds the WoW install, addon folders, SavedVariables, client build |
| `wfm/tsm.py` | parses TSM `AppData.lua` (base-32 numbers; sale % and sold/day are raw/1000) |
| `wfm/tsmdestroy.py` | TSM's disenchant table (its Forever section) from the user's TSM install: the disenchant fallback where an item's Wowhead Forever page has no counts |
| `wfm/gamedata.py` | wago.tools DB2 CSVs pinned to the client build: items, recipes, zones, which maps are dungeons (`Map`, `LFGDungeons`: `is_instance`); in-game checks overlaid, except fields a patch changed since the check (`patch_changes`) |
| `wfm/questie.py` | QuestieDB baked TOC (base64 CBOR): vendors, NPC drops, objects; drop rates |
| `wfm/foreverrecipes.py` | ForeverRecipes, the main recipe source (`merged`): which recipes, skill and level, trainer fees, poisons, where each recipe is learned (trainers, vendors, drops, quests), disenchanting (Classic table) |
| `wfm/skillup.py` | SkillUpForever, optional since 2026-11-19 (fills gaps: rank training, vendor stock limits); saves a copy of its tables to `data/skillup_saved.json` for when the user deletes it |
| `wfm/interactions.py` | every way an item is made (recipes, item uses, other spells) and whether the app counts it; `python -m wfm.interactions` |
| `wfm/markets.py` | Market tab "Biggest markets": every item that sells, ranked by price and market size, how it's obtained, the app's way in |
| `wfm/classicdb.py` | cMaNGOS classic-db fishing/pool tables (Classic 1.12: fallback only, never Forever fact) |
| `wfm/fishing.py` | fishing spots, your catch logs + Wowhead Forever counts, got-away and pace model |
| `wfm/hotfix.py` | decodes the client's hotfix cache (DBCache.bin): exact Forever item data and recipe materials (SpellReagents, amounts judged by where they sit: `TUNED`); layout checked by fit (structure, fields), carried over from earlier builds or the seeds `wfm/hotfix_layout*.json`, else inferred within a step limit |
| `wfm/skinning.py` | skinning spots from Wowhead Forever "Skinned from" counts |
| `wfm/wowhead_items.py` | Wowhead Forever item/object/npc pages read by hand: format, importer, mob drops, node yields |
| `wfm/valuation.py` | an item's worth through every channel (AH, vendor, craft, open it) |
| `wfm/lua.py` | Lua table parser for SavedVariables and addon data files |
| `wfm/profile.py` | characters from ForeverMoneyBridge + TSM; auto-fills settings |
| `wfm/world.py` | loads every source, tracks freshness, reloads on file change |
| `wfm/pricing.py` | buy/sell quotes and flags; money formatting; listings a sale, deposits lost, buying several (estimate) |
| `wfm/deposits.py` | AH deposits as the game states them (ForeverMoneyBridge 1.6.12 measures them when the AH opens): the rule per listing time, sale mails |
| `wfm/engine.py` | all opportunity calculations and top-pick sections |
| `wfm/levelling.py` | levelling planner: cheapest whole path between two skills (which recipes to learn, then each point; AH, vendor, disenchant back; shopping list) |
| `wfm/advisor.py` | profession advisor (Professions tab): each profession now, at full skill, cost to get there |
| `wfm/recipefinder.py` | recipe finder (Professions tab): every recipe you have to learn, every way to get it (trainer, vendor, AH, drops with Wowhead Forever counts first, quests), cheapest in gold, what its craft earns, get it ahead of the next phase |
| `wfm/altplanner.py` | alt planner (Professions tab): which professions another character should take, given who already has what; gold a week added, cost to get there |
| `wfm/everloot.py` | Everloot drop rates (player uploads, CC BY-SA): cross-checked against Wowhead on Data health |
| `wfm/niches.py` | Niches tab: items that sell every day, are thinly listed, and you can supply |
| `wfm/gatherlite.py` | GatherLite's Forever node and pool positions per zone (UiMap tables), compared with QuestieDB |
| `wfm/sniper.py` | Flips tab: items worth adding to TSM's Sniper, from our snapshots (no snipe suggestions) |
| `wfm/done.py` | done for today: ticks per character and day; the next best takes the place |
| `wfm/updater.py` | update on start: pulls the latest main (setting `auto_update`); run.py restarts on new code |
| `wfm/plan.py` | "Your plan for today": cash-in, cooldowns, routines, snipe, farming, big flip, goal as ranked steps |
| `wfm/history.py` | SQLite price history: every realm scan for 14 days, then daily candles for a year |
| `wfm/demand.py` | Market tab "Demand trends": items selling more or less than 2-4 weeks ago (region sold a day, weekly medians, against the typical item), and peak and fade (rising, at its peak, turning down, faded: flags on rows and My bags, alerts); also a signal on the item view and a line on Investments |
| `wfm/market.py` | Market tab: one item's history, trends and market signals (sentiment) |
| `wfm/progression.py` | Investments tab "Where the server is": the stage from Forever data (raid drops trading, endgame goods' share of gold traded), what rose before the next phase in Classic (`data/investments.json` "server_phases", labelled), alerts on a new stage |
| `wfm/investments.py` | Investments tab: curated list (`data/investments.json`), trends, vendor floor, progression gauge |
| `wfm/alerts.py` | change events and Windows toasts |
| `wfm/tooltips.py` | slow cached Wowhead tooltip fetch for items missing from the game tables |
| `wfm/audit.py` | cross-source accuracy checks (shown on the Data health tab) |
| `wfm/anomalies.py` | price checks every run: second opinion at typical prices, crafted worth, TSM data monitor; `python -m wfm.anomalies` |
| `wfm/coverage.py` | which traded materials/items lack Forever source data; the Wowhead reading queue (items and mobs by gold you can't see yet, high levels first) |
| `wfm/classicrewards.py` | WoW Classic box coins and quest rewards (cMaNGOS dump, cached): shown in an item's details, never counted (checklist B4) |
| `wfm/classicspawns.py` | WoW Classic respawn minutes per mob (cMaNGOS dump, cached, spawn groups included): caps a mob row's kills an hour with its Forever spawn points, labelled |
| `wfm/classicmobs.py` | WoW Classic mob loot from the cMaNGOS dump, cached: only picks the reading queue's order, never a value |
| `wfm/farmareas.py` | Gathering "Farm areas" (to-do C5): dense circles of mob spawn points per zone, kills shared by points and capped by respawn (`allocate`); `Engine.farm_areas` adds the rows, chests, nodes and other mobs beside |
| `wfm/app.py` | HTTP server, JSON API, SSE live updates, watcher loop |
| `tools/wowhead_reader.js` | reads the one Wowhead Forever page open in the browser pane (set up as `localStorage.wfm_fn`; pages are opened by hand at the pace above) |
| `tools/receive_batch.py` | saves a session's batch of pages from the Wowhead tab exactly (the tab navigates to it with the batch in the URL fragment; 127.0.0.1 only), then `python -m wfm.wowhead_items import` |
| `tools/preview.py` | a read-only copy of the app on port 8797 (launch config `wfm-preview`): works everything out once with the code as it is, writes nothing, for checking a change in the browser while the real app runs |
| `tools/compare_pages.py` | after an import: the engine with the old pages file and the new one, same prices and code; what changed and what it rests on |
| `tools/screenshots.py` | pictures of every tab, wide and 375 px, plus sideways-scroll and console checks (`python tools/screenshots.py before`) |
| `web/` | the page (index.html, app.js, style.css) |
| `addon/ForeverMoneyBridge/` | our WoW addon; copied into AddOns when the app starts |
| `extras/TargetKit/` | our addon outside the app (never installed by it): TK Find, TK Pickpocket, TK Sap macros (TargetKit writes its choice into them, out of combat; no secure buttons since 1.4.0), minimap window for keys and the find list; copy into AddOns by hand (its README) |
| `data/` | caches and user state (not versioned, except the hand-curated `data/tips.json` and `data/investments.json`) |
