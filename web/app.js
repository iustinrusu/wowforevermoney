'use strict';
// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const api = async (path, opts) => { const r = await fetch(path, opts); if (!r.ok) throw new Error(await r.text()); return r.json(); };
function money(c) {
  if (c === null || c === undefined || isNaN(c)) return '<span class="pill">–</span>';
  const neg = c < 0; c = Math.round(Math.abs(c));
  const g = Math.floor(c / 10000), s = Math.floor(c / 100) % 100, cc = c % 100;
  let out = '';
  if (g) out += `<span class="g">${g.toLocaleString()}g</span> `;
  if (g || s) out += `<span class="s">${s}s</span> `;
  if (!g) out += `<span class="c">${cc}c</span>`;
  return `<span class="money${neg ? ' neg' : ''}">${neg ? '-' : ''}${out.trim()}</span>`;
}
const num = (v, d = 1) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString(undefined, {maximumFractionDigits: d});
const chg = (v, d = 0, color = true) => (v === null || v === undefined) ? '<span class="pill">–</span>' : `<span class="${color ? (v > 0.005 ? 'up' : (v < -0.005 ? 'down' : '')) : ''}">${v > 0 && color ? '+' : ''}${(v * 100).toFixed(d)}%</span>`;
const daysText = (d) => `${num(d, d < 10 ? 1 : 0)} ${Math.abs(d - 1) < 0.05 ? 'day' : 'days'}`;
// ROI, return on investment (the user, 2026-11-27): profit each after the AH cut / what one costs up front, as a share
// (0.5 = 50%), worked out in Python (pricing.roi); null where nothing is paid up front (farming costs time, not gold)
const roiText = (v) => (v === null || v === undefined) ? '–' : `${num(v * 100, Math.abs(v) < 0.1 ? 1 : 0)}%`;
const roiHtml = (v) => (v === null || v === undefined) ? '<span class="pill">–</span>' : `<span class="${v > 0.005 ? 'up' : (v < -0.005 ? 'down' : '')}">${roiText(v)}</span>`;
// what the ROI means for 1g, to the copper under 1g and to the nearest silver above (moneyText drops the copper there)
const roiGold = (v) => { const c = Math.abs(v) * 10000; return moneyText(c >= 10000 ? Math.round(c / 100) * 100 : c); };
const roiMeans = (v) => v >= 0 ? `every 1g you put in earns ${roiGold(v)} on top of getting it back` : `every 1g you put in loses ${roiGold(v)}`;
const ROI_TIP = 'Return on investment (ROI): the profit on one, after the AH cut, as a share of what one costs you up front. 50% means every 1g you put in comes back as 1g 50s when it sells; 200% means it comes back three times over. In it, as in the profits: the deposits lost on listings that don\'t sell (once your game has told the app the deposit) and buying a day\'s worth of an ingredient (an estimate). Not in it: the recipe\'s own price (a one-off: the row says when it pays back) and a tool you keep (a Salt Shaker). It says nothing about how fast it sells: a high ROI on something that sells once a week ties your gold up for a week (see "Sales a day"). Most useful when your gold is short: the highest ROI makes each gold work hardest. "at usual" / "up to" below it: the same at the other sale price shown under the profit.';
// a row's ROI at its other sale prices (row details), each only where it reads differently from those before it
const roiOthers = (o) => {
  const d = o.detail || {}, seen = new Set([roiText(o.roi)]);
  return [['at its usual sale price', d.at_usual], ['at the current lowest listing', d.upside],
    ["at the region's average sale price", d.roi_at_avg_sale !== null && d.roi_at_avg_sale !== undefined ? {roi: d.roi_at_avg_sale} : null]]
    .filter(([, u]) => u && u.roi !== null && u.roi !== undefined && !seen.has(roiText(u.roi)) && seen.add(roiText(u.roi)))
    .map(([what, u]) => `<div class="pill">${esc(what)}${u.price ? ` (${esc(moneyText(u.price))})` : ''}: ${roiText(u.roi)}</div>`).join('');
};
const ROI_NONE ='No ROI: nothing is paid up front for this (farming costs time, not gold, and some crafts have no priced ingredient), so there is no return to measure.';
// a craft whose cooldown sets the pace: its profit comes once a cooldown, on the day you craft it (the user, 2026-11-20)
const cdHours = (o) => { const d = (o && o.detail) || {}; return d.cooldown_limits && d.cooldown_hours ? d.cooldown_hours : 0; };
const cdEvery = (h) => h >= 24 ? daysText(h / 24) : `${num(h, h < 10 ? 1 : 0)} ${Math.abs(h - 1) < 0.05 ? 'hour' : 'hours'}`;
const cdTip = (o) => `Its cooldown allows one craft every ${cdEvery(cdHours(o))}, so it earns ${moneyText(o.profit_unit)} on the day you craft it and nothing in between. Averaged over those days that is ${moneyText(o.daily)} a day, the figure used to rank it against things you can do every day.`;
const ago = (ts) => { if (!ts) return 'never'; const s = Date.now() / 1000 - ts; if (s < 90) return `${Math.round(s)}s ago`; if (s < 5400) return `${Math.round(s / 60)} min ago`; if (s < 172800) return `${(s / 3600).toFixed(1)} h ago`; return `${(s / 86400).toFixed(1)} days ago`; };
const KIND = {mob_spot: 'Mob farming', farm_area: 'Farm area', object_spot: 'Opening objects', farm_zone: 'Farming spot', craft: 'Craft', vendor_flip: 'Vendor → AH', ah_to_vendor: 'AH → vendor', realm_dip: 'Cheap relist', gather: 'Farm', fishing_zone: 'Fishing spot', fishing_spot: 'Fishing spot'};
const FLAGS = {
  none_listed: ['warn', 'nothing listed now', 'No listings on your realm right now; price is the market average'],
  no_realm_data: ['warn', 'region price only', 'No realm data; using the region average'],
  sells_lower: ['warn', 'sells for less', 'Listed well above what it actually sells for (region average sale price): at the lowest buyout it may not sell. Settings can value it at actual sales instead'],
  no_sales_data: ['bad', 'no sales data', 'TSM has no recorded sales for this item'],
  above_region: ['warn', 'above region', 'Lowest listing is far above the region average'],
  slow_seller: ['bad', 'slow seller', 'Sells less often than your minimum'],
  hard_to_sell: ['bad', 'barely sells', 'Under 1 sold a day in the whole region, under 1 in 10 listings sells, or your realm already has over 10 days of the region\'s sales listed. Never suggested; open the row for the numbers'],
  slow_to_sell: ['warn', 'slow to sell', 'Under 1 in 4 listings sells: expect to relist a few times, losing the deposit each time one expires (counted in the profit once your game has told the app the deposit). Ranked lower'],
  crowded: ['warn', 'crowded', 'Your realm already has over 3 days of the whole region\'s sales listed: expect undercutting and waiting. Ranked lower'],
  cant_afford: ['bad', "can't afford", 'Costs more than the gold you have set'],
  unverified_recipe: ['bad', 'unverified recipe', 'Not in ForeverRecipes\' list of recipes you can learn in Forever (SkillUpForever\'s, when ForeverRecipes is not installed)'],
  skill_estimated: ['', 'skill level estimated', 'Exact skill requirement unknown; estimated'],
  sell_to_vendor: ['good', 'vendor sale', 'Selling to a vendor beats the AH'],
  mat_not_listed: ['warn', 'an ingredient isn\'t listed', 'An ingredient has no listings right now'],
  bulk_estimate: ['', 'bulk buying counted', 'You buy a day\'s worth of an ingredient at once, and only the first few are at the lowest listing. The cost counts the later ones dearer: an estimate from TSM\'s lowest listing, how many listings there are and its average of the cheapest listings at the last scan. The ingredients table says how many and at about what price'],
  bulk_deep: ['warn', 'buys deep into the listings', 'A day\'s worth of an ingredient is more than the cheapest 15% of your realm\'s listings, and TSM says nothing about the prices beyond them. Counted at TSM\'s average of the cheapest listings, so the real cost is likely higher'],
  server_mats: ['good', 'materials from the server', 'The Forever server changed what this recipe takes (a hotfix: on 9 Dec 2026 over 150 recipes got cheaper), and the game files still list the old materials. Its cost uses what the server sent your client (its hotfix cache); open the row to see what changed'],
  demand_rising: ['good', 'demand rising', 'Peak and fade (Market tab, Demand trends): the region sells more of this item each week and is near its highest so far. Sell into it'],
  demand_peak: ['', 'demand at its peak', 'Peak and fade (Market tab, Demand trends): the region\'s sales of this item rose and are near their highest so far, but no longer climbing fast. Sell what you make; don\'t build up stock'],
  demand_turning: ['warn', 'demand turning down', 'Peak and fade (Market tab, Demand trends): the region\'s sales of this item rose to a peak and are now 20-40% below it, counting the whole market\'s change. Stop stocking up; sell what you hold'],
  demand_faded: ['warn', 'demand faded', 'Peak and fade (Market tab, Demand trends): the region\'s sales of this item rose to a peak and are now over 40% below it, counting the whole market\'s change. Sell what you hold; make only what sells within a day or two'],
  slow_payback: ['warn', 'slow to pay back', 'You don\'t know this recipe yet (TSM\'s recipe list), and its sales over the first days (Settings: a new recipe\'s price spread over) earn less than it costs to learn. Kept out of Top picks; the row says after how many crafts it pays back'],
  learn_first: ['', 'learn it first', 'TSM\'s recipe list for your character doesn\'t have this recipe: learn it first. Its price is spread over the first days in the ranking (Settings), and the row says when it pays back'],
  limited_mat: ['warn', 'ingredient in limited stock', 'An ingredient comes from a vendor who has only a few at a time and restocks slowly, and buying more on the auction house would not pay (or nobody lists it there): this row counts only as many crafts as that vendor\'s stock allows'],
  vendor_then_ah: ['', 'vendor first, then AH', 'The cheapest seller of an ingredient is a vendor with only a few at a time. The row counts those first, then buys the rest on the auction house at its price (only your share of what it sells a day), and the cost per craft is the average of both. The ingredients table says how many come from the vendor'],
  limited_stock: ['warn', 'limited stock', 'Vendor has limited stock that restocks over time'],
  other_profession: ['', 'other profession', 'You don\'t have this profession'],
  classic_disenchant: ['warn', 'Classic disenchant table', 'Its profit comes from disenchanting the product, valued with a WoW Classic reference table (ForeverRecipes, provisional estimates), not Forever data. Never a Top pick or part of your plan; check what you really get in game'],
  forever_disenchant: ['good', 'Forever disenchant counts', 'Its profit comes from disenchanting the product, valued with WoW: Forever counts from the product\'s Wowhead Forever page (its Disenchanting tab: what players got from each disenchant). The Enchanting skill needed is still the WoW Classic rule'],
  tsm_disenchant: ['warn', 'TSM disenchant estimate', 'Its profit comes from disenchanting the product, valued with TSM\'s disenchant table (its Forever section: an estimate, nearly the same as WoW Classic\'s, not counted Forever results). Never a Top pick or part of your plan; check what you really get in game'],
  disenchant_small_sample: ['warn', 'few disenchants seen', 'The product\'s Wowhead Forever page counts fewer than 50 disenchants, so its results can be off. Never a Top pick or part of your plan until more are recorded'],
  disenchant_more: ['', 'may be worth more disenchanted', 'Its disenchanting materials are worth more than selling it (from TSM\'s disenchant table, an estimate, else Wowhead Forever counts where TSM has no entry): open the item for the materials, where the numbers come from and the Enchanting skill needed'],
  needs_tool: ['warn', 'needs the tool', 'Made by using a tool you keep (like the Salt Shaker), and your bags, bank and gear do not have one. You buy it once; open the row for its price'],
  tool_unchecked: ['', 'needs the tool', 'Made by using a tool you keep (like the Salt Shaker). The app cannot see your bags (Syndicator), so it does not know whether you have one'],
  snapshot: ['warn', 'one listing, last scan', 'Based on one listing at the last scan; check in game'],
  often_below_vendor: ['good', 'often below vendor price', 'Usually listed below vendor price'],
  risky: ['bad', 'speculative', 'Speculative: depends on prices recovering'],
  small_sample: ['warn', 'small sample', 'Not many catches/loots logged here yet'],
  vendor_price_tsm: ['good', 'vendor price from TSM', 'What a vendor charges, from TSM\'s merchant records (read in game by ForeverMoneyBridge)'],
  vendor_price_wowhead: ['good', 'vendor price from Wowhead Forever', 'What a vendor charges, from its Wowhead Forever page (its Sells tab, read by hand)'],
  vendor_price_unconfirmed: ['', 'vendor price from game files', 'Base price from the game files; open the vendor once with ForeverMoneyBridge to confirm the real price'],
  price_check_fails: ['bad', 'only pays at odd prices', 'Second opinion: at typical prices (the median of the realm and region listing averages and the usual sale price) this loses money. It only pays at today\'s unusual prices, so it is kept out of Top picks and the plan. The details show the numbers'],
  price_check: ['warn', 'check the price', 'Second opinion: at typical prices (the median of the realm and region listing averages and the usual sale price) this makes under a third of the profit shown. Check the prices in game before acting; the details show the numbers'],
  sale_price_outlier: ['warn', 'odd sale prices', 'Nothing is listed on your realm, and the region average sale price is over 3x what it is listed for across the region: a few sales at odd prices on a rarely traded item. Valued at the region listing average instead'],
  listed_far_above_sales: ['warn', 'listings far above sales', 'Every listing on your realm is over 3x what it actually sells for across the region (a wall of wishful prices): valued at the region average sale price instead of the lowest listing'],
  price_looks_off: ['warn', 'price looks off', "Only a few listings, far from the realm's recent average: valued at the recent average until more listings confirm the new price"],
  old_snapshot: ['warn', 'old Wowhead data', 'The Wowhead Forever counts for this zone are over 30 days old: re-read the zone page'],
  everloot: ['warn', 'Everloot rates', 'Some drop rates here come from Everloot (everloot.app, players\' uploads, CC BY-SA 4.0), where the Wowhead Forever pages read have none: only rates from 30+ loot windows, one item per drop. Kept out of Top picks until a Wowhead Forever page confirms them'],
  stock_unknown: ['warn', 'stock unknown', 'Nothing says how many this vendor has: some vendors sell only a few at a time and restock slowly. Open the vendor once in game (the addon records its stock) and the app caps the amount if it is limited'],
  done_today: ['', 'done today', 'You ticked this as done for today: it leaves the plan and Top picks until tomorrow, and the next best takes its place. Untick it in the Done today list on Top picks'],
  craft_limited_demand: ['warn', 'limited demand', 'Valued by crafting it into something whose market only takes a limited number a day (or whose recipe has a cooldown). The crafted worth counts only for that many a day; every one beyond that counts at its sale price, in this row and everywhere else'],
  held_at_buy_price: ['warn', 'held at buy price', "The app worked out more than buying one costs on your realm's AH, which breaks its own rule (one you have only saves you buying one), so it counts the buy price. Data health lists it under 'Values never above the buy price'"],
  crafted_at_buy_price: ['', 'at buy price', "Counted at what buying one on your realm's AH costs. A craft makes more from it, but one you have only saves you buying one, so that profit belongs to the craft's own row (Crafting tab), not to every one you hold or loot"],
  more_with_skill: ['', 'more with skill', "A recipe you can't make yet would make it worth more (see details); valued at what you can do now"],
  event_vendor: ['bad', 'event vendor', 'Every vendor selling it is event-only (Darkmoon Faire, holidays) or has no known location: check it is there now. Kept out of Top picks'],
  black_market: ['bad', 'black market vendor', 'Black Market agents charge more than the game-file price (e.g. Frilled Lichen: 4g 50s, not 1s 20c). Visit once to record the real price'],
  your_log: ['', 'your loot log', 'What you looted here, from ForeverMoneyBridge. No gold per hour: the time logged in a zone includes questing, travel and breaks, so it is not a farming rate'],
  assumed_rate: ['', 'casts/hour from Settings', 'Catches per hour use your casts-per-hour number in Settings, with every bite clicked in time; your own fishing time is never used, because time in a zone includes travel and breaks'],
  classic_unconfirmed: ['bad', 'Classic, unconfirmed', 'A Classic WoW 1.12 table (cMaNGOS), not Forever data. Forever often differs (see Data health). Never used in Top picks.'],
  classic_incomplete: ['warn', 'Classic table incomplete', 'The Classic table explains under 90% of catches here; the rest is unknown'],
  forever_only: ['good', 'Forever only', 'A zone Classic does not have; entirely from Forever data'],
  wowhead_forever: ['good', 'Wowhead Forever', 'Uses WoW: Forever counts (catches, drops, skins or gathers) read by hand from Wowhead Forever pages'],
  forever_change: ['warn', 'differs from Classic', 'Your Forever catches include fish Classic does not list here, or lack a common Classic fish'],
  seasonal_confirmed: ['', 'seasonal fish', 'Part of the value is a seasonal fish that recent Forever catches show is in season now: counted as it is today, but this spot is worth less once the season ends'],
  seasonal: ['', 'seasonal', 'Part of the value is a seasonal fish (Classic schedule; Forever may differ)'],
  lure_cost: ['', 'lure cost counted', 'Your best lure keeps more fish here than it costs, so gold per hour assumes you use it and takes the lures you burn in an hour off (details: which lure, how many, what they cost)'],
  classic_getaway: ['warn', 'some fish get away', "Your effective fishing skill (skill + the pole, gear and lure bonus in Settings) is below what this zone needs to keep every fish, so some get away (the game's rule, with WoW Classic zone skills). A lure raises it"],
  dungeon: ['', 'dungeon', 'Inside a dungeon'],
  pools_extra: ['', 'pool loot extra', 'Pool loot (trunks, Stranglekelp, Rumsey Rum) is not in this gold/hour, because pools have to be found first. Open the row to see what pools add, or count them in Settings.'],
  contents_unknown: ['warn', 'contents unknown', 'Can be opened, but what it contains in Forever is unknown: valued as a floor. Open one with ForeverMoneyBridge enabled, or read its Wowhead Forever page'],
  open_it: ['good', 'open it', 'Worth more opened than sold (expected value of its Forever contents at current prices)'],
  pickpocket: ['good', 'pickpocket counted', 'You play a rogue: one Pick Pocket before each kill is counted (what Wowhead Forever recorded a pick giving: junkboxes at what they hold, other items). The coins a pick gives are not on any page the app reads, so they are not counted: a pick is worth more than this'],
  spawn_capped: ['warn', 'few spawn points', "Its spawn points in the zone (QuestieDB, Forever) can't give your kills-per-hour pace: it counts at most its points x 60 / its respawn minutes (WoW Classic's database, as no Forever source has respawn times), standing still. Travel between them is not counted, so even that is an upper bound. The row's details give the numbers"],
  classic_respawn: ['', 'respawn from WoW Classic', "How fast each mob comes back is from WoW Classic's database (cMaNGOS), as no Forever source has respawn times: a guide. It sets the most kills an hour a mob's spawn points can give; a mob new in Forever takes the typical 5 minutes"],
  respawn_wait: ['warn', 'waiting for respawns', 'Every mob here is killed as fast as its spawn points come back (WoW Classic respawn times), so part of the hour is spent waiting: the row details say how long. A bigger pull or a second area nearby would fill it'],
  busy_farm: ['warn', 'busy farm', 'Others farm it too, a guess from Wowhead Forever: its loots per spawn point a day are well above what is typical for mobs within 10 levels of it, so it counts only your share of them (2.5 times the typical traffic leaves you half, never under a tenth). On a mob row the share lowers its kills an hour; in a farm area the mobs beside it fill the time. Wowhead counts only some players, so this is a rough guide. Settings, Busy farms, turns it off'],
  others_here: ['warn', 'other mobs in the way', 'Hostile mobs with no Forever drop data yet have half as many spawn points here as the mobs counted, or more. If they are in your way they take kills too, and what they drop is not counted, so the area may earn less than shown. The row details name them'],
  pickpocket_small: ['', 'pickpocket: small sample', 'Wowhead Forever recorded a few picks of this mob (under 50 for each item), too few to count; shown in its details'],
  pickpocket_extra: ['', 'pickpocket (rogue)', 'A rogue could Pick Pocket this mob before killing it (Wowhead Forever counts); not counted, because the character you play is not a rogue'],
  locked: ['', 'locked', 'Needs Lockpicking (a rogue) or a key to open; its details say what skill the game\'s Lock table asks for'],
  contents_own: ['warn', 'from your openings', 'Some of what it gives comes from the few you opened yourself (ForeverMoneyBridge), because no Wowhead Forever count has those items yet: a small sample. Reading its Wowhead Forever page replaces them'],
  no_value: ['bad', 'no known value', 'No AH price, vendor price, recipe or contents known'],
  short_history: ['', 'short history', 'Under a day of our own price snapshots: the trend is first vs latest scan and can swing a lot'],
  slow_sale_rate: ['warn', 'slow to sell', 'Under 10% of listings sell (TSM region sale rate): you may wait a long time to sell'],
  skins_partial: ['warn', 'some skins not counted', 'Some skinning items are not read from Wowhead Forever yet (the row names them), so mobs that give them are worth a bit more than shown'],
  skill_classic_rule: ['', 'skill: Classic rule', "The skill needed uses a WoW Classic rule, and Forever may differ: for skinning, the mob's level x 5 above level 20; for herb and ore nodes, the Classic skill table"],
  skill_gatherlite: ['', 'skill: GatherLite', "A node here is new in Forever, so the WoW Classic skill table does not have it: the skill it needs comes from GatherLite (an addon for Forever whose author checked its nodes against Wowhead's Forever listings)"],
  skill_unknown: ['warn', 'skill unknown', 'Neither the WoW Classic skill table nor GatherLite says what skill a node here needs: it is counted as one anyone with the profession can gather (shown as ? in the details)'],
  assumed_kill_rate: ['', 'skins/hour from Settings', 'Gold per hour uses your skins-per-hour number in Settings (60 by default); your own skinning time is never used, because time in a zone includes questing and travel'],
  cooldown: ['', 'cooldown', 'The recipe has a cooldown in the game data (Transmute: Arcanite 47 hours, Mooncloth 95 hours): per day counts only the crafts it allows'],
  shared_cooldown: ['warn', 'shared cooldown', 'Shares one cooldown with other recipes (all Forever transmutes share Transmute - Alchemy): doing one blocks the rest, so Top picks only suggest the best of them'],
  zone_above_you: ['warn', 'zone above your level', 'Most of the mobs in this zone (QuestieDB, Forever) are more than 3 levels above you: gathering here means fighting or dodging them. The same reach as for mob farming.'],
  classic_yields: ['bad', 'Classic yields', 'What a node gives comes (at least partly) from WoW Classic loot tables, not Forever data; kept out of Top picks until the Wowhead Forever pages of its herbs, ores, stones and gems (or the node itself) are read'],
  forever_yields_partial: ['warn', 'partly Forever yields', 'Some of what these nodes give is from Wowhead Forever pages read by hand, the rest still from WoW Classic tables (each item in the details says which)'],
  drops_partial: ['warn', 'only some drops counted', 'Only the drops whose Wowhead Forever item pages are read so far count (mostly materials): coins, gray items, gear and the other drops are not, so a kill is worth more than shown'],
  rare_drops: ['warn', 'mostly rare drops', 'Over half of this gold an hour comes from drops you get less than once an hour on average (a recipe or an epic in hundreds of kills): an hour can easily bring much less, so the ranking only counts the steady part. The row details name the rare drops'],
  meets_target: ['good', 'reaches your target', 'Its steady drops alone (the ones you get at least once an hour, plus coins and a skin you can take) reach your mob farming target an hour (Settings, 100g by default)'],
  kills_from_settings: ['', 'kills/hour from Settings', 'Gold per hour uses the kills-per-hour number in Settings (60 by default) for a typical mob of your level, scaled by this mob\'s health: more health, slower kills (its Wowhead Forever page when read, else the typical health at its level, a WoW Classic rule). Your own time is never used, because time in a zone includes questing and travel'],
  elite: ['warn', 'elite', 'An elite, rare elite or boss: hard to kill alone and few of them, so it is kept out of Top picks'],
  skin_extra: ['', 'skinnable', 'Can be skinned, but not with your Skinning skill (or you do not have Skinning): the skin is not counted. The row says what it would add'],
  classic_gathers: ['', 'gathers per node: Classic', 'A vein can be mined more than once before it is used up; how many times comes from the WoW Classic tables (Forever may differ). Wowhead counts each gather on its own'],
  assumed_object_rate: ['', 'openings/hour from Settings', 'Gold per hour uses your openings-an-hour number in Settings (30 by default): how many of these objects you open in an hour. How fast they come back after someone opens them in Forever is not known, so the number is a guess; your own time is never used, because time in a zone includes questing and travel'],
  contents_partial: ['warn', 'only some contents counted', "Only the items whose own Wowhead Forever pages list it count (their \"Contained in\" counts, materials first); its own page (the chest's, object's or box's) is not read yet, so other items it gives are not counted and an opening is worth at least this"],
  random_spawns: ['', 'random spots', 'A chest appears at a few of its many spawn points at a time, wherever one is free, so there is no pace to farm it by: the value is what one chest gives when you come across it. Some chests are locked (Lockpicking or a key); the app does not know which yet'],
  assumed_node_rate: ['', 'nodes/hour from Settings', 'Gold per hour uses your nodes-per-hour number in Settings; your own gathering time is never used, because time in a zone includes questing and travel'],
  yield_unknown: ['warn', 'some yields unknown', 'A node here is in neither the WoW Classic tables nor the Wowhead Forever pages read so far (new in Forever?): counted as one of its herb or ore per node'],
  gathers_unknown: ['', 'gathers per node: 1 assumed', 'A node here is new in Forever, so the WoW Classic tables do not have it: how many times it can be gathered before it is used up is not known, so it is counted as one gather (Wowhead counts each gather on its own). If it allows more, a node is worth more than shown'],
  node_yields_partial: ['warn', 'only some yields counted', 'A node here is new in Forever and its own Wowhead Forever page is not read yet: only the items whose Wowhead Forever item pages are read count (the details list them), so a node may give more than shown'],
  rare_nodes_extra: ['', 'rare node extra', 'Black Lotus spawns here but is rare (few of its spawn points are active at once): listed, not counted in the average'],
  not_worth_time: ['bad', 'not worth your time', 'Earns less a day than the time it takes is worth (half of what your best farming earns an hour; Settings can set your own value). Kept out of Top picks'],
  ah_price_doubtful: ['warn', 'AH price doubtful', 'Listed with no recorded sales or far above the region: counted at its sale price instead'],
};
const rankCell = (r) => `<td class="rk">${r <= 3 ? `<span class="medal m${r}" title="${['', 'Gold', 'Silver', 'Bronze'][r]}: #${r}">${r}</span>` : `<span class="rank">${r}</span>`}</td>`;
const RANK_TIP = 'Ranked by expected profit (per day; per hour for activities; per purchase for snipes) x how sure we are (data quality and how well it sells) x risk (what you would lose if it does not sell, vs the profit) x whether you can do it now. Problems such as barely selling sink a row. Click a row to see its numbers.';
const flagHtml = (flags) => (flags || []).map((f) => { const d = FLAGS[f] || ['', f, f]; return `<span class="flag ${d[0]}" title="${esc(d[2])}">${esc(d[1])}</span>`; }).join('');
// a title or sentence with the item's name in it, the name linked to its Wowhead Forever page (the user, 2026-11-20:
// "every item name in the whole app should be clickable")
const linkName = (text, id, name, q) => { const t = esc(text || ''); return id && name && t.includes(esc(name)) ? t.replace(esc(name), itemLink(id, name, q)) : t; };
// an NPC or mob linked to its Wowhead Forever page (the user, 2026-11-20: "mobs names should also link to wowhead
// pages", "npcs too"): vendors, trainers, quest givers, mobs that drop or are skinned
const npcLink = (id, name) => id ? `<a class="npc" href="https://www.wowhead.com/forever/npc=${+id}" target="_blank" rel="noopener" data-wowhead="npc=${+id}&domain=forever" title="Open on Wowhead">${esc(name)}</a>` : esc(name);
// a farming row's title with its mobs' names linked: "Kill Toxic Horror in Felwood", "Skin in Felwood: Angerclaw Grizzly, ..."
const farmTitle = (o) => {
  const d = (o && o.detail) || {}, t = String((o && o.title) || '');
  if (o.kind === 'object_spot' && d.object && d.name && t.includes(d.name)) return esc(t).replace(esc(d.name), objectLink(d.object, d.name));
  const mobs = o.kind === 'mob_spot' && d.npc ? [{npc: d.npc, name: t.replace(/^(Spend an hour: )?Kill /, '').replace(new RegExp(' in ' + String(d.zone || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '$'), '')}]
    : (d.mobs || []).filter((m) => m.npc && m.name);
  // longest names first, through placeholders, so "Devilsaur" is never linked inside "Tyrant Devilsaur"
  let out = esc(t);
  const links = [];
  for (const m of [...mobs].sort((a, b) => b.name.length - a.name.length)) {
    const e = esc(m.name);
    if (out.includes(e)) { out = out.replace(e, `\u0000${links.length}\u0000`); links.push(npcLink(m.npc, m.name)); }
  }
  return out.replace(/\u0000(\d+)\u0000/g, (_, i) => links[+i]);
};
// an object (a trap, a clam, a chest) linked to its Wowhead Forever page, like mobs and items
const objectLink = (id, name) => `<a class="npc" href="https://www.wowhead.com/forever/object=${+id}" target="_blank" rel="noopener" data-wowhead="object=${+id}&domain=forever" title="Open on Wowhead">${esc(name)}</a>`;
const itemLink = (id, name, q) => `<a class="q${q ?? 1}" href="https://www.wowhead.com/forever/item=${id}" target="_blank" rel="noopener" data-wowhead="item=${id}&domain=forever">${esc(name)}</a>`;
// a rate from one Wowhead Forever page, how many come at once from another (wowhead_items._bigger_samples, 2026-12-10)
const stackPill = (x) => x.stacks_other_page ? ' <span class="pill" title="How often it comes is taken from the Wowhead Forever page with the bigger sample, but that page does not say how many come at once. The average number each time (for example 1 to 3) comes from the other page that counts this source: the item\'s own page, or the mob\'s or node\'s own page.">stack sizes: other page</span>' : '';
// ---------- motion (the Night watch look, 2026-11-20) ----------
// Settings "Motion": 'system' follows the system's reduce-motion setting (Windows: Settings > Accessibility > Visual
// effects > Animation effects), 'on' or 'off' decide outright. style.css stops every animation under html[data-motion="off"].
const REDUCE = matchMedia('(prefers-reduced-motion: reduce)');
let MOTION = (() => { try { return localStorage.getItem('motion') || 'system'; } catch (e) { return 'system'; } })();
let skyQueued = false, skyLast = -1;
const motionOn = () => MOTION === 'on' || (MOTION === 'system' && !REDUCE.matches);
function applyMotion() {
  document.documentElement.dataset.motion = motionOn() ? 'on' : 'off';
  if (!motionOn()) { $('.sky').style.setProperty('--sy', 0); skyLast = -1; }
}
function setMotion(m) { MOTION = m; try { localStorage.setItem('motion', m); } catch (e) { /* no storage */ } applyMotion(); }
REDUCE.addEventListener('change', applyMotion);
applyMotion();

// the header's night sky: stars (one element each layer, drawn as shadows), the rune circle, embers
(function buildSky() {
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const stars = (n, size, alpha, warm) => Array.from({length: n}, () => {
    const a = (alpha * (.45 + rnd() * .55)).toFixed(2), c = warm && rnd() < .3 ? `rgba(255,230,180,${a})` : `rgba(220,230,255,${a})`;
    return `${Math.round(rnd() * 2600)}px ${Math.round(rnd() * 260)}px 0 ${size}px ${c}`;
  }).join(',');
  $('.sky .stars.far').style.boxShadow = stars(260, .5, .7);
  $('.sky .stars.near').style.boxShadow = stars(60, 1, .9, true);
  const marks = ['M0 -54v5', 'M-2 -54l2 5 2-5', 'M-2 -52h4M0 -54v5', 'M-2 -54l4 5M2 -54l-4 5', 'M0 -54v5M0 -52l2 -2', 'M-2 -49v-5h4v5'];
  $('.sky .rune').innerHTML = '<g fill="none" stroke="currentColor"><circle r="56" stroke-width=".8"/><circle r="50" stroke-width=".5" stroke-dasharray="2 3"/>'
    + '<circle r="34" stroke-width=".8"/><polygon points="0,-34 29.4,17 -29.4,17" stroke-width=".7"/><polygon points="0,34 29.4,-17 -29.4,-17" stroke-width=".7"/>'
    + '<circle r="12" stroke-width=".6"/>' + marks.concat(marks, marks, marks).map((d, i) => `<path d="${d}" stroke-width=".7" transform="rotate(${i * 15})"/>`).join('') + '</g>';
  $('.sky .embers').innerHTML = Array.from({length: 9}, (_, i) => `<i style="--x:${6 + i * 11}%;--d:${6 + (i % 4)}s;--w:${((i * 1.3) % 7).toFixed(1)}s;--drift:${i % 2 ? 24 : -18}px"></i>`).join('');
})();
// parallax: as you scroll, the sky's layers move at their own speeds (style.css: --sy times each layer's --k);
// one handler, at most once a frame, and only the header's own variable changes
addEventListener('scroll', () => {
  if (skyQueued || !motionOn()) return;
  skyQueued = true;
  requestAnimationFrame(() => {
    skyQueued = false;
    const v = Math.min(Math.round(scrollY), 500);
    if (v !== skyLast) { skyLast = v; $('.sky').style.setProperty('--sy', v); }
  });
}, {passive: true});

// the gold line under the open tab: moved (and stretched) to the tab, so it slides when you switch
function placeInk() {
  const nav = $('#tabs'), on = nav.querySelector('button.active'), ink = nav.querySelector('.ink');
  if (!on || !ink) return;
  ink.style.transform = `translate(${on.offsetLeft}px, ${on.offsetTop + on.offsetHeight - 2}px) scaleX(${on.offsetWidth / 100})`;
  if (!ink.classList.contains('ready')) requestAnimationFrame(() => ink.classList.add('ready'));
}
new ResizeObserver(() => placeInk()).observe($('#tabs'));
if (document.fonts) document.fonts.ready.then(placeInk);

// a gold amount that changed counts to its new value (the purse, the plan's total), then its box gives a small bump
function countUp(el, from, to, bumpEl) {
  if (!el || !motionOn()) return;
  const t0 = performance.now(), dur = 900;
  const step = (t) => {
    const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    el.innerHTML = money(Math.round(from + (to - from) * e));
    if (k < 1) requestAnimationFrame(step);
  };
  el.innerHTML = money(from);
  requestAnimationFrame(step);
  if (bumpEl) { bumpEl.classList.remove('bump'); void bumpEl.offsetWidth; bumpEl.classList.add('bump'); }
}
const COUNTS = {};
function runCounts() {
  document.querySelectorAll('#view [data-count]').forEach((el) => {
    const k = el.dataset.count, v = +el.dataset.c, old = COUNTS[k];
    COUNTS[k] = v;
    if (old !== undefined && old !== v) countUp(el, old, v);
  });
}
// a short sparkle where you ticked something done for today
function sparkle(x, y) {
  if (!motionOn()) return;
  const s = document.createElement('div');
  s.className = 'sparkle'; s.style.left = `${x}px`; s.style.top = `${y}px`;
  s.innerHTML = Array.from({length: 10}, (_, i) => { const a = i / 10 * Math.PI * 2, d = 22 + (i % 3) * 8; return `<i style="--dx:${(Math.cos(a) * d).toFixed(1)}px;--dy:${(Math.sin(a) * d).toFixed(1)}px"></i>`; }).join('');
  document.body.appendChild(s);
  setTimeout(() => s.remove(), 800);
}
const SKELETON = '<div class="panel loading" aria-busy="true"><div class="skel h"></div><div class="skel"></div><div class="skel"></div><div class="skel short"></div><div class="hint">Loading…</div></div>';

function toast(text) {
  const t = document.createElement('div'); t.className = 'toast'; t.textContent = text; $('#toasts').appendChild(t);
  setTimeout(() => { if (!motionOn()) { t.remove(); return; } t.classList.add('out'); setTimeout(() => t.remove(), 360); }, 9000);
}
function refreshTooltips() { try { window.$WowheadPower && window.$WowheadPower.refreshLinks(); } catch (e) { /* optional */ } }

// ---------- state ----------
let STATE = null;
let TAB = localStorage.getItem('tab') || 'top';
const sortState = {};

async function loadState() {
  STATE = await api('/api/state');
  if (STATE.settings.motion && STATE.settings.motion !== MOTION) setMotion(STATE.settings.motion);
  const worst = (STATE.freshness || []).map((f) => f.status);
  const audit = STATE.audit_summary || {};
  const dot = $('#health-dot');
  dot.className = 'dot ' + (worst.includes('stale') || worst.includes('error') || audit.fail ? 'stale' : (worst.includes('warn') || audit.warn ? 'warn' : 'ok'));
  const tsm = (STATE.freshness || []).find((f) => f.name === 'tsm');
  loadPurse();
  fillCharPick();
  $('#status').textContent = `Prices from ${tsm && tsm.data_time ? ago(tsm.data_time) : '?'} · updated ${ago(STATE.generated_at)} · ${STATE.settings.realm}`;
}

// header dropdown: which character the app plans for (setting 'character'; empty = the last one you played)
function fillCharPick() {
  const sel = $('#char-pick'), chars = Object.keys(STATE.characters || {}), picked = STATE.settings.character || '';
  if (!chars.length) { sel.style.display = 'none'; return; }
  sel.style.display = '';
  const desc = (n) => { const c = STATE.characters[n] || {}; return `${n}${c.level ? ` (${c.level})` : ''}`; };
  sel.innerHTML = `<option value="" ${picked ? '' : 'selected'}>Last played: ${esc(STATE.last_played || '?')}</option>`
    + chars.map((n) => `<option value="${esc(n)}" ${n === picked ? 'selected' : ''}>${esc(desc(n))}</option>`).join('');
  sel.onchange = async () => {
    await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({character: sel.value || null})});
    toast(`Planning for ${sel.value || 'the character you played last'}. Recalculating…`);
    await loadState(); render();
  };
}

async function loadPurse() {
  const el = $('#purse');
  try {
    const p = await api('/api/purse');
    const m = p.me;
    if (!m) { el.innerHTML = '<span class="pill">gold: needs Syndicator or the addon</span>'; return; }
    const extra = m.bags_bank + m.mail + m.auctions, before = el.dataset.c === undefined ? null : +el.dataset.c;
    el.dataset.c = m.money;
    el.innerHTML = `<div class="purse-gold">${money(m.money)}</div><div class="purse-sub">+ ${esc(moneyText(extra))} in items · ≈ ${esc(moneyText(m.total))} total</div>`;
    el.title = `${p.character}: ${moneyText(m.money)} gold\nBags + bank: ≈ ${moneyText(m.bags_bank)}\nMail: ≈ ${moneyText(m.mail)}\nOn the AH: ≈ ${moneyText(m.auctions)} (${m.auction_count} listings${m.expired_auctions ? `, ${m.expired_auctions} expired` : ''})\nAll ${p.all.characters} characters: ${moneyText(p.all.money)} gold, ≈ ${moneyText(p.all.total)} with items\n\n${p.note}\nClick for your bags.`;
    if (before !== null && before !== m.money) countUp($('.purse-gold', el), before, m.money, el);
  } catch (e) { el.innerHTML = ''; }
}
$('#purse').onclick = () => { TAB = 'bags'; localStorage.setItem('tab', TAB); render({enter: true}); };

// ---------- tables ----------
function oppTable(rows, opts = {}) {
  if (!rows.length) return `<div class="empty">${esc(opts.empty || 'Nothing here right now.')}</div>`;
  const id = opts.id || 't' + Math.random().toString(36).slice(2, 7);
  const cols = (opts.rank === false ? [] : ['rank']).concat(opts.cols || ['title', 'profit_unit', 'cost_unit', 'roi', 'units_day', 'daily', 'effort', 'sells', 'cooldown', 'flags'])
    .filter((c) => c !== 'cooldown' || rows.some((o) => (o.detail || {}).cooldown_hours))    // only where a row has one
    .filter((c) => c !== 'effort' || rows.some((o) => (o.detail || {}).effort))
    .filter((c) => c !== 'roi' || rows.some((o) => o.roi !== null && o.roi !== undefined));
  const ranks = opts.ranks || new Map(rows.map((o, i) => [o.key, i + 1]));
  const H = {...{title: 'What to do', profit_unit: 'Profit each', cost_unit: 'Cost each', roi: 'ROI', units_day: 'Sales a day (you)', daily: 'Profit a day', profit_avg: 'At average sale', every: 'One sale every', gph: 'Gold / hour', steady: 'Steady / hour', gph_pools: 'Gold / hour with pools', sells: 'Sells (region)', cooldown: 'Cooldown', effort: 'Time a day', flags: 'Notes', profession: 'Profession', kind: 'Type', good_day: 'On a good day', own: 'With your own materials'}, ...(opts.heads || {})};
  const st = sortState[id];
  const sortVal = (o) => st.k === 'rank' ? -ranks.get(o.key) : (st.k === 'sells' ? ((o.detail || {}).liquidity || {}).sold_per_day : (st.k === 'cooldown' ? (o.detail || {}).cooldown_hours : st.k === 'good_day' ? (o.detail || {}).good_day : st.k === 'own' ? ((o.detail || {}).own || {}).per_craft : st.k === 'steady' ? (o.detail || {}).steady_gph : o[st.k]));
  if (st) rows = [...rows].sort((a, b) => ((sortVal(a) ?? -1e18) < (sortVal(b) ?? -1e18) ? -1 : 1) * (st.dir));
  const numeric = new Set(['good_day', 'own', 'profit_unit', 'cost_unit', 'roi', 'units_day', 'daily', 'gph', 'steady', 'gph_pools', 'sells', 'cooldown', 'profit_avg', 'every', 'effort']);
  const HT = {units_day: 'How many you can expect to sell (or make) a day: what the whole region buys a day x your share (Settings, 20%), capped by your gold, vendor stock and ingredients. Under 1 means less than one a day.',
    daily: 'Profit each x sales a day: what this earns on an average day if you keep doing it. "up to": the same at the current lowest listing. For a craft with a cooldown: what one craft makes and how often you can make it (it earns on the day you craft it), with the average a day under it.',
    profit_unit: (STATE.settings.sale_price_basis === 'min_buyout' ? 'Profit on one, after the AH cut, at the current lowest listing.'
      : STATE.settings.sale_price_basis === 'actual_sales' ? 'Profit on one, after the AH cut, at what it actually sells for (never above the realm listing average or the region average sale price).'
      : STATE.settings.sale_price_basis === 'lower' ? 'Profit on one, after the AH cut, at the lower of the current lowest listing and its usual sale price across the region: what you can count on. "up to" below it: if it sells at the current lowest listing instead.'
      : 'Profit on one, after the AH cut, at your realm\'s current lowest listing (what you would list at). "at usual" below it: the same at what it usually sells for across the region, when that is less.')
      + (STATE.deposits && STATE.deposits.measured ? ` Also taken off: the deposits lost on listings that don't sell (a ${STATE.deposits.hours}-hour listing's deposit, as your game states it, times the listings before a sale that expire, from TSM's sale rate).` : ' AH deposits are not taken off yet: the app hasn\'t measured them in your game (Data health).')
      + ' For a craft, also buying a day\'s worth of its ingredients at once (an estimate: only the first few are at the lowest listing). Not taken off: what learning the recipe costs, a one-off; the row says when it pays back, and Top picks spread it over the first days.',
    good_day: 'Optimistic: the profit if at least one sells today at your realm\'s price, even if it usually sells less than once a day (big sales like a 65g piece of gear count here). "Profit a day" is the average day.',
    own: 'If you gather the materials you can gather yourself: the gold each craft brings in (product minus the materials you still buy), and below it what crafting adds over selling those materials raw, and the gold per hour of farming and crafting (from the best spot with Forever data for each material, at the Settings paces). Your materials are never counted as free.',
    profit_avg: "Profit on one if it sells at the region's average sale price instead of the lowest listing.",
    every: 'How long one sale takes on average at your share of the region\'s sales.',
    effort: 'Estimated minutes of play a day: posting auctions (and reposting the ones that expire), buying ingredients, crafting, one vendor trip. Below it: what that time earns per hour.',
    flags: 'Warnings and facts about this row. Hover one, or read the list under the table.',
    title: 'What to do, in plain steps. Click a row for the details: where to buy, what goes in, how each number is worked out.',
    cost_unit: "What one costs you: the ingredients (the cheaper of a vendor and your realm's AH) for a craft, the vendor's price for a flip.",
    roi: ROI_TIP,
    gph: 'Gold an hour while you do it: what one kill, node, skin or catch is worth x how many you do in an hour (your pace in Settings, never your own logged time). Click the row for each part.',
    gph_pools: POOL_HINT,
    steady: 'Gold an hour from the drops you get at least once an hour on average (Essence of Water at 1 in 7 kills counts; an epic at 1 in 300 does not), plus coins and a skin you can take. Mob farming is ranked by this. "+ rare" under it: what rarer drops add on average; an hour often brings none of them.',
    sells: "How easily it sells across the whole region (TSM): how many sell a day, and the share of listings that sell. 'Sales a day (you)' is your share of that.",
    cooldown: 'How long the recipe waits between crafts (from the game data). Crafts that share a cooldown cannot all be done.',
    profession: 'The profession it needs.',
    kind: 'What kind of money-maker it is: a craft, a flip, a farming spot.', ...(opts.headTips || {})};
  const head = cols.map((c) => c === 'rank' ? `<th data-k="rank" class="rk" title="${esc(RANK_TIP)}">#</th>` : `<th data-k="${c}" class="${numeric.has(c) ? 'num' : ''}"${HT[c] ? ` title="${esc(HT[c])}"` : ''}>${H[c] || c}${HT[c] ? ' <span class="qmark">?</span>' : ''}</th>`).join('');
  rows.forEach((o) => { ROWS[o.key] = o; });
  const body = rows.map((o) => {
    const cells = cols.map((c) => {
      if (c === 'title') {
        const name = o.name || o.title;
        const label = ['fishing_zone', 'fishing_spot', 'skin_spot', 'herb_spot', 'mine_spot', 'farm_zone', 'mob_spot', 'object_spot', 'farm_area'].includes(o.kind) ? farmTitle(o) : esc(o.title).replace(esc(name), itemLink(o.item_id, name, o.quality));
        return `<td>${tickButton(o.key, o.kind)}${label}${o.needs ? `<div class="needs">needs ${esc(o.needs)}</div>` : ''}${o.tip ? `<div class="pill">💡 ${esc(o.tip)}</div>` : ''}${doneNote(o)}</td>`;
      }
      if (c === 'rank') return rankCell(ranks.get(o.key));
      if (c === 'cooldown') { const dd = o.detail || {}, h = dd.cooldown_hours; return h ? `<td class="num" title="${esc(dd.cooldown_group ? 'Shared cooldown: ' + dd.cooldown_group : 'Recipe cooldown from the game data')}">${h >= 1 ? num(h, 0) + ' h' : num(h * 60, 0) + ' min'}${dd.cooldown_group ? ' 🔗' : ''}<div class="pill">max ${num(24 / h, h > 12 ? 2 : 0)}/day</div></td>` : '<td class="num pill">–</td>'; }
      if (c === 'flags') return `<td>${flagHtml(o.flags)}</td>`;
      if (c === 'units_day') return `<td class="num">${o.units_day >= 1 || !o.units_day ? num(o.units_day) : `1 every ${daysText(1 / o.units_day)}`}</td>`;
      if (c === 'effort') { const ef = (o.detail || {}).effort; return ef ? `<td class="num" title="About ${ef.minutes} minutes of play a day for its profit a day (posting, reposting, buying, crafting, a vendor trip). No hourly figure: the market only takes so many, so more time would not earn more.">~${num(ef.minutes, ef.minutes < 10 ? 1 : 0)} min</td>` : '<td class="num pill">–</td>'; }
      if (c === 'every') return `<td class="num">${o.units_day > 0 ? (o.units_day >= 1 ? `${num(o.units_day, 1)} a day` : daysText(1 / o.units_day)) : '–'}</td>`;
      if (c === 'daily' && cdHours(o)) return `<td class="num" title="${esc(cdTip(o))}">${money(o.profit_unit)}<div class="pill">a craft, every ${esc(cdEvery(cdHours(o)))}</div><div class="pill">about ${esc(moneyText(o.daily))} a day on average</div></td>`;
      if ((c === 'profit_unit' || c === 'daily') && (o.detail || {}).at_usual) {
        const u = o.detail.at_usual;
        return `<td class="num">${money(o[c])}<div class="pill" title="${esc(`At your realm's lowest listing (${moneyText(u.price_used)}) as shown; across the region it usually sells for ${moneyText(u.price)}, which would give this. Region sales are the only sales data TSM has.`)}">at usual ${esc(moneyText(c === 'daily' ? u.daily : u.profit_unit))}</div></td>`;
      }
      if ((c === 'profit_unit' || c === 'daily') && (o.detail || {}).upside) {
        const u = o.detail.upside;
        return `<td class="num">${money(o[c])}<div class="pill" title="${esc(`If it sells at the current lowest listing (${moneyText(u.price)}) instead of its usual price (${moneyText(u.price_used)}). Listings this far above usual sales may sit unsold, so the number above is what you can count on.`)}">up to ${esc(moneyText(c === 'daily' ? u.daily : u.profit_unit))}</div></td>`;
      }
      if (c === 'roi') {
        if (o.roi === null || o.roi === undefined) return `<td class="num"><span class="pill" title="${esc(ROI_NONE)}">–</span></td>`;
        const dd = o.detail || {}, other = dd.at_usual ? ['at usual', dd.at_usual] : (dd.upside ? ['up to', dd.upside] : null);
        const pill = other && other[1].roi !== null && other[1].roi !== undefined && roiText(other[1].roi) !== roiText(o.roi) ? `<div class="pill" title="${esc(`The same at ${moneyText(other[1].price)} a sale (${other[0] === 'at usual' ? 'what it usually sells for across the region' : 'the current lowest listing'}): ${moneyText(other[1].profit_unit)} profit on ${moneyText(o.cost_unit)}`)}">${other[0]} ${roiText(other[1].roi)}</div>` : '';
        return `<td class="num" title="${esc(`${moneyText(o.profit_unit)} profit on ${moneyText(o.cost_unit)} up front: ${roiMeans(o.roi)}`)}">${roiHtml(o.roi)}${pill}</td>`;
      }
      if (c === 'steady') {
        const dd = o.detail || {};
        if (dd.steady_gph === null || dd.steady_gph === undefined) return '<td class="num"><span class="pill" title="An elite, boss or dungeon mob: no gold an hour">–</span></td>';
        const rare = dd.rare_gph ? `<div class="pill" title="${esc(`Rare drops (less than once an hour): ${(dd.rare_items || []).map((r) => `${r.name}${r.one_in ? `, 1 in ${num(r.one_in, 0)} kills` : ''}`).join('; ')}`)}">+ ${esc(moneyText(dd.rare_gph))} rare</div>` : '';
        return `<td class="num">${money(dd.steady_gph)}${rare}</td>`;
      }
      if (c === 'good_day') return `<td class="num">${(o.detail || {}).good_day === undefined ? '<span class="pill">–</span>' : money(o.detail.good_day)}</td>`;
      if (c === 'own') {
        const w = (o.detail || {}).own;
        if (!w) return '<td class="num"><span class="pill" title="No material here is one you could gather">–</span></td>';
        const tip = `Gatherable: ${w.materials.join(', ')} (worth ${moneyText(w.mats_value)} sold raw).` + (w.no_rate.length ? ` No Forever spot rate yet for ${w.no_rate.join(', ')}, so no time estimate.` : ` About ${num(w.hours * 60, 0)} minutes of farming per craft.`);
        return `<td class="num" title="${esc(tip)}">${money(w.per_craft)}<div class="pill">adds ${esc(moneyText(w.adds))}${w.gph ? ` · ${esc(moneyText(w.gph))}/h` : ''}</div></td>`;
      }
      if (c === 'profit_avg') { const v = (o.detail || {}).profit_at_avg_sale; return `<td class="num">${v === undefined ? '<span class="pill">–</span>' : money(v)}</td>`; }
      if (c === 'sells') { const l = (o.detail || {}).liquidity; return l ? `<td class="num" title="${esc(l.why || 'sells well')}">${num(l.sold_per_day, 0)}/day<div class="pill">${l.sale_rate === null || l.sale_rate === undefined ? '' : (l.sale_rate * 100).toFixed(0) + '% sell · '}${l.listed} listed</div></td>` : '<td class="num pill">–</td>'; }
      if (c === 'kind') return `<td>${esc(KIND[o.kind] || o.kind)}</td>`;
      if (c === 'profession') return `<td>${esc(o.profession || '')}</td>`;
      return `<td class="num">${money(o[c])}</td>`;
    }).join('');
    return `<tr class="row ${o.doable ? '' : 'notdoable'}${(o.flags || []).includes('done_today') ? ' done' : ''}" data-key="${esc(o.key)}" data-item="${o.item_id}">${cells}</tr>`;
  }).join('');
  const exp = opts.export !== false ? `<button class="btn" data-export="${id}">Copy item list for TSM</button>` : '';
  setTimeout(() => wireTable(id, rows, {...opts, ranks}), 0);
  const used = [...new Set(rows.flatMap((o) => o.flags || []))].filter((f) => FLAGS[f]);
  const legend = used.length ? `<details class="how legend"><summary>What the notes in this table mean</summary><ul>${used.map((f) => `<li><span class="flag ${FLAGS[f][0]}">${esc(FLAGS[f][1])}</span> ${esc(FLAGS[f][2])}</li>`).join('')}</ul></details>` : '';
  const inner = `<div class="tablewrap"><table id="${id}"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div><div class="controls" style="margin-top:6px">${exp}<span class="pill">${rows.length} rows</span></div>${legend}`;
  return opts.inner ? inner : `<div id="wrap-${id}">${inner}</div>`;
}
function wireTable(id, rows, opts) {
  const t = document.getElementById(id); if (!t) return;
  t.querySelectorAll('th').forEach((th) => th.onclick = () => {
    const k = th.dataset.k; const cur = sortState[id];
    sortState[id] = {k, dir: cur && cur.k === k ? -cur.dir : -1};
    document.getElementById('wrap-' + id).innerHTML = oppTable(rows, {...opts, id, inner: true});
  });
  t.querySelectorAll('tr.row').forEach((tr) => tr.onclick = (e) => { if (e.target.closest('a')) return; const o = rows.find((r) => r.key === tr.dataset.key); openOpp(o); });
  const b = document.querySelector(`[data-export="${id}"]`);
  if (b) b.onclick = async () => {
    const res = await api('/api/export?keys=' + encodeURIComponent(rows.slice(0, 200).map((r) => r.key).join('|')));
    try { await navigator.clipboard.writeText(res.tsm); toast('Copied. In TSM: Groups → Import → paste.'); } catch (e) { prompt('Copy this into TSM (Groups → Import):', res.tsm); }
  };
  refreshTooltips();
}

// ---------- market tab ----------
const moneyText = (c) => { if (c === null || c === undefined || isNaN(c)) return '–'; c = Math.round(c); const g = Math.floor(c / 10000), s = Math.floor(c / 100) % 100, cc = c % 100; return g ? `${g.toLocaleString()}g ${s}s` : (s ? `${s}s ${cc}c` : `${cc}c`); };
const MK = {pts: [], W: 900};
const RANGES = {'24h': 86400, '7d': 7 * 86400, '30d': 30 * 86400, all: Infinity};

function dailyCandles(pts) {
  const days = new Map();
  for (const s of pts) {
    if (s.daily && s.close > 0) { days.set('d' + s.ts, {t0: s.ts, t1: s.ts, o: s.open, h: s.high, l: s.low, c: s.close}); continue; }
    if (!(s.min_buyout > 0)) continue;
    const d = new Date(s.ts * 1000); const k = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    const c = days.get(k);
    if (!c) days.set(k, {t0: s.ts, t1: s.ts, o: s.min_buyout, h: s.min_buyout, l: s.min_buyout, c: s.min_buyout});
    else { c.t1 = s.ts; c.h = Math.max(c.h, s.min_buyout); c.l = Math.min(c.l, s.min_buyout); c.c = s.min_buyout; }
  }
  return [...days.values()];
}

function marketChart(series, range, mode, longTerm) {
  const now = Date.now() / 1000;
  const pts = series.filter((s) => now - s.ts <= RANGES[range]);
  MK.pts = [];
  if (pts.length < 2) return '<div class="empty">Not enough snapshots in this range yet. The app saves one per TSM realm scan (about hourly) while it is running.</div>';
  const W = MK.W, padL = 8, padR = 74, top = 12, priceH = 240, volTop = 280, volH = 56, H = 360;
  const t0 = pts[0].ts, t1 = pts[pts.length - 1].ts;
  const candles = mode === 'candles' ? dailyCandles(pts) : [];
  const useCandles = candles.length >= 2;
  const vals = pts.flatMap((s) => [s.min_buyout, s.market, s.region_sale]).concat(longTerm > 0 ? [longTerm] : []).filter((v) => v > 0);
  if (!vals.length) return '<div class="empty">No prices recorded in this range.</div>';
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (hi === lo) { hi *= 1.05; lo *= 0.95; }
  const pad = (hi - lo) * 0.08; lo = Math.max(0, lo - pad); hi += pad;
  const x = (ts) => padL + (ts - t0) / ((t1 - t0) || 1) * (W - padL - padR);
  const y = (v) => top + (1 - (v - lo) / (hi - lo)) * priceH;
  const path = (k) => { let d = '', pen = false; for (const s of pts) { if (s[k] > 0) { d += `${pen ? 'L' : 'M'}${x(s.ts).toFixed(1)},${y(s[k]).toFixed(1)}`; pen = true; } else pen = false; } return d; };
  let g = '';
  for (let i = 0; i <= 4; i++) {
    const v = lo + (hi - lo) * i / 4, yy = y(v).toFixed(1);
    g += `<line x1="${padL}" x2="${W - padR}" y1="${yy}" y2="${yy}" stroke="#2a2f3a"/><text x="${W - padR + 6}" y="${(+yy + 4).toFixed(1)}" fill="#9aa3b2" font-size="11">${esc(moneyText(v))}</text>`;
  }
  const spanS = t1 - t0;
  for (let i = 0; i <= 4; i++) {
    const ts = t0 + spanS * i / 4, xx = x(ts).toFixed(1), d = new Date(ts * 1000);
    const label = spanS < 2 * 86400 ? d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}) : d.toLocaleDateString([], {month: 'short', day: 'numeric'});
    g += `<line x1="${xx}" x2="${xx}" y1="${top}" y2="${volTop + volH}" stroke="#20242c"/><text x="${xx}" y="${H - 4}" fill="#9aa3b2" font-size="11" text-anchor="middle">${esc(label)}</text>`;
  }
  const maxL = Math.max(1, ...pts.map((s) => s.num_auctions || 0));
  const bw = Math.max(1.5, (W - padL - padR) / pts.length * 0.7);
  let vol = '';
  for (const s of pts) { const hgt = (s.num_auctions || 0) / maxL * volH; vol += `<rect x="${(x(s.ts) - bw / 2).toFixed(1)}" y="${(volTop + volH - hgt).toFixed(1)}" width="${bw.toFixed(1)}" height="${hgt.toFixed(1)}" fill="#3a4150"/>`; }
  vol += `<text x="${W - padR + 6}" y="${volTop + 10}" fill="#9aa3b2" font-size="11">${maxL} listed</text>`;
  let main = '';
  if (useCandles) {
    const cw = Math.max(3, (W - padL - padR) / Math.max(candles.length, 1) * 0.55);
    for (const c of candles) {
      const cx = x((c.t0 + c.t1) / 2), col = c.c >= c.o ? '#5fcf80' : '#ef6b6b';
      main += `<line x1="${cx.toFixed(1)}" x2="${cx.toFixed(1)}" y1="${y(c.h).toFixed(1)}" y2="${y(c.l).toFixed(1)}" stroke="${col}"/>`;
      main += `<rect x="${(cx - cw / 2).toFixed(1)}" y="${y(Math.max(c.o, c.c)).toFixed(1)}" width="${cw.toFixed(1)}" height="${Math.max(1, Math.abs(y(c.o) - y(c.c))).toFixed(1)}" fill="${col}"/>`;
    }
  } else {
    main += `<path d="${path('min_buyout')}" fill="none" stroke="#e8c060" stroke-width="2"/>`;
  }
  if (longTerm > 0) main += `<line x1="${padL}" x2="${W - padR}" y1="${y(longTerm).toFixed(1)}" y2="${y(longTerm).toFixed(1)}" stroke="#b58cf0" stroke-dasharray="2 4" stroke-width="1.2"/>`;
  main += `<path d="${path('market')}" fill="none" stroke="#6ea8fe" stroke-width="1.5"/><path d="${path('region_sale')}" fill="none" stroke="#9aa3b2" stroke-width="1.2" stroke-dasharray="5 4"/>`;
  MK.pts = pts.map((s) => ({...s, x: x(s.ts)}));
  const note = mode === 'candles' && !useCandles ? '<div class="hint">Candles need at least 2 days of history; showing the line for now.</div>' : '';
  return `${note}<div class="chartwrap"><svg id="mk-svg" class="mk" viewBox="0 0 ${W} ${H}" role="img" aria-label="Price history chart">${g}${vol}${main}
    <line id="mk-cross" x1="0" x2="0" y1="${top}" y2="${volTop + volH}" stroke="#e6e6e6" stroke-opacity=".5" visibility="hidden"/>
    <rect x="${padL}" y="0" width="${W - padL - padR}" height="${H}" fill="transparent" id="mk-hit"/></svg><div id="mk-tip" class="mk-tip hidden"></div></div>
    <div class="legend"><span><b style="color:#e8c060">━</b> lowest listing${useCandles ? ' (daily candles: open, high, low, close)' : ''}</span><span><b style="color:#6ea8fe">━</b> realm 14-day average (TSM market value)</span><span><b style="color:#9aa3b2">╌</b> region average sale price</span><span><b style="color:#3a4150">█</b> listed on your realm</span>${longTerm > 0 ? '<span><b style="color:#b58cf0">┈</b> TSM long-term realm average</span>' : ''}</div>`;
}

function marketBody(d) {
  const p = d.prices || {}, s = d.sentiment, liq = d.liquidity || {};
  const range = localStorage.getItem('mkRange') || '7d', mode = localStorage.getItem('mkMode') || 'line';
  const watching = (STATE.settings.watchlist || []).includes(d.id);
  const cls = s.label === 'Bullish' ? 'up' : (s.label === 'Bearish' ? 'down' : 'flat');
  const icon = (sc) => sc === null || sc === undefined ? '<span class="pill">·</span>' : (sc > 0 ? '<span class="up">▲</span>' : (sc < 0 ? '<span class="down">▼</span>' : '<span class="pill">●</span>'));
  const stat = (label, val, sub) => `<div class="stat"><span class="pill">${label}</span><b>${val}</b>${sub ? `<span class="pill">${sub}</span>` : ''}</div>`;
  const tr = (t) => t && t.change !== null && t.change !== undefined ? chg(t.change, 1) : '<span class="pill">–</span>';
  return `<div class="panel"><h2>${itemLink(d.id, d.name, d.quality)} <button class="btn" id="mk-watch">${watching ? 'Watching' : 'Watch price'}</button> <button class="btn" id="mk-details">Full details</button></h2>
      <div class="stats">${stat('Lowest listing', money(p.numAuctions ? p.minBuyout : null), `${num(p.numAuctions || 0, 0)} listed on your realm`)}${stat('Realm 14-day average', money(p.marketValue))}${stat('Region average sale', money(p.regionSale))}
      ${stat('Sold per day (region)', num(liq.sold_per_day, 1), liq.sale_rate !== null && liq.sale_rate !== undefined ? `${(liq.sale_rate * 100).toFixed(0)}% of listings sell` : '')}${stat('Vendor pays', money(d.vendor_sell))}
      ${stat('Change', tr(d.trend_24h), `24 h · 7 d ${tr(d.trend_7d)} · all ${tr(d.trend_all)}`)}
      ${stat('TSM long-term average', money(p.historical), `realm; region ${moneyText(p.regionHistorical)}`)}${stat('TSM recent value', money(p.marketValueRecent), 'realm, from the latest scan data')}</div></div>
    <div class="grid2"><div class="panel"><h2>Price history <small>lowest listing on your realm, one snapshot per TSM scan</small></h2>
      <div class="controls seg">${Object.keys(RANGES).map((r) => `<button class="btn ${r === range ? 'active' : ''}" data-range="${r}">${r === 'all' ? 'All' : r}</button>`).join('')}
      <span style="width:12px"></span>${['line', 'candles'].map((m) => `<button class="btn ${m === mode ? 'active' : ''}" data-mode="${m}">${m === 'line' ? 'Line' : 'Candles'}</button>`).join('')}</div>
      ${marketChart(d.series || [], range, mode, p.historical)}
      ${d.starter_until ? `<div class="hint" title="A new install has no price history of its own: the app ships daily prices recorded by the app's author, used only for days before your own snapshots of this item begin">Up to ${new Date(d.starter_until * 1000).toLocaleDateString()}: starter history that comes with the app (daily prices from another player's copy, ${esc(STATE.settings.realm || 'same region')}); after that, your own snapshots.</div>` : ''}
      <div class="hint">Every TSM scan is kept for 14 days; older days are kept as one daily candle for a year. Snapshots are only saved while the app is running.</div></div>
    <div class="panel"><h2>Market sentiment <span class="sent ${cls}">${esc(s.label)}</span></h2>
      <table><tbody>${d.signals.map((g) => `<tr><td>${icon(g.score)}</td><td><b>${esc(g.name)}</b></td><td>${esc(g.reading)}</td></tr>`).join('')}</tbody></table>
      <div class="hint">Signals from Forever data only: TSM's numbers now and this app's own price history. ▲ points up, ▼ down, ● steady, · not enough data. Overall: Bullish at +2 or more, Bearish at −2 or less (${s.signals_with_data} of ${s.signals} signals have data). It describes the market now; it is not a forecast.</div></div></div>`;
}

function wireMarket() {
  const inp = $('#mq'), list = $('#ac-list');
  let items = [], sel = -1, timer, seq = 0;
  const show = () => {
    list.innerHTML = items.map((r, i) => `<div class="ac-item ${i === sel ? 'sel' : ''}" data-i="${i}"><span class="q${r.quality}">${esc(r.name)}</span> <span class="pill">${esc(r.category || '')}${r.min_buyout ? ' · ' + esc(moneyText(r.min_buyout)) : ''}${r.sold_per_day ? ' · ' + num(r.sold_per_day, 0) + '/day' : ''}</span></div>`).join('');
    list.classList.toggle('hidden', !items.length);
    list.querySelectorAll('.ac-item').forEach((el) => el.onmousedown = (e) => { e.preventDefault(); pick(items[+el.dataset.i]); });
  };
  const pick = (r) => { sessionStorage.setItem('marketItem', r.id); render(); };
  inp.oninput = () => {
    clearTimeout(timer);
    const q = inp.value.trim();
    if (q.length < 2) { items = []; show(); return; }
    timer = setTimeout(async () => { const mine = ++seq; const res = await api('/api/search?limit=12&q=' + encodeURIComponent(q)); if (mine !== seq) return; items = res; sel = items.length ? 0 : -1; show(); }, 150);
  };
  inp.onkeydown = (e) => {
    if (e.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); show(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); show(); e.preventDefault(); }
    else if (e.key === 'Enter' && items[sel]) pick(items[sel]);
    else if (e.key === 'Escape') { items = []; show(); }
  };
  inp.onblur = () => setTimeout(() => list.classList.add('hidden'), 150);
  inp.onfocus = () => { inp.select(); if (items.length) list.classList.remove('hidden'); };
  if (!sessionStorage.getItem('marketItem')) inp.focus();
  document.querySelectorAll('[data-range]').forEach((b) => b.onclick = () => { localStorage.setItem('mkRange', b.dataset.range); render(); });
  document.querySelectorAll('[data-mode]').forEach((b) => b.onclick = () => { localStorage.setItem('mkMode', b.dataset.mode); render(); });
  const id = +sessionStorage.getItem('marketItem');
  if ($('#mk-details')) $('#mk-details').onclick = () => openItem(id);
  if ($('#mk-watch')) $('#mk-watch').onclick = async () => {
    const wl = new Set(STATE.settings.watchlist || []), on = !wl.has(id);
    if (on) wl.add(id); else wl.delete(id);
    await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({watchlist: [...wl]})});
    await loadState(); toast(on ? "Watching: you'll get an alert on big price moves" : 'No longer watching'); render();
  };
  const svg = $('#mk-svg'), tip = $('#mk-tip'), cross = $('#mk-cross');
  if (svg && MK.pts.length) {
    svg.onmousemove = (e) => {
      const r = svg.getBoundingClientRect(), vx = (e.clientX - r.left) / r.width * MK.W;
      let best = MK.pts[0];
      for (const pt of MK.pts) if (Math.abs(pt.x - vx) < Math.abs(best.x - vx)) best = pt;
      cross.setAttribute('x1', best.x); cross.setAttribute('x2', best.x); cross.setAttribute('visibility', 'visible');
      tip.innerHTML = `<b>${new Date(best.ts * 1000).toLocaleString()}</b><br>Lowest listing: ${esc(moneyText(best.min_buyout || null))}<br>Realm 14-day avg: ${esc(moneyText(best.market))}<br>Region avg sale: ${esc(moneyText(best.region_sale))}<br>Listed: ${best.num_auctions ?? '–'}`;
      tip.classList.remove('hidden');
      const px = best.x / MK.W * r.width;
      tip.style.left = (px > r.width / 2 ? px - tip.offsetWidth - 12 : px + 12) + 'px';
      tip.style.top = '10px';
    };
    svg.onmouseleave = () => { tip.classList.add('hidden'); cross.setAttribute('visibility', 'hidden'); };
  }
}

const GATHER = [
  {k: 'fishing', label: 'Fishing', icon: '🎣', prof: 'Fishing', type: 'secondary', what: 'Anyone can fish'},
  {k: 'skinning', label: 'Skinning', icon: '🔪', prof: 'Skinning', type: 'primary', what: 'Skin beasts you kill'},
  {k: 'herbalism', label: 'Herbalism', icon: '🌿', prof: 'Herbalism', type: 'primary', what: 'Pick herbs'},
  {k: 'mining', label: 'Mining', icon: '⛏️', prof: 'Mining', type: 'primary', what: 'Mine ore veins'},
  {k: 'mobs', label: 'Mob farming', icon: '⚔️', prof: null, type: 'anyone', what: 'Kill mobs for coins and drops'},
  {k: 'areas', label: 'Farm areas', icon: '🗺️', prof: null, type: 'anyone', what: 'Places where several mobs worth killing spawn close together'},
  {k: 'objects', label: 'Chests & traps', icon: '🦪', prof: null, type: 'anyone', what: 'Open traps, clams, chests and crates you find in the world or in dungeons'},
  {k: 'materials', label: 'Materials', icon: '📦', prof: null, type: 'worth each', what: 'What each farmed material is worth'},
];

// gold/hour if you also fish the pools you come across (open water + pool loot; time spent finding pools not included)
const withPools = (rows) => rows.map((o) => ({...o, gph_pools: o.detail && o.detail.forever ? (o.detail.gph_with_pools || o.gph) : null}));
// sections about later show what a pick earns per day once you have the gold for it
const ifAffordable = (rows) => rows.map((o) => ({...o, daily: (o.detail && o.detail.daily_if_affordable !== undefined) ? o.detail.daily_if_affordable : o.daily}));
const POOL_HINT = '"Gold / hour with pools" adds the trunks, Stranglekelp and Rumsey Rum from the pools you come across. It doesn\'t count the time spent finding pools, so treat it as a ceiling.';

// ---------- plan for today ----------
const PLAN_ICON = {cash_ah: '💰', cash_open: '📦', cash_vendor: '🪙', cooldown: '⏳', routine: '🔁', snipe: '🎯', farm: '🌿', big_flip: '💎', goal: '🎓'};
const minsText = (m) => m >= 60 ? `${num(m / 60, 1)} hour${m === 60 ? '' : 's'}` : `${num(m, m < 10 ? 1 : 0)} min`;
const PLAN_HOW = `<b>How this plan is made.</b> It works like a seasoned gold-maker's checklist. First, <b>cash in what you already have</b>: things in your bags, bank and mailbox that sell on the auction house (only as many as the market buys in about two days at your share), containers worth more opened, and junk a vendor pays for. Then <b>cooldown crafts</b> of a profession you have, your best <b>daily routines</b> (crafts and vendor flips that sell about once a day or more), a <b>snipe</b> if one was listed far below its usual price at the last scan, one <b>farming hour</b> backed by Forever data (never Classic loot tables), and one <b>occasional big flip</b>.<br><br>Each step gets a value for today: what it should earn, times how sure we are (snipes count half, because the listing may be gone), minus the minutes it takes times what your time is worth. That value only decides which steps make the list and in what order: the gold shown on each step, and the total at the top, is its plain profit at today's prices, never lowered by how sure we are. Steps that are not worth their time are left out, each kind is limited (at most three routines and one farming hour) so the plan stays varied, and the best eight make the list. They are shown in order of <b>gold per hour of your time</b>: quick wins first, the long farming hour last. The long-term goal at the end is not ranked against the rest. Things you probably use yourself (potions, food, poisons, Flash Powder, your Skinning Knife) are never counted as things to sell.`;
function planItems(a) {
  const rows = a.items || [];
  if (!rows.length) return '';
  const n = rows.length + (a.more || 0);
  const more = a.more ? `<div class="pill">and ${a.more} more (see the My bags tab)</div>` : '';
  let head, body;
  if (a.type === 'cash_ah') {
    head = '<th>Item</th><th class="num" title="How many to list now, of how many you have">List</th><th class="num" title="Price to list each at: today\'s lowest listing, or the usual sale price where nobody pays the listing">List at</th><th class="num" title="What you get for them after the AH cut">You get</th>';
    body = rows.map((r) => `<tr><td>${itemLink(r.item_id, r.name, r.quality)}</td><td class="num">${r.count}${r.have > r.count ? ` of ${r.have}` : ''}</td><td class="num">${money(r.list_at)}</td><td class="num">${money(r.total)}</td></tr>`).join('');
  } else if (a.type === 'cash_open') {
    head = '<th>Container</th><th class="num">How many</th><th class="num" title="Expected value of the contents at today\'s prices">Worth opened</th><th title="The three contents worth the most per opening; Worth opened counts every content Forever data lists">Mostly holds</th>';
    body = rows.map((r) => `<tr><td>${itemLink(r.item_id, r.name, r.quality)}${r.locked ? ' <span class="flag">locked</span>' : ''}</td><td class="num">${r.count}</td><td class="num">${money(r.total)}</td><td>${esc((r.contents || []).join(', '))}</td></tr>`).join('');
  } else {
    head = '<th>Item</th><th class="num">How many</th><th class="num" title="What a vendor pays for all of them">Vendor pays</th>';
    body = rows.map((r) => `<tr><td>${itemLink(r.item_id, r.name, r.quality)}</td><td class="num">${r.count}</td><td class="num">${money(r.total)}</td></tr>`).join('');
  }
  return `<details class="plan-items"><summary>Show the ${n} item${n === 1 ? '' : 's'}</summary><div class="tablewrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>${more}</details>`;
}
function planCard(a, goal) {
  const chip = (label, val, tip) => `<span class="chip" title="${esc(tip)}"><small>${label}</small>${val}</span>`;
  // the plain gain, as the tables show it: "How sure" only orders the steps, it never lowers a number shown (the user,
  // 2026-11-29: "expected profit should be the value of the min buyout, right? why this x % confidence compute?")
  const earns = a.type === 'farm' ? chip('Gold an hour', money(a.gain), 'This step is an hour of farming: what that hour earns at the paces in Settings.')
    : a.type.startsWith('cash_') ? chip('You get', money(a.gain), 'The gold this brings in from what you already have, at today\'s prices (after the AH cut for what you list).')
    : chip('Profit', money(a.gain), `What this step makes at today's prices: what it sells for after the AH cut, minus what you pay${a.type === 'big_flip' ? ', counted at the lower of the lowest listing and its usual sale price, since it sells only every few days' : ''}. "How sure" says how far to trust it; it doesn't lower this number.`);
  const chips = goal ? chip('Per day, once unlocked', money(a.gain), 'What this recipe would earn a day once you have the skill and the gold for it') : [
    earns,
    chip('Time', minsText(a.minutes), 'Estimated minutes of play, including posting and reposting auctions, buying, crafting and walking to a vendor.'),
    a.gold_needed ? chip('Gold needed', money(a.gold_needed), 'Gold you spend up front (ingredients or the item to resell); you get it back when it sells.') : '',
    a.roi !== null && a.roi !== undefined ? chip('ROI', roiHtml(a.roi), `Return on investment: what this step earns if the numbers hold (${moneyText(a.gain)}) on the gold it needs up front (${moneyText(a.gold_needed)}): ${roiMeans(a.roi)}. In it, as in the row: deposits lost on listings that don't sell (once measured in your game) and buying a day's worth of an ingredient (an estimate).`) : '',
    chip('How sure', `${Math.round(a.confidence * 100)}%`, 'How much we trust these numbers, from the notes on its row: doubtful prices, slow sales, many listed (crowded). It only decides the order of the steps; the gold shown is not lowered by it. Click the step for its notes.'),
  ].join('');
  const badge = goal ? '<span class="plan-goal-badge">🎓</span>' : (a.rank <= 3 ? `<span class="medal m${a.rank}" title="#${a.rank}">${a.rank}</span>` : `<span class="rank">${a.rank}</span>`);
  return `<div class="plan-card${goal ? ' goal' : ''}${a.rank && a.rank <= 3 ? ' top' + a.rank : ''}" data-key="${esc(a.key || '')}" data-item="${a.item_id || ''}" data-type="${esc(a.type)}">
    <div class="plan-rank">${badge}</div>
    <div class="plan-body"><div class="plan-label">${goal ? '' : tickButton(a.key || `plan:${a.type}:${a.title}`, a.type, a)}${PLAN_ICON[a.type] || ''} ${esc(a.label)}</div>
      <div class="plan-title">${a.item_name ? esc(a.title).replace(esc(a.item_name), itemLink(a.item_id, a.item_name, a.quality)) : esc(a.title)}</div><div class="plan-why">${esc(a.why)}</div>
      <div class="plan-chips">${chips}</div>${planItems(a)}</div></div>`;
}
function planPanel(p) {
  if (!p) return '';
  const acts = p.actions || [];
  const tv = STATE.time_value_source;
  const sum = acts.length ? `About <b data-count="plan-total" data-c="${Math.round(p.total_gain || 0)}">${money(p.total_gain)}</b> at today's prices for about <b>${minsText(p.total_minutes)}</b> of play, in ${acts.length} steps.` : 'Nothing is worth your time right now: check back after the next price update.';
  const gold = p.gold_needed ? ` The steps need ${money(p.gold_needed)} up front${p.short_of_gold ? `, more than the ${money(p.gold_now)} you have: do them in order and reinvest as things sell` : ` (you have ${money(p.gold_now)})`}.` : '';
  const timeNote = ` Your time is counted at ${money(p.time_value)} an hour${tv ? ` (${esc(tv)})` : ''}.`;
  const bags = p.holdings_found ? '' : '<div class="hint">⚠ Your bags are not read (needs the Syndicator addon), so the "cash in what you have" steps are missing.</div>';
  return `<div class="panel plan"><h2>Your plan for today <small>the best things to do now, quick wins first</small></h2>
    <div class="hint">${sum}${gold}${timeNote} Click a step for its full numbers.</div>${bags}
    <details class="how"><summary>How this plan is made</summary><div>${PLAN_HOW}</div></details>
    <div class="plan-list">${acts.map((a) => planCard(a)).join('')}</div>
    ${p.goal ? `<h3>Long-term goal <small>not ranked against the steps above</small></h3><div class="plan-list">${planCard(p.goal, true)}</div>` : ''}</div>`;
}
function wirePlan() {
  document.querySelectorAll('#view .plan-card').forEach((el) => el.onclick = (e) => {
    if (e.target.closest('a, details')) return;
    const k = el.dataset.key;
    if (el.dataset.type.startsWith('cash_')) { TAB = 'bags'; localStorage.setItem('tab', TAB); render({enter: true}); return; }
    const row = k && Object.values(STATE.top || {}).flat().find((o) => o.key === k);
    if (row) openOpp(row); else if (+el.dataset.item) openItem(+el.dataset.item);
  });
}

// ---------- views ----------
// "Your way in" (Biggest markets, Demand trends): the app's rows that supply an item, best first
const waysCell = (r) => r.ways.length ? r.ways.map((w) => `<div><span class="pill">${esc(w.kind)}</span> ${esc(w.title)}: ${money(w.value)} ${esc(w.per)}${w.roi !== null && w.roi !== undefined ? ` <span class="pill" title="${esc(`Return on investment: ${moneyText(w.profit_unit)} profit on one, after the AH cut, on what one costs up front: ${roiMeans(w.roi)}`)}">ROI ${roiText(w.roi)}</span>` : ''}${w.doable ? '' : ` <span class="needs">${esc(w.needs || 'not yet')}</span>`}</div>`).join('')
  : '<span class="hint">none in the app yet</span>';
// a day number (days since 1970, UTC) and a week of them, as dates
const dayText = (d) => new Date(d * 86400000).toLocaleDateString(undefined, {day: 'numeric', month: 'short', timeZone: 'UTC'});
const weekText = (w) => w ? (w.from === w.to ? dayText(w.from) : `${dayText(w.from)}–${dayText(w.to)}`) : '';
// an item's peak-and-fade phase (demand.phase): its name, and on hover its peak, how far below it the item is now
// in today's market terms, and what to do
const PHASE_CLS = {rising: 'up', at_peak: '', turning: 'down', faded: 'down'};
function phasePill(ph) {
  if (!ph || !ph.phase) return '';
  const grew = ph.peak_sold ? ph.peak_now_terms / ph.peak_sold - 1 : 0;
  const tip = `Peak and fade: the region sold ${num(ph.peak_sold, ph.peak_sold < 10 ? 1 : 0)} a day at its peak (the week to ${dayText(ph.peak_day)})${ph.low_day !== null && ph.low_day !== undefined ? `, up from ${num(ph.low_sold, ph.low_sold < 10 ? 1 : 0)} (the week to ${dayText(ph.low_day)})` : ''}; ${num(ph.now_sold, ph.now_sold < 10 ? 1 : 0)} a day over the last week. ${Math.abs(grew) >= 0.005 ? `The typical item sells ${num(Math.abs(grew) * 100, 0)}% ${grew > 0 ? 'more' : 'less'} now than that week, so in today's market the peak is worth ${num(ph.peak_now_terms, 0)} a day and ` : 'So '}the item is ${num(Math.abs(ph.off_peak) * 100, 0)}% ${ph.off_peak < 0 ? 'below' : 'above'} its peak. ${ph.text}`;
  return `<span class="flag ${PHASE_CLS[ph.phase] === 'down' ? 'warn' : (ph.phase === 'rising' ? 'good' : '')}" title="${esc(tip)}">${esc(ph.label)}${ph.off_peak <= -0.005 ? ` ${num(ph.off_peak * 100, 0)}%` : ''}</span>`;
}
// one line for an item's demand trend (demand.py), with the weeks and the likely reason on hover
function demandPill(c, ph) {
  const t = c && c.vs_then;
  if (!t) return ph && ph.phase ? `<div>${phasePill(ph)}</div>` : '';
  const dir = t.trend === 'up' ? '<span class="up">▲ selling more</span>' : (t.trend === 'down' ? '<span class="down">▼ selling less</span>' : 'in step with the market');
  const was = t.from_nothing ? 'none' : num(c.then.sold, c.then.sold < 10 ? 1 : 0);
  const tip = `Sold a day in the whole region (TSM), the median over each week: ${was} over ${weekText(c.then)}, ${num(c.now.sold, c.now.sold < 10 ? 1 : 0)} over ${weekText(c.now)}. ${c.reading_text}`;
  return `<div class="pill" title="${esc(tip)}">${dir}: ${was} → ${num(c.now.sold, c.now.sold < 10 ? 1 : 0)} a day</div>${ph && ph.phase ? `<div>${phasePill(ph)}</div>` : ''}`;
}
// Demand trends (demand.py, strategy item 9): items selling more, or less, than 2-4 weeks ago, set against how the
// typical item changed over the same weeks (the whole region sells more as the server fills up)
async function demandPanel() {
  const dir = sessionStorage.getItem('dmDir') || 'up';
  const filt = sessionStorage.getItem('dmFilter') || 'all';
  const limit = +(sessionStorage.getItem('dmLimit') || 25);
  const d = await api(`/api/demand?dir=${dir}&filter=${filt}&limit=${limit}`);
  const c = d.context, st = d.settings || {};
  const head = '<h2>Demand trends <small>what sells more, or less, than a few weeks ago, and what is past its peak</small></h2>';
  if (!c || !c.then) return `<div class="panel">${head}<div class="empty">Not enough price history yet. This compares the last week of region sales with a week 2 to 4 weeks earlier, so it needs snapshots from both (the app saves one at every TSM scan while it runs).</div></div>`;
  const nowWeek = {from: c.today - 6, to: c.today}, thenWeek = {from: c.today - c.then[1] + 1, to: c.today - c.then[0]};
  const typ = c.typical_then, typW = c.typical_prev, up = dir !== 'down', peak = dir === 'peak';
  const sold = (w) => w ? num(w.sold, w.sold < 10 ? 1 : 0) : '–';
  const lastWeek = (r) => {
    const t = r.vs_prev;
    if (!t) return '<span class="pill">not enough data</span>';
    const word = t.trend === 'up' ? (up ? 'still rising' : 'picking up again') : (t.trend === 'down' ? (up ? 'turning down' : 'still falling') : 'levelling off');
    return `${t.from_nothing ? '<span class="up">new</span>' : chg(t.change)}<div class="pill">${word}</div>`;
  };
  const itemCell = (r) => `${rankCell(r.rank)}<td>${itemLink(r.item_id, r.name, r.quality)}<div class="hint">${esc(r.category)}${r.yours ? ' · <b class="yours-tag">you can get this</b>' : ''}</div>${r.phase ? `<div>${phasePill(r.phase)}</div>` : ''}</td>`;
  // past their peak (strategy item 5): the peak, now, how far below it in today's market, the gold a day lost since
  const peakBody = () => (d.rows || []).map((r) => {
    const ph = r.phase;
    return `<tr class="row${r.yours ? ' yours' : ''}" data-item="${r.item_id}">${itemCell(r)}
    <td class="num" title="${esc(`The region's highest week so far: a week's median ending on that day, ${st.peak_days}+ days with data`)}">${num(ph.peak_sold, ph.peak_sold < 10 ? 1 : 0)}<div class="pill">week to ${esc(dayText(ph.peak_day))}</div></td>
    <td class="num">${num(ph.now_sold, ph.now_sold < 10 ? 1 : 0)}<div class="pill">last week</div></td>
    <td class="num" title="${esc(`How far below its peak it sells now, counting how the whole market changed since that week (in today's market the peak is worth ${num(ph.peak_now_terms, 0)} a day)`)}">${chg(ph.off_peak)}</td>
    <td class="num">${money(r.now.price)}<div class="pill">${r.price_change !== null && r.price_change !== undefined ? `${chg(r.price_change)} in 3-4 weeks` : 'no earlier price'}</div></td>
    <td class="num">${money(r.peak_lost)}</td>
    <td>${esc(ph.text)}</td><td>${waysCell(r)}</td></tr>`;
  }).join('');
  const body = peak ? peakBody() : (d.rows || []).map((r) => {
    const t = r.vs_then;
    const tip = t.from_nothing ? 'It sold none that week.' : `It sold ${num(Math.abs(t.change) * 100, 0)}% ${t.change >= 0 ? 'more' : 'less'} than then; the typical item sold ${num(Math.abs(typ.factor - 1) * 100, 0)}% ${typ.factor >= 1 ? 'more' : 'less'}, so this one did ${num(t.rel, 2)} times as well as the typical item.`;
    return `<tr class="row${r.yours ? ' yours' : ''}" data-item="${r.item_id}">${itemCell(r)}
    <td class="num" title="${esc(`Median over ${r.then.days} days with data, ${weekText(r.then)}`)}">${t.from_nothing ? 'none' : sold(r.then)}</td>
    <td class="num" title="${esc(`Median over ${r.now.days} days with data, ${weekText(r.now)}`)}">${sold(r.now)}</td>
    <td class="num" title="${esc(tip)}">${t.from_nothing ? '<span class="up">new</span>' : chg(t.change)}</td>
    <td class="num">${lastWeek(r)}</td>
    <td class="num">${money(r.now.price)}<div class="pill">${r.price_change !== null && r.price_change !== undefined ? `${chg(r.price_change)} since then` : 'no earlier price'}</div></td>
    <td class="num">${money(Math.abs(r.extra))}</td>
    <td>${esc(r.reading_text)}</td><td>${waysCell(r)}</td></tr>`;
  }).join('');
  const opt = (v, label, cur) => `<option value="${v}" ${v === cur ? 'selected' : ''}>${label}</option>`;
  const shown = (d.rows || []).length;
  const typText = (t) => t.known ? `${t.factor >= 1 ? '+' : ''}${num((t.factor - 1) * 100, 0)}%` : 'unknown (too few items)';
  return `<div class="panel">${head}
    <div class="hint">Region sales over <b>${weekText(nowWeek)}</b> against <b>${weekText(thenWeek)}</b>. Over those weeks the typical item sold ${typText(typ)} (the middle of ${num(typ.items, 0)} items that sell at least ${st.min_sold} a day), so an item counts as selling more only when it did at least ${st.rise} times as well as that, and as selling less when it did at most ${num(1 / st.rise, 2)} times as well.</div>
    <div class="controls">
      <label class="chk">Show <select id="dm-dir">${opt('up', `Selling more (${num(d.up, 0)})`, dir)}${opt('down', `Selling less (${num(d.down, 0)})`, dir)}${opt('peak', `Past their peak (${num(d.peak, 0)})`, dir)}</select></label>
      <label class="chk">Items <select id="dm-filter">${opt('all', 'All', filt)}${opt('way', 'Ones the app has a way into', filt)}${opt('yours', 'Ones you can get now', filt)}</select></label>
    </div>
    ${shown && peak ? `<div class="tablewrap"><table><thead><tr><th class="rk">#</th><th title="The item: click the row for everything about it. Under it, its phase: hover for the numbers">Item</th>
      <th class="num" title="Sold a day in the whole region (TSM) in its best week so far">Sold a day at the peak</th>
      <th class="num" title="Sold a day in the whole region (TSM), the median over ${esc(weekText(nowWeek))}">Sold a day now</th>
      <th class="num" title="How far below its peak it sells now, counting how the whole market changed since then. Turning down: 20-40% below; faded: over 40%">Below the peak</th>
      <th class="num" title="What one sells for in the region now (TSM's average sale price, a long average that moves slowly), and its change over the 3-4 weeks">Price each</th>
      <th class="num" title="Gold a day the item's market lost since its peak: the price now times (its peak in today's market minus what it sells now). The list is in this order.">Gold a day lost since the peak</th>
      <th title="What the phase means for selling and stocking">What to do</th>
      <th title="The app's rows that supply this item, best first: a craft or flip with its profit a day, a farming spot with its gold an hour">Your way in</th></tr></thead><tbody>${body}</tbody></table></div>
      <div class="controls"><span class="hint">Showing ${num(shown, 0)} of ${num(d.total, 0)}.</span>${shown < d.total ? ' <button class="btn" id="dm-more">Show 25 more</button>' : ''}</div>`
    : shown ? `<div class="tablewrap"><table><thead><tr><th class="rk">#</th><th title="The item: click the row for everything about it. Under it, its peak-and-fade phase when it has one: hover for the numbers">Item</th>
      <th class="num" title="Sold a day in the whole region (TSM), the median over ${esc(weekText(thenWeek))}">Sold a day then</th>
      <th class="num" title="Sold a day in the whole region (TSM), the median over ${esc(weekText(nowWeek))}">Sold a day now</th>
      <th class="num" title="How much more or less it sells now than then. The typical item: ${esc(typText(typ))}">Change</th>
      <th class="num" title="The last week against the week before it: whether the change is still going. The typical item: ${esc(typText(typW))}">Last week</th>
      <th class="num" title="What one sells for in the region now (TSM's average sale price, a long average that moves slowly), and its change since then">Price each</th>
      <th class="num" title="${up ? 'How much more gold a day its market trades than if it had changed like the typical item: the price now times (sold a day now minus sold a day then grown like the typical item). The list is in this order.' : 'How much less gold a day its market trades than if it had changed like the typical item. The list is in this order.'}">${up ? 'Gold a day gained' : 'Gold a day lost'}</th>
      <th title="What the sales and the price together suggest">Likely reason</th>
      <th title="The app's rows that supply this item, best first: a craft or flip with its profit a day, a farming spot with its gold an hour">Your way in</th></tr></thead><tbody>${body}</tbody></table></div>
      <div class="controls"><span class="hint">Showing ${num(shown, 0)} of ${num(d.total, 0)}.</span>${shown < d.total ? ' <button class="btn" id="dm-more">Show 25 more</button>' : ''}</div>`
      : '<div class="empty">No items here.</div>'}
    <details class="how"><summary>How this is worked out</summary><div>From TSM's region numbers in this app's own price history (Forever data, the same for every realm, so the starter history counts too). TSM's "sold a day" changes once a day and swings by about a quarter from one day to the next even for items that sell thousands, so one day says little: each week here is the median of its days, and needs at least ${st.min_days} of them. The whole region sells more as the server fills up and more players use TSM, so each item is set against the typical item over the same weeks, and items that sell fewer than ${st.min_sold} a day in both weeks are left out (too few to tell). "Last week" compares the last 7 days with the 7 before them, to show whether a change is still going or has turned. The likely reason reads the sales and the price together: more sold at a higher price means more people want it; more sold at a lower price means more of it is offered; fewer sold at a higher price means it got scarcer; fewer at a lower price means fewer want it. A price change under ${num(st.price_move * 100, 0)}% counts as about the same. These describe what the region did, not a forecast, and sales mix supply and demand, so read them as hints.<br><br><b>Peak and fade.</b> Goods rise when players reach the levels that use them and fade once they move on (in WoW Classic, pre-raid gear rose as players reached 60 and fell once raid gear replaced it; Forever's own history shows it already, with mid-level cloth, bars and shards peaking in late November). For every item that sold at least ${st.peak_min} a day at its best, the app takes a week's median ending at each day of history (with at least ${st.peak_days} days of data), puts it in today's market terms (each week divided by how the typical item then compared with now) and finds the peak. <b>Rising</b>: at least ${num(st.near_peak * 100, 0)}% of its peak and the last week sold at least ${st.still_rising} times the week before, against the typical item: sell into it. <b>At its peak</b>: near the peak, no longer climbing fast: sell what you make, don't build up stock. <b>Turning down</b>: ${num(st.faded * 100, 0)}-${num(st.near_peak * 100, 0)}% of its peak, the peak at least ${st.turn_days} days back: stop stocking, sell what you hold. <b>Faded</b>: under ${num(st.faded * 100, 0)}%. Only items that rose to their peak (at least ${st.rise} times their low before it) get a phase; one that only ever fell is just selling less. The same phase shows as a flag on crafts, flips and material rows, and in My bags, and an alert comes when an item you watch, hold or see in Top picks or the plan turns down.</div></details></div>`;
}
// Server phase tracker (progression.py, strategy item 4): where the server is, from Forever data, and what rose before
// the next phase in WoW Classic (hand-curated, labelled Classic history), each item with its Forever data
function serverPanel(sv) {
  if (!sv) return '';
  const st = sv.settings || {};
  const at = sv.order.findIndex((o) => o.key === sv.stage);
  const steps = sv.order.map((o, i) => `<span class="flag ${i < at ? '' : (i === at ? 'good' : (i === at + 1 ? 'warn' : ''))}" title="${esc(o.classic)}">${i < at ? '✓ ' : (i === at ? '● ' : (i === at + 1 ? '→ ' : ''))}${esc(o.name)}</span>`).join(' ');
  const sold = (v) => num(v, v < 10 ? 1 : 0);
  const rows = (list) => list.map((r) => {
    const c = r.demand, t = c && c.vs_then;
    const trend = t ? `${t.from_nothing ? 'none' : sold(c.then.sold)} → ${sold(c.now.sold)}` : (r.sold_per_day ? 'too few to compare' : '');
    return `<tr class="row${r.yours ? ' yours' : ''}" data-item="${r.item_id}"><td>${itemLink(r.item_id, r.name, r.quality)}<div class="hint">${esc(r.note)}</div>${r.phase ? `<div>${phasePill(r.phase)}</div>` : ''}</td>
      <td class="num">${r.sold_per_day ? sold(r.sold_per_day) : '<span class="pill">none sold</span>'}${trend ? `<div class="pill" title="${esc(c && c.then ? `A week's median: ${weekText(c.then)}, then ${weekText(c.now)}` : '')}">${esc(trend)}</div>` : ''}</td>
      <td class="num">${money(r.price)}<div class="pill">${num(r.listed, 0)} listed</div></td>
      <td>${r.sources.length ? esc(r.sources.join('; ')) : '<span class="hint">not in the data the app reads</span>'}</td><td>${waysCell(r)}</td></tr>`;
  }).join('');
  const table = (list) => list.length ? `<div class="tablewrap"><table><thead><tr><th title="The item and why it mattered in WoW Classic (Classic history). Under it, its peak-and-fade phase in Forever: hover for the numbers">Item</th>
    <th class="num" title="Sold a day in the whole region now (TSM). Below: a week's median 3-4 weeks ago → the last week (Market tab, Demand trends)">Sold a day</th>
    <th class="num" title="What one usually sells for in the region (TSM), and how many are listed on your realm">Price each</th>
    <th title="What the data the app reads says about getting it: recipes, vendors, mobs and objects">How it is obtained</th>
    <th title="The app's rows that supply this item, best first">Your way in</th></tr></thead><tbody>${rows(list)}</tbody></table></div>` : '<div class="hint">No items listed for this phase.</div>';
  const raids = sv.raids.map((r) => `<div><b>${esc(r.name)}</b>: ${r.drops.map((x) => `${itemLink(x.item_id, x.name, 3)} ${x.sold_per_day >= st.raid_sold ? `<span class="up">${num(x.sold_per_day, 0)} sold a day</span>` : `<span class="pill">${x.in_tsm ? `${x.listed ? `${num(x.listed, 0)} listed, ` : ''}none sold` : 'not traded'}</span>`}`).join(' · ')}</div>`).join('');
  const dropped = (sv.dropped || []).length ? `<div class="hint">Left out because the item id no longer matches its name: ${sv.dropped.map((x) => `${x.id} (expected ${esc(x.expected)}, found ${esc(x.found || 'nothing')})`).join(', ')}</div>` : '';
  return `<div class="panel"><h2>Where the server is <small>a best guess from Forever data; the phases follow WoW Classic's order</small></h2>
    <div class="controls">${steps}</div>
    <div style="margin:6px 0"><b>Now: ${esc(sv.stage_name)}</b>${sv.next_name ? ` · <b>next: ${esc(sv.next_name)}</b>` : ''}</div>
    <ul class="examples">${sv.why.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
    <details class="how"><summary>Each raid's own drops on the auction house</summary><div>${raids}<div class="hint">When any of a raid's own drops sells ${st.raid_sold} or more a day in the region (TSM), guilds are running it.</div></div></details>
    <details class="how"><summary>How this is worked out</summary><div>From Forever data only. <b>Raids:</b> each raid's own drops (Molten Core's Fiery Core and Lava Core, Blackwing Lair's Elementium Ore, and so on); when any sells ${st.raid_sold} or more a day in the region, guilds are running that raid, and the latest such raid is the stage. <b>Many players at 60:</b> otherwise, when goods of item level ${st.endgame_level} and up take ${num(st.many_at_60 * 100, 0)}% or more of the gold the region trades a day (each item a week's median of sold a day times its sale price), else levelling. The cloth gauge below is a second sign. The phases and what rose before each are WoW Classic history, hand-curated: speculation, not Forever fact, and Forever's own raid schedule is not known to the app. An alert comes when the stage changes, and when an item of the next phase starts rising.</div></details></div>
    ${sv.next_name ? `<div class="panel"><h2>Get ready: ${esc(sv.next_name)} <small>what rose before it in WoW Classic (Classic history), with its Forever sales now</small></h2>
      <div class="hint">${esc(sv.next_classic)}</div>${table(sv.next_items)}</div>` : ''}
    ${sv.now_items.length ? `<div class="panel"><h2>Now: ${esc(sv.stage_name)} <small>what sold in this phase in WoW Classic (Classic history), with its Forever sales now</small></h2>
      <div class="hint">${esc(sv.now_classic)}</div>${table(sv.now_items)}${dropped}</div>` : dropped}`;
}
// Biggest markets (markets.py, the user's idea 2026-11-19): every item that sells, ranked by price and market size;
// a glowing gold border marks the ones you can get now (a craft, flip or farming spot you can do)
async function marketsPanel() {
  const sort = sessionStorage.getItem('mkSort') || 'score';
  const filt = sessionStorage.getItem('mkFilter') || 'all';
  const limit = +(sessionStorage.getItem('mkLimit') || 100);
  const d = await api(`/api/markets?sort=${sort}&filter=${filt}&limit=${limit}`);
  const way = waysCell;
  const body = (d.rows || []).map((r) => `<tr class="row${r.yours ? ' yours' : ''}" data-item="${r.item_id}" ${r.yours ? 'title="You can get this now: a craft, flip or farming spot you can do (see Your way in)"' : ''}>${rankCell(r.rank)}<td>${itemLink(r.item_id, r.name, r.quality)}<div class="hint">${esc(r.category)}${r.yours ? ' · <b class="yours-tag">you can get this</b>' : ''}</div></td>
    <td class="num">${money(r.price)}</td><td class="num">${num(r.sold_per_day, r.sold_per_day < 10 ? 1 : 0)}</td><td class="num">${money(r.gold_a_day)}</td><td class="num">${num(r.listed, 0)}</td>
    <td>${r.sources.length ? esc(r.sources.join('; ')) : '<span class="hint">not in the data the app reads (often a dungeon or world drop)</span>'}</td>
    <td>${way(r)}</td><td><a href="${esc(r.wowhead)}" target="_blank" rel="noopener" title="How to get it, on Wowhead's WoW: Forever pages">Wowhead</a></td></tr>`).join('');
  const opt = (v, label, cur) => `<option value="${v}" ${v === cur ? 'selected' : ''}>${label}</option>`;
  const shown = (d.rows || []).length;
  return `<div class="panel"><h2>Biggest markets <small>every item that sells, by what it is worth and how much of it sells</small></h2>
    <div class="controls">
      <label class="chk">Order <select id="mk-sort">${opt('score', 'Price and market size (best first)', sort)}${opt('gold', 'Gold traded a day', sort)}${opt('price', 'Price each', sort)}</select></label>
      <label class="chk">Show <select id="mk-filter">${opt('all', `All items (${num(d.all, 0)})`, filt)}${opt('yours', `Ones you can get now (${num(d.yours, 0)})`, filt)}${opt('way', `Ones the app has a way into (${num(d.way, 0)})`, filt)}${opt('noway', `Ones the app has no way into yet (${num(d.all - d.way, 0)})`, filt)}</select></label>
    </div>
    <div class="hint"><span class="yours-sample">Glowing gold border</span>: you can get it now, with a craft, flip or farming spot the app found that you can do.</div>
    ${shown ? `<div class="tablewrap"><table><thead><tr><th class="rk">#</th><th title="The item: click the row for everything about it">Item</th>
      <th class="num" title="What one usually sells for (TSM region sale average, odd ones left out)">Price each</th>
      <th class="num" title="Sold a day in the whole region (TSM)">Sold a day</th>
      <th class="num" title="Sold a day times the price: how big the market is, not what you would earn">Gold traded a day</th>
      <th class="num" title="Listings on your realm at the last scan">Listed</th>
      <th title="What the data the app reads says about getting it: recipes, vendors, QuestieDB mobs and objects, containers">How it is obtained</th>
      <th title="The app's rows that supply this item, best first: a craft or flip with its profit a day, a farming spot with its gold an hour">Your way in</th><th title="Its page on Wowhead Forever: how to get it, who drops or sells it">Look it up</th></tr></thead><tbody>${body}</tbody></table></div>
      <div class="controls"><span class="hint">Showing ${num(shown, 0)} of ${num(d.total, 0)}.</span>${shown < d.total ? ' <button class="btn" id="mk-more">Show 100 more</button>' : ''}</div>`
      : '<div class="empty">No items found.</div>'}
    <details class="how"><summary>How this is worked out</summary><div>Every item with sales recorded in the region (TSM). "Price and market size" ranks by the price of one times the square root of how many sell a day: an expensive item that sells a few times a day ranks with a cheaper one that sells many times more, and a cheap item with a huge market (cloth) does not crowd out the valuable ones. "Gold traded a day" is sold a day times the price: the size of the market, not your income (your share of the sales is about ${num((d.share || 0.2) * 100, 0)}%, and other sellers compete). "How it is obtained" lists what the game data and your addons say: the recipes that make it, a vendor that sells it, the mobs and objects QuestieDB lists as dropping it (who, not how often), and containers read on Wowhead Forever. "Your way in" is the app's own rows for it: crafts and vendor flips with their profit a day, farming spots with their gold an hour (a spot gives other items too); a gold border means at least one of them is something you can do now. When there is none, or the item comes from somewhere the app does not read (dungeon bosses, world drops), its Wowhead Forever page says how to get it; tell Claude what you find and it can be added. Click a row for everything about the item.</div></details></div>`;
}
// Recipe finder (recipefinder.py, strategy item 6): every recipe you have to learn, where it comes from, its cheapest
// price in gold, what its craft earns, and whether to get it before the next phase
const placeAt = (n) => `${npcLink(n.npc, n.name)}${n.zone ? ` (${esc(n.zone)}${n.x != null ? ` ${num(n.x, 0)}, ${num(n.y, 0)}` : ''})` : ''}`;
const pctText = (v) => v == null ? '' : `${num(v * 100, v < 0.01 ? 2 : (v < 0.1 ? 1 : 0))}%`;
function recipeWay(w) {
  const FR = '<span class="pill" title="From the ForeverRecipes addon: Forever client data plus its author\'s observations; some drop chances are WoW Classic reference data">ForeverRecipes</span>';
  if (w.kind === 'trainer') return `a trainer${w.cost != null ? ` for ${money(w.cost)}` : ''}${w.skill ? ` (at skill ${w.skill})` : ''}${w.trainers.length ? `: ${w.trainers.map(placeAt).join(', ')}${w.count > w.trainers.length ? ` and ${w.count - w.trainers.length} more` : ''}` : ''} ${FR}`;
  if (w.kind === 'vendor') return `sold by ${placeAt(w)} for ${w.cost != null ? money(w.cost) : 'a price not recorded'}${w.limited ? ' <span class="pill" title="Limited stock: the vendor has only a few, and restocks after a while. Another player may buy it first">limited stock</span>' : ''}`;
  if (w.kind === 'currency') return `sold by ${placeAt(w)} for ${esc(w.text)} <span class="pill" title="Not for gold: a currency or items the vendor takes instead">not gold</span>`;
  if (w.kind === 'ah') return `on the AH for ${money(w.cost)} <span class="pill" title="TSM: ${esc(w.source)}">${esc(w.source)}</span>`;
  if (w.kind === 'drop' || w.kind === 'world_drop') {
    const mobs = w.mobs.map((m) => `${placeAt(m)}${m.chance != null ? ` ${pctText(m.chance)}` : ''}${m.kills ? `<span class="pill"> of ${num(m.kills, 0)} kills</span>` : ''}`).join(', ');
    const src = w.forever ? `<span class="pill" title="Wowhead Forever's counts on the recipe item's page (read ${esc(w.read)}): Forever data">Wowhead Forever, ${num(w.mob_count, 0)} kinds of mob</span>` : FR;
    return `${w.kind === 'world_drop' ? 'a world drop, rare from many mobs: ' : 'drops from '}${mobs}${w.mob_count > w.mobs.length ? ` and ${num(w.mob_count - w.mobs.length, 0)} more` : ''} ${src}`;
  }
  if (w.kind === 'container') return `found in ${w.names.map(esc).join(', ')}${w.count > w.names.length ? ` and ${w.count - w.names.length} more` : ''} ${FR}`;
  if (w.kind === 'quest') return `a quest reward: <b>${esc(w.name)}</b>${w.level ? ` (level ${w.level})` : ''}${w.start ? `, from ${esc(w.start)}${w.zone ? ` in ${esc(w.zone)}` : ''}` : ''}`;
  return esc(w.kind);
}
async function recipesPanel() {
  const g = (k, d) => sessionStorage.getItem(k) || d;
  const prof = g('rfProf', ''), learn = g('rfLearn', 'unknown'), how = g('rfHow', 'all'), ahead = g('rfAhead', '') === '1', sort = g('rfSort', 'worth');
  const limit = +g('rfLimit', '50');
  const d = await api(`/api/recipes?profession=${encodeURIComponent(prof)}&learn=${learn}&how=${how}&ahead=${ahead ? 1 : ''}&sort=${sort}&limit=${limit}`);
  const opt = (v, label, cur) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label)}</option>`;
  const KNOWN = {true: '<span class="flag good" title="TSM\'s recipe list for your character has it">you know it</span>', false: '<span class="flag" title="TSM\'s recipe list for your character doesn\'t have it">not learned yet</span>', null: '<span class="pill" title="TSM has no recipe list for this profession on your character (open the profession in game with TSM installed)">not known whether you have it</span>'};
  const body = (d.rows || []).map((r) => {
    const c = r.craft, ch = r.cheapest;
    const KIND = {trainer: 'at a trainer', vendor: 'from a vendor', ah: 'on the AH'};
    const ratio = r.ah_vs_vendor && (r.ah_vs_vendor >= 1.5 || r.ah_vs_vendor <= 0.67) ? `<div class="pill" title="The recipe item on the AH against a vendor's price">AH ${num(r.ah_vs_vendor, 1)}× the vendor's price</div>` : '';
    const flip = r.flip ? `<div class="pill" title="The app found a vendor flip for this recipe item: buy it from the vendor, sell it on the AH (Flips tab)">vendor flip: ${moneyText(r.flip.daily)} a day</div>` : '';
    const back = (dd) => dd < 1 ? 'pays back within a day' : `pays back in ${num(dd, 1)} days`;
    const earn = c ? `${money(c.daily)}<span class="pill"> a day</span><div class="hint">${esc(c.title)}</div>${c.pays_back_days != null ? `<div class="pill" title="Days of crafting at this row's pace before its profit pays for learning it">${back(c.pays_back_days)}</div>` : ''}${c.doable ? '' : `<div class="needs">${esc(c.needs || 'not yet')}</div>`}${flagHtml(c.flags || [])}` : '<span class="hint">no craft row: its product doesn\'t sell or isn\'t priced</span>';
    return `<tr class="row" data-item="${r.item_id}">${rankCell(r.rank)}<td>${itemLink(r.item_id, r.name, r.quality)}${r.recipe && r.recipe !== r.name ? `<div class="hint">${esc(r.recipe)}</div>` : ''}<div class="hint">${esc(r.profession)} ${r.skill}${r.skill_exact ? '' : '~'}${r.level ? ` · level ${r.level}` : ''}${r.recipe_items.length ? ` · ${r.recipe_items.map((i) => itemLink(i.item_id, i.name, 1)).join(', ')}` : ''}</div><div>${KNOWN[r.known]}${r.tradeable === false ? ' <span class="pill" title="The recipe item binds when picked up: you can\'t buy it from another player">binds on pickup</span>' : ''}${r.unverified ? ' <span class="flag bad">unverified recipe</span>' : ''}${r.phase ? ` ${phasePill(r.phase)}` : ''}</div></td>
      <td>${r.ways.length ? `<ul class="examples">${r.ways.map((w) => `<li>${recipeWay(w)}</li>`).join('')}</ul>` : '<span class="hint">no source in the data the app reads; its Wowhead Forever page may say</span>'}</td>
      <td class="num">${ch ? `${money(ch.cost)}<div class="pill">${esc(KIND[ch.kind] || ch.kind)}</div>` : '<span class="pill">not for gold now</span>'}${ratio}${flip}</td>
      <td class="num">${earn}</td>
      <td>${r.ahead ? `<span class="flag good">get it ahead</span><div class="hint">${esc(r.ahead[0].toUpperCase() + r.ahead.slice(1))}.</div>` : ''}</td></tr>`;
  }).join('');
  const shown = (d.rows || []).length;
  const mineLabel = d.mine.length ? 'Your professions' : 'Your professions (none set)';
  return `<div class="panel"><h2>Recipe finder <small>every recipe you have to learn: where it comes from, what it costs, what it earns</small></h2>
    <div class="controls">
      <label class="chk" title="${esc(d.mine.length ? `Your professions: ${d.mine.join(', ')}` : 'No crafting profession set for your character (Settings)')}">Profession <select id="rf-prof">${opt('mine', mineLabel, d.profession)}${opt('all', 'All professions', d.profession)}${d.professions.map((p) => opt(p, p, d.profession)).join('')}</select></label>
      <label class="chk">Show <select id="rf-learn">${opt('unknown', 'Recipes you haven\'t learned', learn)}${opt('all', 'All recipes', learn)}</select></label>
      <label class="chk">Got by <select id="rf-how">${opt('all', 'Any way', how)}${opt('gold', 'Gold now: trainer, vendor or AH', how)}${opt('drop', 'Drops and chests', how)}${opt('quest', 'Quests', how)}${opt('currency', 'Other currencies', how)}</select></label>
      <label class="chk">Order <select id="rf-sort">${opt('worth', 'Its craft earns the most', sort)}${opt('cheap', 'Cheapest to learn', sort)}${opt('payback', 'Pays back soonest', sort)}${opt('skill', 'By skill', sort)}</select></label>
      ${d.next_name ? `<label class="chk"><input type="checkbox" id="rf-ahead" ${ahead ? 'checked' : ''}> only ones to get ahead of ${esc(d.next_name)} (${num(d.ahead, 0)})</label>` : ''}
    </div>
    ${shown ? `<div class="tablewrap"><table><thead><tr><th class="rk">#</th><th title="What the recipe makes, its profession and skill, the recipe item, and whether you know it (TSM's recipe list). Click the row for the product">Recipe</th>
      <th title="Every way to learn it the data knows: trainers, vendors (gold, limited stock, other currencies), the AH, drops (Wowhead Forever's counts where read, else ForeverRecipes), chests and quests. Cheapest gold way first">Where to get it</th>
      <th class="num" title="The cheapest way to learn it with gold now: a trainer's fee, a vendor's price or the recipe item on the AH">Cheapest with gold</th>
      <th class="num" title="The app's best craft row for it: profit a day at your share of the market, and how soon that pays for learning it">Its craft earns</th>
      <th title="Worth getting before the next phase: its product sold most then in WoW Classic (Classic history), or its sales are rising in Forever">Get it ahead?</th></tr></thead><tbody>${body}</tbody></table></div>
      <div class="controls"><span class="hint">Showing ${num(shown, 0)} of ${num(d.total, 0)} (${num(d.all, 0)} recipes to learn in all).</span>${shown < d.total ? ' <button class="btn" id="rf-more">Show 50 more</button>' : ''}</div>`
      : '<div class="empty">No recipes here.</div>'}
    <details class="how"><summary>How this is worked out</summary><div>Every recipe of the crafting professions that you have to learn (the ones that come with the profession, item uses and tools are left out), from Forever's recipe list (ForeverRecipes). <b>Where to get it</b>: trainers and their fees, vendors and their prices (limited stock means a few at a time, restocked slowly; some vendors take Merchant's Favor or items, not gold), quests, chests and containers come from the ForeverRecipes addon (Forever client data plus its author's observations), vendors also from QuestieDB; the recipe item's AH price from TSM. Drops: Wowhead Forever's counts where the recipe item's page has been read (Forever data: each mob's share of kills that dropped it), else the chances ForeverRecipes recorded (partly WoW Classic reference data). A drop from ${d.settings.world_mobs} or more kinds of mob, each under ${num(d.settings.world_chance * 100, 1)}%, is a world drop. Your faction's trainers, vendors and quests only. <b>Cheapest with gold</b>: the lowest of a trainer's fee, a vendor's price and the AH price now; the AH against a vendor's price shows where one is far off, and a vendor flip when the app found one. <b>Its craft earns</b>: the app's best craft row for the recipe (Crafting tab), with how many days of crafting pay for learning it. As in Top picks, a row without a problem comes first (one that barely sells, or a disenchant value that is only an estimate, sinks below), so the list's order is what the recipe can be counted on to earn. <b>Get it ahead</b>: its product is on the next phase's list (Investments tab, Where the server is: WoW Classic history) or its sales are rising in Forever (Market tab, Demand trends). "You know it" comes from TSM's recipe list for your character, which TSM keeps once you open a profession in game.</div></details></div>`;
}
// Levelling planner (strategy item 2; overhauled 2026-11-19): the cheapest path from one skill to another, with what
// the materials cost, what the products bring back (AH, vendor, disenchant) and a shopping list
async function levellingPanel() {
  const prof = sessionStorage.getItem('levelProf') || '';
  const skill = sessionStorage.getItem('levelSkill') || '';
  const target = sessionStorage.getItem('levelTarget') || '';
  const useDe = sessionStorage.getItem('levelDe') !== '0';
  const d = await api(`/api/levelling?profession=${encodeURIComponent(prof)}&skill=${encodeURIComponent(skill)}&target=${encodeURIComponent(target)}&de=${useDe ? 1 : 0}`);
  if (d.error) return `<div class="panel"><h2>Levelling a profession</h2><div class="hint">${esc(d.error)}</div></div>`;
  const opts = d.professions.map((p) => `<option value="${esc(p)}" ${p === d.profession ? 'selected' : ''}>${esc(p)}${d.yours[p] !== undefined ? ` (you: ${d.yours[p]})` : ''}</option>`).join('');
  const OWN = `<span class="pill" title="Your gathering profession gives this (Forever data: Wowhead Forever skinning pages, QuestieDB with GatherLite's ore and herb nodes): counted at what you would get for selling it, not at what it costs to buy">yours</span>`;
  const mats = (st) => st.mats.map((m) => `${m.count}× ${itemLink(m.item_id, m.name)}${m.own ? ` ${OWN}` : ''}`).join(', ');
  const ch = (st) => {
    const c = st.channels;
    const de = c.disenchant ? ` · disenchant ${money(c.disenchant)}${c.disenchant_can ? '' : ' (no one can yet)'} ${c.disenchant_source === 'forever' ? '<span class="pill" title="Wowhead Forever disenchant counts from the product\'s page">Forever</span>' : c.disenchant_source === 'tsm' ? '<span class="pill" title="TSM\'s disenchant table (its Forever section), an estimate">TSM</span>' : '<span class="pill" title="WoW Classic table (ForeverRecipes), an estimate">Classic</span>'}` : '';
    return `AH ${c.AH ? money(c.AH) : '–'}${c.AH && st.ah_cap ? ` (the AH takes about ${num(st.ah_cap, st.ah_cap < 10 ? 1 : 0)} in ${num(d.ah_days, 0)} days at your share)` : ''} · vendor ${money(c.vendor)}${de}`;
  };
  // a product that sells less than about once every 2 days at your share: said under Back (the user, 2026-11-19)
  const slow = (st) => {
    const every = st.ah_per_day > 0 ? Math.round(1 / st.ah_per_day) : 0;
    return st.channels.AH && /^AH/.test(st.back_how) && every >= 2 ? `<div class="hint" title="Your share (${num(STATE.settings.market_share * 100, 0)}%) of the region's sales of this product, from TSM. The path counts only the sales within ${num(d.ah_days, 0)} days; the rest go to a vendor or disenchanting.">slow: about 1 sale every ${every} days</div>` : '';
  };
  const FIND = {drop: 'it only drops', quest: 'a quest reward', vendor: 'sold for another currency, not gold', unknown: 'no source known'};
  const at = (n) => `${npcLink(n.npc, n.name)}${n.zone ? ` (${esc(n.zone)}${n.x != null ? ` ${num(n.x, 0)}, ${num(n.y, 0)}` : ''})` : ''}`;
  const where = (st) => {
    if (st.known) return '<div class="hint">You know this recipe.</div>';
    const s = st.sources;
    if (!s) return '';
    const parts = [];
    if (s.automatic) parts.push('comes with the profession');
    if (s.trainer_count) parts.push(`a trainer${s.fee != null ? ` for ${money(s.fee)}` : ''}${s.fee_skill ? ` (at skill ${s.fee_skill})` : ''}: ${s.trainers.map(at).join(', ')}${s.trainer_count > s.trainers.length ? ` and ${s.trainer_count - s.trainers.length} more` : ''}`);
    s.items.forEach((i) => { if (i.ah) parts.push(`${itemLink(i.item_id, i.name)} on the AH for ${money(i.ah.cost)} (${esc(i.ah.source)})`); });
    if (s.sold_by.length) parts.push(`sold by ${s.sold_by.slice(0, 3).map((v) => `${at(v)} for ${v.copper != null ? money(v.copper) : esc(v.cost_text || 'a price not known')}${v.limited ? ' <span class="pill" title="Limited stock: the vendor has only a few, and restocks after a while">limited</span>' : ''}`).join(', ')}${s.sold_by.length > 3 ? ` and ${s.sold_by.length - 3} more` : ''}`);
    if (s.dropped_by.length) parts.push(`drops from ${s.dropped_by.map((r) => `${at(r)}${r.chance != null ? ` ${num(r.chance, 2)}%` : ''}`).join(', ')}`);
    if (s.other_drops.length) parts.push(`found in ${s.other_drops.slice(0, 4).map((o) => esc(o.name)).join(', ')}`);
    if (s.quests.length) parts.push(`quest reward: ${s.quests.map((q) => `${esc(q.name)}${q.level ? ` (level ${q.level})` : ''}${q.start ? `, from ${esc(q.start)}${q.zone ? ` in ${esc(q.zone)}` : ''}` : ''}`).join('; ')}`);
    return `<div class="hint">Where to learn it: ${parts.length ? parts.join(' · ') : 'no source known'} <span class="pill" title="Trainers, vendors, drop chances (the top 5 recorded, in %) and quests come from the ForeverRecipes addon: Forever client data plus its author's observations, some of it WoW Classic reference data. Vendors also from QuestieDB; AH prices from TSM.">ForeverRecipes</span></div>`;
  };
  const WAIT = `<span class="pill flag" title="No one is selling this pattern on your realm's AH now: its price is TSM's market value (or the region's). You may have to wait for one to be listed, or get it another way (under the recipe). The price still counts in the totals.">may have to wait</span>`;
  const learnCell = (st) => st.find ? `<span class="pill flag" title="You can't buy this with gold now (${esc(FIND[st.find] || st.find)}): the path uses it only where no recipe you can buy gives a point. Its cost isn't in the totals. Where to find it: under the recipe.">find it: ${esc(FIND[st.find] || st.find)}</span>` : st.learn ? `${money(st.learn)} <span class="pill">${esc(st.learn_how)}</span>${st.learn_wait ? ` ${WAIT}` : ''}` : '';
  // the next profession rank (Journeyman to pass 75, Expert 150, Artisan 225), where the path needs it (2026-11-19)
  const CLASSIC_RANK = `<span class="pill" title="The fee, the skill and the level come from SkillUpForever's tables, which take them from the WoW Classic database (CMaNGOS classic-db; fees before any reputation discount), and so does which trainers teach the rank: not checked for Forever. Names and places of the trainers: ForeverRecipes, QuestieDB. If the trainer asks for something else, tell Claude.">Classic database</span>`;
  const FOREVER_BOOK = `<span class="pill" title="The book, the rank it teaches and the skill it asks for come from the game's own tables for the Forever client (read by SkillUpForever); its price is the cheapest of the AH and a vendor, else its list price.">Forever game files</span>`;
  const CLASSIC_QUEST = `<span class="pill" title="That this quest teaches the rank comes from the WoW Classic database (SkillUpForever's tables); the quest's name, who gives it and the skill and level it asks for come from QuestieDB's Forever data.">Classic database, quest from QuestieDB</span>`;
  const trainRow = (t) => {
    const how = t.how === 'trainer' ? `at a trainer for ${money(t.cost)}${t.trainers.length ? ` (${t.trainers.map(at).join(', ')}${t.trainer_count > t.trainers.length ? ` and ${t.trainer_count - t.trainers.length} more` : ''})` : ''}`
      : t.how === 'unknown' ? ''
      : t.how === 'book' ? `by reading the book ${itemLink(t.item_id, t.book_name)}, ${money(t.cost)} (${esc(t.source)})`
      : `from a quest: ${t.quest_name ? `<b>${esc(t.quest_name)}</b>` : `quest ${t.quest}`}${(t.givers || []).length ? `, from ${t.givers.map(at).join(' or ')}` : ''}`;
    const needs = [t.skill ? `skill ${t.skill}` : '', t.level ? `character level ${t.level}${t.level_short ? ` (you are ${d.level})` : ''}` : ''].filter(Boolean).join(' and ');
    return `<tr class="train"><td class="num">${t.at}</td><td colspan="5"><b>Train ${esc(t.name)}</b>: your skill stops at ${t.at} until you do, then it can go up to ${t.cap}. ${t.how === 'unknown' ? 'Where to learn it and what it costs are not known: they came from SkillUpForever\'s tables, and it is not installed. Not counted in the totals.' : `Learn it ${how}.`}${needs ? ` It asks for ${needs}.` : ''}${t.level_short ? ` <span class="pill flag" title="Your character's level is below what this rank asks for: the path stops here until you level up">level too low</span>` : ''} ${t.how === 'unknown' ? '' : t.how === 'book' ? FOREVER_BOOK : t.how === 'quest' ? (t.forever_quest ? CLASSIC_QUEST : CLASSIC_RANK) : CLASSIC_RANK}</td>
      <td class="num">${t.how === 'unknown' ? '?' : `<b>${money(t.cost)}</b>`}</td><td class="num">${money(t.cumulative)}</td><td></td></tr>`;
  };
  const rows = d.steps.map((st) => `${st.train ? trainRow(st.train) : ''}<tr><td class="num">${st.from}–${st.to}</td>
    <td>${itemLink(st.product_id, st.recipe)}<div class="hint">each craft: ${mats(st)}</div></td>
    <td><span class="pill lvl-${st.color}" title="Its colour when you start this stretch: orange always gives a point, yellow usually, green sometimes">${esc(st.color)}</span></td>
    <td class="num">${num(st.crafts, 1)}<div class="hint">buy for ${st.crafts_to_buy}</div></td>
    <td class="num">${money(st.mats_cost)}</td>
    <td class="num">${money(st.back)}<div class="hint">${esc(st.back_how)}</div>${slow(st)}</td>
    <td class="num"><b>${money(st.cost)}</b></td><td class="num">${money(st.cumulative)}</td>
    <td>${learnCell(st)}</td></tr>
    <tr class="sub"><td></td><td colspan="8" class="hint">One product sells back for: ${ch(st)}${where(st)}</td></tr>`).join('');
  const shop = (d.shopping || []).map((m) => `<tr><td>${itemLink(m.item_id, m.name)}${m.own ? ` ${OWN}` : ''}</td><td class="num">${num(m.count, 0)}</td><td class="num">${money(m.each)}${m.bulk_each ? `<div class="hint" title="Buying ${num(m.count, 0)} at once: only the first few are at the lowest listing. An estimate from TSM's lowest listing, how many listings there are and its average of the cheapest ones at the last scan${m.bulk_deep ? '; this many is beyond the cheap listings TSM can see, so it is a floor' : ''}">about ${money(m.bulk_each)} each bought at once${m.bulk_deep ? ' or more' : ''}</div>` : ''}</td><td class="num">${money(m.total)}</td></tr>`).join('');
  const unlocks = d.unlocks.length ? `<h3>What it unlocks on the way</h3><table><thead><tr><th class="num" title="The skill this craft needs">Skill</th><th title="A craft the path unlocks, from the Crafting table">Craft</th><th class="num" title="Profit a day once you have the skill (and the gold), from the Crafting table">Profit a day</th><th class="num" title="The path's total cost from your skill to this one (a minus: you would earn that much on the way)">Cost to get there</th></tr></thead><tbody>${d.unlocks.map((u) => `<tr class="row" data-item="${u.item_id}"><td class="num">${u.skill}</td><td>${linkName(u.title, u.item_id, u.name, u.quality)}</td><td class="num">${money(u.daily)}</td><td class="num">${u.cost_to_reach == null ? '–' : money(u.cost_to_reach)}</td></tr>`).join('')}</tbody></table>` : '';
  const ench = d.profession === 'Enchanting' ? `<div class="hint">⚠ Enchantments make no item, so they are not in the game's recipe tables this tool reads: the path below uses only the Enchanting crafts that make an item (rods, wands, oils, essences), so a real Enchanting path, with enchantments, may well be cheaper. Check it by hand.</div>` : '';
  const end = ench + (d.stuck_at ? `<div class="hint">⚠ The path stops at <b>${d.stuck_at}</b>: no recipe in the game gives a skill point there (not even one that only drops), or its materials have no price.</div>` : '')
    + (d.to_find.length ? `<div class="hint">⚠ ${d.to_find.length === 1 ? 'One recipe' : `${d.to_find.length} recipes`} on this path can't be bought with gold now: ${d.to_find.map((f) => `<b>${esc(f.recipe)}</b> (from skill ${f.from}: ${esc(FIND[f.how] || f.how)})`).join(', ')}. ${d.to_find.length === 1 ? "The path uses it only where nothing you can buy gives a point; what it costs you isn't in the totals. Where to find it" : "The path uses them only where nothing you can buy gives a point; what they cost you isn't in the totals. Where to find each"}: under the recipe below.</div>` : '')
    + ((d.to_wait || []).length ? `<div class="hint">⚠ ${d.to_wait.length === 1 ? 'One pattern' : `${d.to_wait.length} patterns`} on this path ${d.to_wait.length === 1 ? 'is' : 'are'} not on your realm's AH now: ${d.to_wait.map((f) => `<b>${esc(f.recipe)}</b> (from skill ${f.from})`).join(', ')}. ${d.to_wait.length === 1 ? 'Its price is' : 'Their price is'} TSM's market value, so you may have to wait for one to be listed, or get it another way (under the recipe).</div>` : '')
    + (d.training || []).filter((t) => t.level_short).map((t) => `<div class="hint">⚠ ${esc(t.name)} asks for character level ${t.level} and you are ${d.level}: the path stops at ${t.at} until you level up.</div>`).join('');
  const card = (label, value, hint) => `<div class="stat"><div class="hint">${label}</div><div class="v">${value}</div>${hint ? `<div class="hint">${hint}</div>` : ''}</div>`;
  const deNote = d.enchanter ? `${esc(d.enchanter.name)} has Enchanting ${d.enchanter.skill}` : 'none of your characters has Enchanting';
  return `<div class="panel" id="levelling"><h2>Levelling a profession <small>the cheapest path from one skill to another, at today's prices</small></h2>
    <div class="controls"><select id="lp">${opts}</select> <label class="chk">from skill <input id="ls" type="number" min="1" max="299" value="${d.skill}" style="width:5em" title="Where you start: your skill now, or any skill"></label> <label class="chk">to skill <input id="lt" type="number" min="2" max="300" value="${d.target}" style="width:5em" title="Where you want to get to (300 is the most)"></label>
      <label class="chk" title="Count disenchanting a product where one of your characters has the Enchanting skill for it (${deNote}). Its value comes from TSM\'s disenchant table (an estimate; marked TSM), else from WoW: Forever counts where the product\'s Wowhead Forever page is read and TSM has no entry (marked Forever)."><input type="checkbox" id="lde" ${useDe ? 'checked' : ''}> count disenchanting</label></div>
    ${d.steps.length ? `<div class="stats">${card('Skill', `${d.skill} → <b>${d.reached}</b>${d.reached < d.target && !d.stuck_at ? ` of ${d.target}` : ''}`, `about ${num(d.crafts, 0)} crafts`)}
      ${card('Materials to buy', money(d.materials_total), `every craft on the path${d.bulk_total ? `, with ${money(d.bulk_total)} for buying many at once (an estimate)` : ''}`)}
      ${card('Back from the products', money(d.back_total), 'sold on the AH, to a vendor or disenchanted, whichever pays most')}
      ${card('Learning', money(d.learn_total + (d.train_total || 0)), `recipes ${money(d.learn_total)} (trainer fees and patterns, once each${d.to_find.length ? `; plus ${d.to_find.length} to find, no gold price` : ''})${(d.training || []).some((t) => t.how !== 'unknown') ? `; ranks ${money(d.train_total)} (${d.training.filter((t) => t.how !== 'unknown').map((t) => esc(t.name)).join(', ')}: Classic database fees)` : ''}${(d.training || []).some((t) => t.how === 'unknown') ? '; rank training fees not known (not counted)' : ''}`)}
      ${card('Net cost', `<b>${money(d.total)}</b>`, d.total < 0 ? 'a minus: you would earn that much on the way' : 'materials - back + learning')}</div>` : `<div class="hint">Nothing to plan from here.</div>`}
    <div class="hint">Recipes you know: ${d.known} (${esc(d.known_source)}).</div>
    ${end}
    ${d.steps.length ? `<div class="tablewrap"><table class="level"><thead><tr><th class="num" title="The skill points this stretch covers, from - to">Skill</th><th title="The recipe to craft for these points; under it, what one craft takes and where to learn it">Recipe</th><th title="Its colour when you start the stretch: orange always gives a point, yellow usually, green sometimes">Colour</th><th class="num" title="Expected crafts for this stretch (a yellow or green recipe does not always give a point), and how many to buy materials for">Crafts</th><th class="num" title="What the materials for these crafts cost (cheapest of vendor and AH; your own gathered materials at what they would sell for)">Materials</th><th class="num" title="What the products bring back, and how: the AH, at the lower of the lowest listing and its usual sale price, for as many as your share of ${num(d.ah_days, 0)} days of its sales; then the better of a vendor and disenchanting">Back</th><th class="num" title="Materials minus what comes back, plus learning: what this stretch really costs">Net</th><th class="num" title="Net cost from your skill to the end of this stretch">Total so far</th><th title="What learning it costs, paid once: a trainer's fee or the pattern (AH or vendor)">Learn</th></tr></thead><tbody>${rows}</tbody></table></div>` : ''}
    ${shop ? `<h3>Shopping list <small>everything to buy for the whole path (whole crafts)</small></h3><table><thead><tr><th title="What to buy (or gather) for the whole path">Material</th><th class="num" title="How many, for whole crafts">Count</th><th class="num" title="Price each: the cheaper of a vendor and your realm's AH; what you gather yourself at what it would sell for">Each</th><th class="num" title="Count x each">Total</th></tr></thead><tbody>${shop}</tbody></table>` : ''}
    ${unlocks}
    <details class="how"><summary>How this is worked out</summary><div>The path is chosen as a whole, not point by point: start with the recipes you know and the ones that come with the profession, then learn the recipe that saves the most over every skill point it would take, minus what it costs to learn (a trainer fee, or the pattern on the AH or from a vendor), and drop any learned recipe that no longer pays for itself; repeat until nothing changes. Each skill point then uses the cheapest recipe you have. A point's cost is one craft's net cost (materials, at the cheapest of vendor and AH, a material your gathering gives${d.own_materials.length ? ` (${esc(d.own_materials.join(', '))})` : ''} at what it would sell for (marked "yours", only where Forever data says your gathering gives it: Wowhead Forever's skinning pages, QuestieDB's ore and herb nodes as GatherLite types them, and bars smelted from them), minus what the product brings back) divided by the chance that the craft gives a point. That chance follows the WoW Classic rule (not checked for Forever): orange always, then from yellow to grey (grey − skill) ÷ (grey − yellow), grey never; the colours are SkillUpForever's Forever thresholds, with ForeverRecipes filling the gaps. A product brings back the best of: the AH after the cut, at the lower of your realm's lowest listing and the region's usual sale price (a listing above what buyers usually pay can sit unsold), but only for as many as your share of ${num(d.ah_days, 0)} days of its sales takes (${num(STATE.settings.market_share * 100, 0)}% of the region's; Settings, "Levelling: AH sales within"), then the better of a vendor and disenchanting it. So a product that sells once every few days counts at most once on the AH, and "slow" under Back says how often it sells: a path should not rest on sales that take a week to come. Disenchanting counts only where one of your characters has the Enchanting skill (${deNote}) and the box is ticked; its value is a WoW Classic table (ForeverRecipes calls it a provisional estimate). Then the path is worked out again with how many of each product it really makes, so the AH's limit is counted. Every recipe in the game is considered, not only the ones you know: trainer recipes, patterns on the AH (TSM's price) or from a vendor, and patterns you can't buy with gold now (they only drop, come from a quest, or cost another currency). Those have no price, so the path uses one only where no recipe you can buy gives a point, and as few as it can; a recipe with no known source at all comes last. Under each recipe: where to learn it (trainers and their fee, the pattern on the AH, vendors and their price, the top recorded drop chances, quests), from the ForeverRecipes addon. A pattern that no one is selling on your realm now is priced at TSM's market value (or the region's) and marked "may have to wait". Crafts with a cooldown (Mooncloth, transmutes) are left out: one craft every few days. Training the next rank (Journeyman to go past 75, Expert past 150, Artisan past 225) is a row on the path where you need it, with its fee (a book or a quest for Cooking's and First Aid's higher ranks), the skill and character level it asks for, and who teaches it; those come from SkillUpForever's tables, taken from the WoW Classic database (not checked for Forever). SkillUpForever is optional: without it, the row only says where your skill stops, and the fee is not counted. A rank your addon shows you have${d.cap ? ` (your ${esc(d.profession)} can go up to ${d.cap} now)` : ''} is left out. ${d.deposits_measured ? `What a product brings back on the AH is after the deposits lost on listings that don't sell: a ${d.listing_hours}-hour listing's deposit (what your game said, Data health) times the listings before a sale that expire (TSM's sale rate).` : "AH deposits are not counted yet: the app hasn't measured them in your game (open the auction house once with Gold Ever After 1.6.12, then /reload)."} Buying many of an AH ingredient for the whole path: only the first few are at the lowest listing, so the shopping list counts the rest dearer, an estimate from TSM's lowest listing, how many listings there are and its average of the cheapest ones at the last scan (prices taken to rise in a straight line through the cheapest 15% of listings, each listing counted as one); each stretch carries its share. The path itself is chosen at the lowest listings. ${d.options} recipes considered.</div></details>
  </div>`;
}

// Alt planner (strategy item 7, 2026-12-07): which primary professions another character should take to add to what
// your characters already make, with the gold a week it adds and the cost to get there (altplanner.py)
const ALT_ROLE = {
  new: ['good', 'new crafts', "None of your other characters has this profession: its three best crafts that sell at full skill (the Professions table's \"At full skill\"), a day × 7"],
  first: ['good', 'its crafts', 'The first of your characters with this profession (the highest skill): its three best crafts that sell at full skill, a day × 7'],
  second: ['', 'second cooldown', 'Another of your characters has this profession, and its crafts sell into the same market, so this one adds only its crafts with a cooldown of a day or more (a cooldown belongs to the character), as far as the market takes more than the first one makes'],
  gather: ['good', 'gathering', 'Its best gathering spot backed by Forever data (the Gathering tab): gold an hour × the farming hours a week set above'],
  elsewhere: ['', 'already gathered', 'Another of your characters has this gathering profession: farm it there. A second gatherer of the same kind adds nothing new: the market for what it gathers is already yours'],
  classic: ['warn', 'Classic yields only', 'Its only gathering spots with numbers rest on WoW Classic yields, not confirmed for Forever: shown, never counted'],
  nothing: ['', 'no data', 'No gathering spot with enough data yet'],
};
const sentence = (t) => { t = String(t || ''); return t ? esc(t[0].toUpperCase() + t.slice(1)) + '.' : ''; };
// one profession on one character: what it adds a week, from what, and what getting there costs
function altPart(x, mine) {
  const [cls, label, tip] = ALT_ROLE[x.role === 'new' && mine ? 'first' : x.role] || ['', x.role, ''];
  const amount = x.role === 'classic'
    ? `<span class="pill" title="By WoW Classic yields, not confirmed for Forever: not counted in any total">${esc(moneyText(x.classic_weekly))} a week by Classic yields, not counted</span>`
    : x.counted_weekly ? `<span class="pill" title="You farm one route at a time: only the better gathering profession counts">${esc(moneyText(x.counted_weekly))} a week, not added</span>`
    : `<b>${money(x.weekly)}</b> a week`;
  const what = x.kind === 'gathering'
    ? (x.spot ? `Best spot: ${esc(x.spot.title)}, ${esc(moneyText(x.gph))} an hour${x.spot.classic ? ' <span class="flag warn" title="Some of what it gives comes from WoW Classic loot tables: not confirmed for Forever">Classic yields</span>' : ''}.` : '')
      + (x.classic_spot ? ` By WoW Classic yields: ${esc(x.classic_spot.title)}, ${esc(moneyText(x.classic_spot.gph))} an hour (${esc(moneyText(x.classic_weekly))} a week), not confirmed for Forever <span class="flag warn" title="Some of what it gives comes from WoW Classic loot tables, not confirmed for Forever: shown, never counted">Classic yields, not counted</span>.` : '')
    : x.crafts.length ? `${x.role === 'second' ? 'Again on this character' : 'Crafts'}: ${x.crafts.map((c) => `${linkName(c.title.replace(/^Craft /, ''), c.item_id, c.name, c.quality)} ${esc(moneyText(c.daily))} a day${c.every_hours ? ` <span class="pill" title="A cooldown: one craft every ${esc(cdEvery(c.every_hours))}; counted at its average a day">every ${esc(cdEvery(c.every_hours))}</span>` : ''}`).join(', ')}.` : '';
  const l = x.levelling || {};
  const tools = (x.tools || []).map((t) => t.cost !== null && t.cost !== undefined ? `a ${esc(t.name)} (${esc(moneyText(t.cost))})` : `a ${esc(t.name)} (no price known: not on the AH or at a vendor, so not in the cost)`).join(', ');
  const cost = x.kind === 'gathering' || !x.crafts.length ? ''
    : !l.planned ? `To get there: not planned (${esc(l.note || '')}).`
    : l.total === null || l.total === undefined ? `To get there: the levelling path stops at ${esc(l.stuck_at || l.reached)}, before the ${esc(x.skill_needed)} these crafts need: no recipe you can buy gives a point past it.`
    : `To get there: ${money(x.cost)}${l.total ? ` (levelling ${x.skill} → ${x.skill_needed}${l.to_find ? `, plus ${l.to_find} recipe${l.to_find === 1 ? '' : 's'} to find that only drop or come from quests` : ''})` : ` (your skill is enough)`}${tools ? `, plus ${tools}` : ''}.`;
  return `<div class="altpart"><b>${esc(x.profession)}</b>${mine ? ` ${x.skill}` : ''} <span class="flag ${cls}" title="${esc(tip)}">${esc(label)}</span> ${amount}
    <div class="hint">${sentence(x.note)} ${what} ${cost}</div></div>`;
}
// what this character gathers and which crafts it goes into (said, not added)
function altFeeds(o) {
  if (!(o.feeds || []).length) return '';
  const by = {};
  o.feeds.forEach((f) => (by[f.key] = by[f.key] || {f, mats: []}).mats.push(itemLink(f.item_id, f.material)));
  return `<div class="hint" title="Not added: what you gather counts at what it sells for, and a craft at its profit after buying its materials, so the two add up without counting anything twice">What it gathers goes into: ${Object.values(by).map(({f, mats}) => `${esc(f.craft.replace(/^Craft /, ''))} (${esc(f.profession)}: ${mats.join(', ')})${f.held_back ? ' <span class="flag warn" title="This craft is held back by how many of this material the AH sells a day at your share. Gathering it yourself could let you make more: not counted">held back by the AH</span>' : ''}`).join('; ')}.</div>`;
}
const altPayback = (o) => o.weekly <= 0 ? '<span class="pill">–</span>'
  : o.cost <= 0 ? '<span class="pill" title="Getting there costs no gold (or levelling earns some on the way)">at once</span>'
  : o.payback_weeks < 1 ? '<span title="What getting there costs, divided by what it adds a week">under a week</span>'
  : `<span title="What getting there costs, divided by what it adds a week">about ${num(o.payback_weeks, 0)} weeks</span>`;
async function altsPanel() {
  const hours = sessionStorage.getItem('altHours') || '';
  let d;
  try { d = await api(`/api/alts?hours=${encodeURIComponent(hours)}`); } catch (e) { return `<div class="panel"><h2>Alt planner</h2><div class="hint">Could not work it out: ${esc(e.message)}</div></div>`; }
  const slot = (c) => c.free <= 0 ? '<span class="hint">Both primary slots are taken.</span>'
    : (c.suggest || []).map((o, i) => `<div class="altpart"><b>${esc(o.professions.join(' + '))}</b>${i === 0 ? ' <span class="flag good" title="The most gold a week for this slot">best</span>' : ''}
      <div class="hint">${esc(o.summary)}</div>${altFeeds(o)}</div>`).join('') || '<span class="hint">Nothing to suggest.</span>';
  const chars = d.characters.map((c) => `<tr><td>${esc(c.name)}${c.me ? ' <span class="pill good" title="The character the app plans for">you</span>' : ''}<div class="hint">${c.level ? `level ${c.level}` : 'level not known'}</div></td>
    <td class="textcell">${c.parts.map((x) => altPart(x, true)).join('') || '<span class="hint">No primary profession yet.</span>'}</td>
    <td class="num">${money(c.weekly)}</td><td class="num">${money(c.cost)}</td>
    <td class="textcell">${c.free > 0 ? `<div class="hint">${c.free === 1 ? 'One free slot' : 'Two free slots'}: what to take</div>` : ''}${slot(c)}</td></tr>`).join('');
  const pairs = d.new_alt.map((o, i) => `<tr><td><b>${esc(o.professions.join(' + '))}</b>${i === 0 ? ' <span class="flag good" title="The most gold a week a new character can add">best</span>' : ''}</td>
    <td class="num">${money(o.weekly)}</td><td class="num">${money(o.cost)}</td><td class="num">${altPayback(o)}</td>
    <td class="textcell">${o.parts.map((x) => altPart(x, false)).join('')}${altFeeds(o)}</td></tr>`).join('');
  const who = d.covered.map((h) => `${esc(h.profession)} (${esc(h.name)}, ${h.skill})`).join(', ');
  const cs = d.classic_spots || [];
  const classic = cs.length ? `<div class="hint">⚠ ${esc(cs.map((g) => g.profession).join(' and '))}: the best ${cs.length === 1 ? 'spot rests' : 'spots rest'} on WoW Classic yields (${cs.map((g) => `${esc(g.profession)}: ${esc(g.title)}, ${esc(moneyText(g.gph))} an hour by them${g.forever ? `; backed by Forever data so far only ${esc(g.forever.title)}, ${esc(moneyText(g.forever.gph))} an hour` : ', none backed by Forever data yet'}`).join('; ')}). Not confirmed for Forever, so the planner never counts ${cs.length === 1 ? 'it' : 'them'}: it counts the Forever-backed spot where there is one. Reading their node pages on Wowhead Forever would change that.</div>` : '';
  return `<div class="panel" id="alts"><h2>Alt planner <small>which professions another character should take, so your characters make more together</small></h2>
    <div class="hint">Your characters${d.faction ? ` (${esc(d.faction)})` : ''} can mail each other and sell into one market: your share of each item's sales (Settings) is yours, not each character's. So a profession adds the most where none of them has it yet. Who has what: ${who || 'no primary professions found'}. None of them has: ${d.missing.length ? esc(d.missing.join(', ')) : 'every primary profession is covered'}.</div>
    <div class="controls"><label class="chk" title="How many hours a week you would farm on a character with a gathering profession, at most ${num(d.max_hours, 0)}: a spot's gold an hour assumes about an hour a day, and the market only takes so much of what you gather. Crafting is counted per day, whatever you set here.">farming hours a week on each character <input id="ah" type="number" min="0" max="${d.max_hours}" step="1" value="${num(d.hours, 1)}" style="width:4em"></label></div>
    ${classic}
    <h3>Your characters <small>what each profession adds a week at full skill, and a free slot's best pick</small></h3>
    <div class="tablewrap"><table class="alts"><colgroup><col class="c-who"><col class="c-parts"><col class="c-week"><col class="c-cost"><col class="c-slot"></colgroup><thead><tr><th title="Your characters on this faction, the one the app plans for first">Character</th><th title="Each primary profession: what it adds to your characters a week at full skill, from what, and what getting there costs">Professions</th><th class="num" title="All its professions together, a week, at full skill (crafting: profit a day × 7; gathering: gold an hour × your farming hours)">Adds a week</th><th class="num" title="Levelling its crafting professions from its skill to what the counted crafts need, plus the tools they need where they have a price; gathering levels as you gather">To get there</th><th title="A character with fewer than two primary professions: the profession that would add the most, given what your other characters have">Free slot</th></tr></thead><tbody>${chars}</tbody></table></div>
    <h3>A new character <small>the best two primary professions to start with</small></h3>
    ${pairs ? `<div class="tablewrap"><table class="alts alts-new"><colgroup><col class="c-who"><col class="c-week"><col class="c-cost"><col class="c-pay"><col class="c-parts"></colgroup><thead><tr><th title="The two primary professions, most gold a week first">Professions</th><th class="num" title="What the two add to your characters a week at full skill">Adds a week</th><th class="num" title="Levelling the crafting professions from skill 1 to what the counted crafts need, plus the tools they need where they have a price; gathering levels as you gather">To get there</th><th class="num" title="What getting there costs, divided by what it adds a week">Pays back in</th><th title="What each profession adds and why, and which crafts what it gathers goes into">Why</th></tr></thead><tbody>${pairs}</tbody></table></div>` : '<div class="empty">Nothing to suggest yet.</div>'}
    <details class="how"><summary>How this is worked out</summary><div>The planner looks at your characters on this faction (from the ForeverMoneyBridge addon and TSM), because they can mail each other and sell into one market. Your share of each item's sales (Settings, ${num(STATE.settings.market_share * 100, 0)}%) is yours however many characters craft it, so what a profession adds depends on who already has it. <b>New crafts</b>: a crafting profession none of your characters has adds its three best crafts that sell at full skill (one per shared cooldown), the same figure as the Professions table's "At full skill", as profit a day × 7. <b>Its crafts</b>: on your characters, the one with the highest skill in a profession counts its crafts that way. <b>Second cooldown</b>: a crafting profession another of your characters has adds nothing from its ordinary crafts, but a cooldown belongs to the character, so its crafts with a cooldown of ${num(d.daily_cooldown_hours, 0)} hours or more (Transmute: Arcanite, Mooncloth, the Salt Shaker) can be made again on the second one, as far as the market takes more than the first character makes (the first is taken to use each cooldown on its best craft). A shorter cooldown (an hour) is paced by your own time, not the cooldown, so a second character adds nothing there. <b>Gathering</b>: a gathering profession none of your characters has adds its best spot backed by Forever data (the Gathering tab's gold an hour, which counts what you gather at what it sells for, within the market's daily sales) × the farming hours a week set above. A spot resting on WoW Classic yields is shown, labelled, and never counted, also where it earns more than the Forever-backed spot that counts (Mining: so far only the amber in Teldrassil is backed by Forever data); a gathering profession another character has adds nothing new (farm it there). Two gathering professions on one character count once, the better one: you farm one route at a time. <b>What it gathers goes into</b> names the crafts of your characters that use what this character gathers (Forever data on what each gathering profession gives); it is said, not added, since the gathered material is already counted at what it sells for and the craft at its profit after buying it. Not counted: the gap between buying a material and selling it, which crafting your own saves, and a craft held back by its material's AH supply that gathering it could lift (marked "held back by the AH"). <b>To get there</b>: the levelling planner's net cost (below) from the character's skill (1 for a new one) to the skill the counted crafts need, taken from its path to 300, with what the character gathers itself, and what your characters gather at full skill, counted at what it sells for; disenchanting is left out (a WoW Classic table for most items), and its skill-up chances follow the WoW Classic rule, as on that panel. It assumes the character reaches the level each profession rank asks for. Tools the crafts need (a Philosopher's Stone, the Salt Shaker) are added at their price where it is known. Enchanting has no levelling path (enchantments make no item), and its enchantments and disenchanting are not counted. Gathering levels as you gather: no gold. <b>Pays back in</b>: the cost divided by what it adds a week. All at today's prices; your time to craft and to level is not counted. Secondary professions (Fishing, Cooking, First Aid) are open to every character and are not part of this.</div></details>
  </div>`;
}

// ---------- done for today (done.py): tick a suggestion, the next best takes its place ----------
const ROWS = {};
const TICK_KINDS = new Set(['craft', 'vendor_flip', 'routine', 'cooldown', 'big_flip', 'farm', 'cash_ah', 'cash_vendor',
  'cash_open', 'cash_mail', 'fishing_spot', 'skin_spot', 'herb_spot', 'mine_spot', 'mob_spot', 'object_spot']);
const tickButton = (key, kind, plan) => key && TICK_KINDS.has(kind)
  ? `<button class="tick" data-tick="${esc(key)}" ${plan ? `data-plan="${esc(JSON.stringify({title: plan.title, count: plan.count || plan.quantity || null, kind}))}"` : ''} title="Done for today: it leaves the plan and Top picks, and the next best takes its place">✓</button>` : '';
const doneNote = (o) => { const t = (o.detail || {}).done_today; return t && t.done < t.of ? `<div class="pill">done today: ${num(t.done, 0)} of ${num(t.of, 0)}; ${num(o.units_day, 1)} left</div>` : ''; };
function tickDialog(key, plan, at) {
  const o = ROWS[key];
  const title = (plan && plan.title) || (o && o.title) || key;
  const sells = o && ['craft', 'vendor_flip'].includes(o.kind);
  const rec = sells ? Math.max(1, Math.round(o.units_day || 1)) : (plan && plan.count) || 1;
  const box = document.createElement('div');
  box.className = 'modal';
  box.innerHTML = `<div class="modal-box"><h3>Done for today?</h3><div>${esc(title)}</div>
    ${sells ? `<p>Did you list all <b>${rec}</b> suggested for today, or fewer?</p>
      <div class="controls"><button class="btn" data-all>All ${rec}</button> <label class="chk">or <input type="number" min="0" max="${rec}" value="${Math.max(0, rec - 1)}" style="width:5em"> of ${rec}</label> <button class="btn" data-some>That many</button></div>`
      : `<p>Mark it done: it leaves the plan and Top picks until tomorrow, and the next best takes its place.</p><div class="controls"><button class="btn" data-all>Done</button></div>`}
    <div class="controls"><button class="btn" data-cancel>Cancel</button></div></div>`;
  document.body.appendChild(box);
  const close = () => box.remove();
  const send = async (done) => {
    close();
    await api('/api/done', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key, done, of: rec, title})});
    if (at) sparkle(at.left + at.width / 2, at.top + at.height / 2);
    toast(done >= rec ? `Done for today: ${title}. The next best takes its place.` : `Noted ${done} of ${rec}: ${rec - done} left for today.`);
  };
  box.querySelector('[data-all]').onclick = () => send(rec);
  const some = box.querySelector('[data-some]');
  if (some) some.onclick = () => send(Math.max(0, Math.min(rec, +box.querySelector('input').value || 0)));
  box.querySelector('[data-cancel]').onclick = close;
  box.onclick = (e) => { if (e.target === box) close(); };
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-tick]');
  if (b) { e.preventDefault(); e.stopPropagation(); tickDialog(b.dataset.tick, b.dataset.plan ? JSON.parse(b.dataset.plan) : null, b.getBoundingClientRect()); return; }
  const u = e.target.closest('[data-untick]');
  if (u) { e.preventDefault(); api('/api/done', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: u.dataset.untick, undo: true})}).then(() => toast('Back on the list.')); }
}, true);
function donePanel() {
  const d = Object.entries(STATE.done_today || {});
  if (!d.length) return '';
  return `<details class="how"><summary>Done today (${d.length})</summary><ul>${d.map(([k, t]) => `<li>${esc(t.title || k)}${t.done < t.of ? ` (${num(t.done, 0)} of ${num(t.of, 0)})` : ''} <button class="btn" data-untick="${esc(k)}">Undo</button></li>`).join('')}</ul><div class="hint">Ticks reset each day at ${num(STATE.day_starts || 4, 0)}:00.</div></details>`;
}

const VIEWS = {
  async top() {
    const t = STATE.top || {};
    const e = STATE.effective, who = STATE.detected.character;
    const noProfs = !Object.keys(e.professions || {}).length;
    const tsm = (STATE.freshness || []).find((f) => f.name === 'tsm');
    const stale = tsm && tsm.status !== 'ok' ? `<div class="panel" style="border-color:#e8c060">⚠ Prices may be out of date: ${esc(tsm.note)}. Check that the TSM desktop app is running; picks below use the last prices it downloaded.</div>` : '';
    const unknown = (!who || noProfs) ? `<div class="panel" style="border-color:#e8c060">⚠ ${!who ? "Your character isn't detected yet" : 'No professions are known for your character'}, so the profession picks below are empty or incomplete. In WoW: at the character screen click <b>AddOns</b>, tick <b>ForeverMoneyBridge</b> (and "Load out of date AddOns" if it says out of date), log in and type <b>/reload</b>. The app picks it up within seconds. Or type your professions in <b>Settings</b>.</div>` : '';
    return `${stale}${unknown}
      <div class="hint">${who ? `Playing <b>${esc(who)}</b> (detected)` : 'Using your manual settings'}: ${num(e.gold, 2)}g to invest, level ${e.level}, realm ${esc(e.realm)}. Everything updates when TSM syncs or you log out / /reload. Click any row for details.</div>
      ${planPanel(STATE.plan)}
      ${donePanel()}
      <details class="how"><summary>How to read this page</summary><div>Every list is <b>ranked</b>: 🥇🥈🥉 mark the best three, and the order weighs expected profit, how sure the numbers are, how well the item sells, what you would lose if it doesn't sell, and whether you can do it now. <b>Click any row</b> for the full numbers and "Why it's ranked here". The coloured <b>notes</b> explain warnings: hover one to read it. <b>Per day</b> assumes you sell a realistic share of what the whole region buys each day (Settings). <b>ROI</b> (return on investment) is the profit on one as a share of what it costs you up front: 50% means every 1g comes back as 1g 50s, so with little gold the highest ROI makes it work hardest (it doesn't say how fast something sells: look at "Sales a day" too). Prices follow your realm's lowest listing, except where nobody actually pays that.</div></details>
      <div class="panel"><h2>Daily routines <small>crafts and vendor flips you can do today: each sells about once a day or more, ranked by profit a day</small></h2>${oppTable(t.now || [])}
        <div class="hint">A recipe your character doesn't know yet (TSM's recipe list; marked "learn it first") is ranked by its profit a day minus its price spread over the first ${num(STATE.settings.learn_payback_days || 7, 0)} days (Settings): a 30g pattern that earns 3g 90s a day ranks as if it earned -38s a day.</div></div>
      <div class="panel"><h2>Occasional big flips <small>worth a lot per sale, but you'd sell less than one a day</small></h2>
        <div class="hint">These sell slowly: list one and expect to wait. Each shows the profit at the lowest listing and at what it actually sells for across the region, which is often less. Ranked by profit per sale and how sure the numbers are; a recipe you don't know yet pays its price out of the sales of its first ${num(STATE.settings.learn_payback_days || 7, 0)} days (at least one).</div>
        ${oppTable(t.slow || [], {cols: ['title', 'profit_unit'].concat(STATE.settings.sale_price_basis === 'lower' ? [] : ['profit_avg'], ['cost_unit', 'roi', 'every', 'sells', 'flags']), empty: 'No slow, valuable flips right now.'})}</div>
      <div class="panel"><h2>Fishing & farming spots <small>gold per hour: open water, and with the pools you come across</small></h2>${oppTable(withPools(t.hourly || []), {cols: ['title', 'profit_unit', 'gph', 'gph_pools', 'flags'], export: false, heads: {profit_unit: 'Per catch / each'}})}
        <div class="hint">${POOL_HINT}</div>
        <div class="hint">Only spots with enough Forever data appear here (Wowhead Forever counts; your own catch logs only if you turn that on in Settings). Fishing gold/hour is open water; pool loot is a bonus shown in the details. Catches per hour use ${num(STATE.settings.casts_per_hour || 240, 0)} casts/hour (Settings). All spots, including unconfirmed Classic ones, are on the Farming tab.</div></div>
      <div class="grid2">
        <div class="panel"><h2>Unlock by levelling a profession you have</h2>${oppTable(ifAffordable(t.level_up || []), {cols: ['title', 'profit_unit', 'daily', 'sells', 'cooldown', 'flags'], heads: {daily: 'Per day (with the gold)'}, empty: noProfs ? 'No professions known yet: see the note at the top.' : 'Nothing worth it a few skill points away right now.'})}</div>
        <div class="panel"><h2>Worth switching professions for <small>at least ${num(STATE.settings.switch_bonus, 1)}× your best</small></h2>${oppTable(ifAffordable(t.switch || []), {cols: ['title', 'profession', 'daily', 'sells', 'cooldown', 'flags'], heads: {daily: 'Per day (with the gold)'}, empty: 'No other profession beats yours by enough right now.'})}</div>
      </div>`;
  },
  async craft() {
    const profs = STATE.professions_available.filter((p) => !/Racial|Riding|Test|Swim|Lockpick|Compreh|Survival|Horseman|Piloting/.test(p));
    const sel = sessionStorage.getItem('craftProf') || '';
    const doable = sessionStorage.getItem('craftDoable') === '1';
    const sellsOnly = sessionStorage.getItem('sellsOnly') !== '0';
    const rows = await api(`/api/opps?kind=craft&profession=${encodeURIComponent(sel)}&doable=${doable ? 1 : ''}&hide=${sellsOnly ? 'hard_to_sell,no_sales_data' : ''}&limit=800`);
    return `<div class="panel"><h2>Crafting profit <small>ingredients bought at the cheapest of vendor / AH; product sold at the better of AH (after cut) / vendor</small></h2>
      <div class="controls"><select id="cp"><option value="">All professions</option>${[...new Set(profs)].map((p) => `<option ${p === sel ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select>
      <label class="chk"><input type="checkbox" id="cd" ${doable ? 'checked' : ''}> only what I can craft now</label>
      <label class="chk" title="Hides items that barely sell: under 1 a day in the whole region, under 1 in 10 listings selling, or over 10 days of sales already listed on your realm"><input type="checkbox" class="sells-only" ${sellsOnly ? 'checked' : ''}> hide items that barely sell</label></div>
      ${oppTable(rows, {cols: ['title', 'profession', 'profit_unit', 'cost_unit', 'roi', 'units_day', 'daily', 'good_day', 'own', 'effort', 'sells', 'cooldown', 'flags']})}</div>
      <div class="hint">How to level a profession cheaply, and what each profession would earn you: the Professions tab.</div>`;
  },
  async profs() {
    const d = await api('/api/professions');
    const val = (r, which) => {
      if (r.kind === 'gathering') {
        const g = which === 'now' ? r.gather.now : (r.gather.best || r.gather.full || r.gather.classic_full);
        if (!g) return '<span class="pill">–</span>';
        // at full skill by Classic yields, while Forever data backs only a spot that earns less: name that one too
        const fv = which !== 'now' && g.classic && r.gather.full;
        return `<span class="amt">${money(g.gph)}<span class="pill"> an hour</span></span><div class="hint">${esc(g.title)}${g.classic ? ' <span class="flag" title="Some of what a node gives comes from WoW Classic loot tables: not confirmed for Forever">Classic yields</span>' : ''}${fv ? `<br><span title="The best spot whose yields all come from Wowhead Forever counts earns less, often because Forever data so far covers only low-skill nodes">Backed by Forever data so far: ${esc(moneyText(fv.gph))} an hour (${esc(fv.title)})</span>` : ''}</div>`;
      }
      const c = which === 'now' ? r.craft.now : r.craft.full, total = which === 'now' ? r.craft.now_daily : r.craft.full_daily;
      if (!c.length) return '<span class="pill">–</span>';
      const every = (x) => x.every_hours ? ` <span class="pill" title="Its cooldown allows one craft every ${esc(cdEvery(x.every_hours))}: it earns on the day you craft it. Counted here at its average a day">every ${esc(cdEvery(x.every_hours))}</span>` : '';
      return `<span class="amt">${money(total)}<span class="pill"> a day</span></span><div class="hint">${c.map((x) => linkName(x.title.replace(/^Craft /, ''), x.item_id, x.name, x.quality) + every(x)).join(', ')}</div>`;
    };
    // at full skill the same as now (you are at or near 300): say so instead of repeating the numbers
    const sameAsNow = (r) => r.have && (r.kind === 'gathering'
      ? (r.gather.now && r.gather.best && r.gather.now.gph >= r.gather.best.gph)
      : (r.craft.now.length && r.craft.now_daily >= r.craft.full_daily));
    const full = (r) => sameAsNow(r) ? '<span class="pill" title="Your skill already reaches its best: more skill adds nothing">same as now</span>' : val(r, 'full');
    const cost = (r) => r.kind === 'gathering' ? '<span class="pill" title="A gathering profession rises as you gather: no gold">levels as you gather</span>'
      : r.levelling ? `${money(r.levelling.total)}<div class="hint">about ${num(r.levelling.crafts, 0)} crafts${r.levelling.stuck_at ? `; stops at ${r.levelling.stuck_at}` : ''}${(r.levelling.to_find || []).length ? `; plus ${r.levelling.to_find.length} recipes to find (they only drop or come from quests)` : ''}</div>` : '<span class="pill" title="Enchantments make no item, so they are not in the recipe tables">not planned</span>';
    const good = (r) => r.kind !== 'crafting' ? '<span class="pill">–</span>' : `${money(r.craft.good_day)}<span class="pill"> a day</span>`;
    const big = (r) => r.kind === 'crafting' && r.craft.big_sales.length ? `<div class="hint" title="Worth a lot each but selling less than once a day at your share, so the average day hides them">Big sales: ${r.craft.big_sales.map((b) => `${linkName(b.title.replace(/^Craft /, ''), b.item_id, b.name, b.quality)} ${esc(moneyText(b.profit_unit))}${b.days_per_sale ? ` (1 every ${b.days_per_sale} days)` : ''}`).join(', ')}</div>` : '';
    const BEST_TIP = "You have reached this profession's best: at your skill it already earns what it would at 300, so more skill adds nothing";
    const rows = d.rows.map((r, i) => `<tr${sameAsNow(r) ? ` class="yours" title="${esc(BEST_TIP)}"` : ''}><td>${esc(r.profession)}${r.have ? ` <span class="pill good" title="You have this profession">yours: ${r.skill}</span>` : ''}</td>
      <td class="num">${r.have ? val(r, 'now') : '<span class="pill">–</span>'}</td><td class="num">${full(r)}</td><td class="num">${good(r)}</td><td class="num">${cost(r)}</td><td>${esc(r.verdict)}${big(r)}</td></tr>`).join('');
    return `<div class="panel"><h2>Professions <small>what each primary profession earns you now and at full skill, and what getting there costs</small></h2>
      <div class="hint">${esc(d.note)} Yours: ${d.yours.length ? esc(d.yours.join(' and ')) : 'none detected'}.${d.rows.some(sameAsNow) ? ` <span class="yours-sample">Glowing gold border</span>: a profession of yours at its best, where more skill would add nothing.` : ''}</div>
      <div class="tablewrap"><table class="profs"><colgroup><col class="c-prof"><col class="c-now"><col class="c-full"><col class="c-good"><col class="c-cost"><col class="c-short"></colgroup><thead><tr><th title="Every profession, yours first">Profession</th><th class="num" title="With your skill today (only for professions you have)">Now</th><th class="num" title="Gathering: the best spot that only needs more skill. Crafting: the three best crafts at 300 that sell, with the gold for their ingredients">At full skill</th><th class="num" title="Optimistic: one sale today of each of its three best crafts at your realm's price, including ones that usually sell less than once a day">On a good day</th><th class="num" title="Crafting: the levelling planner's cost from your skill (or from 1) to 300; a minus means you would earn that much on the way">To get there</th><th title="A one-line verdict from the numbers on this row">In short</th></tr></thead><tbody>${rows}</tbody></table></div>
      <details class="how"><summary>How this is worked out</summary><div>Gathering professions: the best gathering spot by gold an hour, from the Gathering tab (Forever data first; a spot partly resting on WoW Classic loot tables is marked "Classic yields"). Node spots do not check your level: a high zone (Winterspring, Eastern Plaguelands, Felwood) needs a high level to farm safely. Crafting professions: the profit a day of the three best crafts that sell, from the Crafting tab, and the levelling planner below for the cost from your skill (or from skill 1 for one you don't have) to 300. One hour of farming a day is about its gold an hour a day, so the two kinds can be compared. Switching a profession means dropping one of yours and its skill: compare its "Now" with the new one's numbers and cost.</div></details></div>
      ${await altsPanel()}
      ${await levellingPanel()}
      ${await recipesPanel()}`;
  },
  async flips() {
    const sellsOnly = sessionStorage.getItem('sellsOnly') !== '0', hide = sellsOnly ? '&hide=hard_to_sell,no_sales_data' : '';
    const [vf, sn] = await Promise.all([api('/api/opps?kind=vendor_flip' + hide), api('/api/sniper')]);
    return `<div class="controls"><label class="chk"><input type="checkbox" class="sells-only" ${sellsOnly ? 'checked' : ''}> hide items that barely sell</label></div><div class="panel"><h2>Buy from a vendor, sell on the AH</h2><div class="hint">Vendors are checked against Questie's Forever database and filtered to your faction. Limited-stock vendors restock over time.</div>${oppTable(vf)}</div>
      <div class="panel"><h2>Worth adding to your TSM Sniper <small>items our price snapshots often caught listed far below what they sell for</small></h2>
        <div class="hint">Snipes happen in game, within seconds: TSM's Sniper scans the auction house live, while this app's data is up to an hour old, so it doesn't suggest single cheap listings. What it can tell from ${sn.scans} snapshots is which items are worth watching for, and at what price. Add them to a TSM group with a Sniper operation at the price shown (or copy the list below and import it into a group).</div>
        ${sn.rows.length ? `<table><thead><tr><th>Item</th><th title="Resell on the AH, or sell to a vendor">Then</th><th class="num" title="Buy at this price or less. Resale: 60% of the lower of its realm listing average and its usual sale price, about 35% profit after the AH cut. Vendor: what a vendor pays.">Snipe at</th><th class="num" title="Profit on one catch at its usual price, after the AH cut (vendor: depends on the listing). Below it the ROI (return on investment) at the snipe price: the profit as a share of what you pay; a cheaper catch gives more">Profit each</th><th class="num" title="Share of our snapshots that had it this cheap">How often</th></tr></thead><tbody>${sn.rows.map((r) => `<tr class="row" data-item="${r.item_id}"><td>${itemLink(r.item_id, r.name)}<div class="hint">${esc(r.why)}</div></td><td>${esc(r.how)}</td><td class="num">${money(r.snipe_at)}</td><td class="num">${r.gain ? money(r.gain) : '<span class="pill">varies</span>'}${r.roi !== null && r.roi !== undefined ? `<div class="pill" title="${esc(`Return on investment at the snipe price: ${moneyText(r.gain)} profit on ${moneyText(r.snipe_at)}, so ${roiMeans(r.roi)}; more if you catch it for less`)}">ROI ${roiText(r.roi)}+</div>` : ''}</td><td class="num">${num(r.share * 100, 0)}%<div class="pill">${r.times} of ${r.snapshots}</div></td></tr>`).join('')}</tbody></table>
        <details class="how"><summary>Item list for a TSM group (copy, then import into a group in TSM)</summary><textarea readonly style="width:100%;height:60px">${esc(sn.tsm_items)}</textarea></details>` : '<div class="hint">Not enough snapshots yet: the app records prices each time TSM updates while it runs.</div>'}</div>`;
  },
  async niches() {
    const d = await api('/api/niches');
    const rows = d.rows.map((r, i) => `<tr class="row" data-item="${r.item_id}">${rankCell(i + 1)}<td>${itemLink(r.item_id, r.name)}${r.thin_supply ? ' <span class="flag good" title="Often sold out in our own price snapshots while it keeps selling: few people supply it">thin supply</span>' : ''}<div class="hint">${esc(r.why)}</div></td>
      <td>${esc(r.how.kind)}: ${esc(r.how.title)}${r.how.doable ? '' : ` <span class="pill">(${esc(r.how.needs || 'not yet')})</span>`}</td>
      <td class="num">${money(r.how.profit_unit)}${r.how.roi !== null && r.how.roi !== undefined ? `<div class="pill" title="${esc(`Return on investment: the profit on one, after the AH cut, on what one costs up front: ${roiMeans(r.how.roi)}`)}">ROI ${roiText(r.how.roi)}</div>` : ''}</td><td class="num">${num(r.sold_per_day, 1)}</td><td class="num">${money(r.profit_day)}</td></tr>`).join('');
    return `<div class="panel"><h2>Niches <small>steady demand, low supply: items that sell every day, few are listed, and you can supply them</small></h2>
      <div class="hint">From ${d.scans} price snapshots of our own${d.scans < d.solid_scans ? ` (about a week, ${d.solid_scans}, is needed before "sold out" means much: until then it only ranks a niche higher)` : ''}. What you can do now comes first.</div>
      ${d.rows.length ? `<table><thead><tr><th>#</th><th title="The item, and the numbers that make it a niche: it sells every day, few are listed, and its price holds">Item and why it qualifies</th><th title="The app's best row that supplies it: a craft, a flip or a farming spot">How you'd supply it</th><th class="num" title="Profit on one, from the Crafting, Flips or Gathering row; below it the ROI (return on investment): that profit as a share of what one costs up front, for a craft or a flip (gathering costs time, not gold)">Profit each</th><th class="num" title="Your share of the region's sales a day: how many you could sell without flooding it">Sells a day (you)</th><th class="num" title="The supplying row's own profit a day, the same as on its Crafting, Flips or Gathering row">Profit a day</th></tr></thead><tbody>${rows}</tbody></table>` : '<div class="hint">No niche right now.</div>'}
      <details class="how"><summary>How this is worked out</summary><div>An item counts when your share (${num(STATE.settings.market_share * 100, 0)}%) of the region's daily sales is at least one, at least half of its listings sell, your realm lists at most 10 and less than a day of the region's sales, the lowest listing is at least 90% of its usual sale price (or nothing is listed), and you can make or get it at a profit (a craft, a vendor that sells it, or something you gather). "Sold out" is how often our own snapshots saw nothing listed while it kept selling. Limits: TSM's counts come from TSM users only and are region-wide; TSM has no seller counts; a niche closes once others notice it.</div></details></div>`;
  },
  async gather() {
    const profs = (STATE.effective || {}).professions || {};
    const has = (p) => p && profs[p] !== undefined;
    const sel = sessionStorage.getItem('gatherSel') || (GATHER.find((g) => has(g.prof)) || GATHER[0]).k;
    const g = GATHER.find((x) => x.k === sel) || GATHER[0];
    const pills = GATHER.map((x) => `<button class="gpill ${x.k === sel ? 'active' : ''}" data-gsel="${x.k}" title="${esc(x.what)}"><span class="gicon">${x.icon}</span><span>${x.label}<small>${x.type}</small></span>${has(x.prof) ? `<span class="gskill" title="your skill">${profs[x.prof]}</span>` : ''}</button>`).join('');
    const intro = `<div class="panel"><h2>Gathering <small>where your time earns the most, per hour</small></h2>
      <div class="hint">You can learn <b>two primary professions</b>: gathering ones (Herbalism, Mining, Skinning) or crafting ones (Alchemy, Blacksmithing, Enchanting, Engineering, Leatherworking, Tailoring). The <b>secondary professions</b> (Fishing, Cooking, First Aid) are open to everyone on top of those. Pick an activity; a number on the button is your skill.</div>
      <div class="gpills">${pills}</div></div>`;
    // every gathering view values loot the same way: crafted worth only for what a recipe can use a day (2026-11-15)
    const CRAFT_CAP = ` One hour of farming a day is assumed, and the market only takes so many: an item worth more crafted than sold counts at its crafted worth only for as many as its recipe can use a day (the recipe's cooldown, or what the product's market takes at your share); on the AH, only as many as your share (${num(STATE.settings.market_share * 100, 0)}%) of the region's daily sales; the rest of an hour's loot at the next best price, usually what a vendor pays. An hour of Gusting Vortex gives about 48 Breaths of Wind, while your share of its sales is about 10 a day. An AH sale counts after the cut${STATE.deposits && STATE.deposits.measured ? ' and the deposits lost on listings that don\'t sell (your game\'s deposit, TSM\'s sale rate); where that leaves less than a vendor pays, the vendor\'s price counts' : ' (AH deposits are not counted yet: not measured in your game, see Data health)'}. A lowest listing three or more times what the item actually sells for across the region (a wall of wishful prices) counts at the sale price.`;
    const how = (text) => `<details class="how"><summary>How this is worked out</summary><div>${text}${CRAFT_CAP}</div></details>`;
    const measured = async (act) => (await api('/api/opps?kind=farm_zone&limit=200')).filter((o) => (o.detail || {}).activity === act);
    const doable = sessionStorage.getItem('gatherDoable') === '1';
    const onlyDoable = (rows) => doable ? rows.filter((o) => o.doable) : rows;
    const doableBox = `<label class="chk"><input type="checkbox" id="gd" ${doable ? 'checked' : ''}> only what I can do now</label>`;
    const measuredPanel = (rows, what) => rows.length ? `<div class="panel"><h2>Measured by your addon <small>real time and loot from ForeverMoneyBridge: the most reliable numbers here</small></h2>${oppTable(rows, {cols: ['title', 'profit_unit', 'gph', 'flags'], export: false, heads: {profit_unit: `Per ${what}`}})}</div>` : '';
    let body = '';
    if (sel === 'fishing') {
      const zones = await api('/api/opps?kind=fishing_spot&limit=600');
      const fishConfirmed = sessionStorage.getItem('fishConfirmed') === '1';
      const isClassic = (o) => o.flags.includes('classic_unconfirmed') ? 1 : 0;
      const fz = onlyDoable(zones).filter((o) => !fishConfirmed || !isClassic(o))
        .sort((a, b) => (isClassic(a) - isClassic(b)) || ((b.score || 0) - (a.score || 0)));   // Forever data first, then rank
      body = `<div class="panel"><h2>Fishing spots <small>Forever data first; Classic tables only where there is none yet</small></h2>
        ${how('"Fish in …" rows are Forever data: Wowhead Forever catch counts and your own logs. "Classic table: …" rows are WoW Classic 1.12 tables (cMaNGOS): <b>not Forever data</b>, often different in Forever (Data health shows how much), never in Top picks. Gold/hour = worth per catch × catches per hour (your measured pace, else the casts/hour setting). Pools are a bonus column, since you have to find them first.')}
        <div class="controls">${doableBox}<label class="chk"><input type="checkbox" id="fc" ${fishConfirmed ? 'checked' : ''}> hide Classic tables</label></div>
        ${oppTable(withPools(fz), {cols: ['title', 'profit_unit', 'gph', 'gph_pools', 'flags'], export: false, heads: {profit_unit: 'Per catch'}})}
        <div class="hint">${POOL_HINT}</div></div>`;
    } else if (sel === 'skinning') {
      const [m, spots] = await Promise.all([measured('skinning'), api('/api/opps?kind=skin_spot&limit=200')]);
      body = measuredPanel(m, 'skin') + `<div class="panel"><h2>Skinning spots <small>Wowhead Forever skinning counts</small></h2>
        ${how(`Per zone: the mobs you can skin (Classic skill rule: level × 5 above level 20) and kill (up to 3 levels above you), weighted by how often each was skinned in Forever. Gold/hour = value per skin × skins per hour (${num(STATE.settings.kills_per_hour || 60, 0)} from Settings until your addon has 10+ minutes of skinning). Only leathers and Light/Medium Hide were read from Wowhead so far, so values are a floor.`)}
        <div class="controls">${doableBox}</div>${oppTable(onlyDoable(spots), {cols: ['title', 'profit_unit', 'gph', 'flags'], export: false, heads: {profit_unit: 'Per skin'}, empty: 'No skinning data yet.'})}</div>`;
    } else if (sel === 'herbalism' || sel === 'mining') {
      const kind = sel === 'herbalism' ? 'herb_spot' : 'mine_spot';
      const [m, spots] = await Promise.all([measured(sel), api(`/api/opps?kind=${kind}&limit=200`)]);
      body = measuredPanel(m, 'node') + `<div class="panel"><h2>${g.label} spots <small>where the nodes are (Forever) and what a node gives (Classic, until measured)</small></h2>
        ${how(`Node locations come from QuestieDB's Forever data. What one node gives comes from <b>Wowhead Forever</b> pages read by hand where they are read (an ore's or herb's "Mined from" / "Gathered from" counts, or the node's own page; for each item, whichever page counts more gathers of the node), and from the <b>WoW Classic</b> loot tables (cMaNGOS) for the rest; a spot with any Classic part is labelled and kept out of Top picks. How many times a vein can be gathered comes from the Classic tables. Black Lotus is listed but left out of the per-node average: it has many spawn points but few active at once. Gold/hour = value per node × nodes per hour (${num(STATE.settings[sel === 'herbalism' ? 'herb_nodes_per_hour' : 'ore_nodes_per_hour'] || 40, 0)} from Settings until measured). Skill per node uses the Classic table.`)}
        <div class="controls">${doableBox}</div>${oppTable(onlyDoable(spots), {cols: ['title', 'profit_unit', 'gph', 'flags'], export: false, heads: {profit_unit: 'Per node'}, empty: 'No node data yet.'})}</div>`;
    } else if (sel === 'mobs') {
      const [m, mobs] = await Promise.all([measured('mobs'), api('/api/opps?kind=mob_spot&limit=300')]);
      body = `<div class="panel"><h2>Mob farming <small>Wowhead Forever drop counts</small></h2>
        ${how(`One row per mob. Value per kill = for each drop, how often it dropped in Forever (Wowhead's "Dropped by" counts: drops / times looted) × its average stack × what it is worth to you, plus a skin if you can skin it (Classic skill rule: level × 5 above level 20). Where the mob's own Wowhead Forever page was read, every item it dropped counts (gray items and gear too) and its coins (the page's "Worth"); elsewhere only drops whose item pages are read count (materials first), so coins, gray items and gear are missing and the value is a floor ("only some drops counted"). The pages are read on different days, so where an item's page counts more kills of the mob than the mob's own page, that drop's rate comes from the item's page (marked "item page" in the row's details). Gold/hour = value per kill × kills per hour: ${num(STATE.settings.kills_per_hour || 60, 0)} from Settings for a typical mob of your level, scaled by the mob's health (a mob with more health dies more slowly, one with less faster, from half to 1.5 times as many): its health from its Wowhead Forever page where read, else the typical health at its level (WoW Classic rule). Mobs up to 3 levels above you count as doable. Elites, bosses, dungeon mobs and mobs looted fewer than 50 times stay out of Top picks. <b>Steady and rare drops:</b> a drop you get less than once an hour on average (a recipe or an epic in hundreds of kills) is a rare drop; the rest (Essence of Water at about 1 in 7 kills, cloth, hides) is steady. The table is ranked by the steady gold an hour, because an hour can easily bring none of the rare drops; "All drops / hour" adds them at their average. Quest-type items that don't bind (Vulture Gizzard, Basilisk Brain, Encrypted Twilight Text) sell on the AH like any other item and count. <b>Pick Pocket:</b> when you play a rogue, one pick before each kill is counted (Wowhead Forever's pickpocket counts: junkboxes at what they hold, other items; the kill pace stays the same); the coins a pick gives are not on any page the app reads, so they are not counted. Other classes see it in a row's details, not counted. <b>Few spawn points:</b> a mob counts no more kills an hour than its spawn points in the zone allow (QuestieDB's Forever points x 60 / its respawn minutes, from WoW Classic's database since no Forever source has them; a mob new in Forever takes the typical 5 minutes): a named mob with one spawn point or an event mob that comes back once a day is not a farm, however much it drops ("few spawn points"). <b>Busy farms:</b> where many players farm a mob, you won't get every one. How busy a mob is comes from Wowhead Forever's counts: the loots it recorded per spawn point a day since Forever opened. Up to 1.25 times what is typical for mobs within 10 levels of it, every spawn counts as yours (the counts aren't more precise than that); above it you get 1.25 × typical ÷ its own (2.5 times the typical traffic leaves you half, never under a tenth), and your kills an hour go down by that share, since looking for the rest kills nothing (marked "busy farm" from a fifth less). Wowhead counts only the players who share their data with it, so this compares mobs and is a guess; Settings, Busy farms, turns it off.`)}
        ${mobTarget(onlyDoable(mobs))}<div class="controls">${doableBox}</div>${oppTable(onlyDoable(mobs), {cols: ['title', 'profit_unit', 'steady', 'gph', 'flags'], export: false, heads: {profit_unit: 'Per kill', gph: 'All drops / hour'}, headTips: {gph: 'Gold an hour from every drop, rare ones too, at their average: what many hours of it average out to. One hour can bring less (or much more) when rare drops are part of it.'}, empty: 'No Wowhead Forever drop counts read yet.'})}</div>`
        + (m.length ? `<div class="panel"><h2>Your loot log <small>what ForeverMoneyBridge saw you loot: a log, never a rate</small></h2>${oppTable(m, {cols: ['title', 'profit_unit', 'flags'], export: false})}</div>` : '');
    } else if (sel === 'areas') {
      const rows = await api('/api/opps?kind=farm_area&limit=400');
      body = `<div class="panel"><h2>Farm areas <small>where several mobs worth killing spawn close together</small></h2>
        ${how(`One row per area: a circle of ${num((rows[0] && rows[0].detail.radius) || 8, 0)} map units (the map runs 0 to 100 across a zone: about 300 yards in Eastern Plaguelands) around a spot where mobs with a Mob farming row spawn close together, at most 3 a zone that don't overlap. Where they spawn comes from QuestieDB's Forever spawn points; the row's title gives the centre as map coordinates, for a waypoint. <b>Kills an hour:</b> you kill what is in front of you, so kills are shared between the mobs in proportion to their spawn points in the circle. Each kill takes as long as on the mob's own row (${num(STATE.settings.kills_per_hour || 60, 0)} an hour from Settings for a typical mob of your level, scaled by its health), and no mob gives more kills than its spawn points come back for: points × 60 / its respawn minutes, from WoW Classic's database, since no Forever source has respawn times (a guide). The time a mob like that can't fill goes to the others; when every mob is at its limit, the rest of the hour is waiting ("waiting for respawns"). Travel inside the circle is not counted. <b>Worth:</b> each mob's value per kill from its Mob farming row (its Wowhead Forever drops, coins where its own page is read, a skin you can take, a pick before each kill when you play a rogue) × its kills. Ranked by the steady gold an hour (drops you get at least once an hour), like Mob farming. <b>Busy farms:</b> a mob others farm too (a guess from Wowhead Forever's counts, as on Mob farming) counts as fewer spawn points, its share of them: you get fewer of it, and the mobs beside it fill the time ("Yours" in an area's details). <b>Beside it, not counted:</b> chests (they appear at a few of their spawn points at a time, so how many you find in an hour is not known), herb and ore nodes, and the other hostile mobs there that have no Forever drop data yet: you may have to kill some of those too. A single Mob farming row counts one mob across its whole zone; an area counts what really spawns in one place, so it is usually the more honest number. Farm areas are new: they are not in Top picks or the plan yet.`)}
        <div class="controls">${doableBox}</div>${oppTable(onlyDoable(rows), {cols: ['title', 'profit_unit', 'steady', 'gph', 'flags'], export: false, heads: {profit_unit: 'Per kill', gph: 'All drops / hour'}, headTips: {profit_unit: 'What a kill is worth on average here: the gold an hour over the kills an hour, all mobs together', gph: 'Gold an hour from every drop, rare ones too, at their average: what many hours of it average out to.'}, empty: 'No farm areas: they need Mob farming rows and QuestieDB spawn points.'})}</div>`;
    } else if (sel === 'objects') {
      const rows = await api('/api/opps?kind=object_spot&limit=300');
      const hourly = (o) => o.gph !== null && o.gph !== undefined;
      const fixed = onlyDoable(rows.filter(hourly));
      const once = onlyDoable(rows.filter((o) => !hourly(o))).sort((a, b) => b.profit_unit - a.profit_unit);
      const perOpen = 'What one opening gives on average: for each item, how often it came out of this object in Forever (Wowhead\'s "Contained in" counts: openings that gave it / all openings Wowhead counted) x the average stack x what one is worth to you. Click a row for each item.';
      body = `<div class="panel"><h2>Objects at fixed spots <small>traps, clams and the like: Wowhead Forever counts of what one opening gives</small></h2>
        ${how(`One row per kind of object you open that is not a herb, an ore vein or a fishing pool. What one opening gives comes from <b>Wowhead Forever</b> pages read by hand: an item's "Contained in" tab counts how many of the object's openings gave it (the Shellfish Trap in Desolace: 1,251 of 1,484 openings gave 1 or 2 Shellfish), or the object's own page where it is read (then every item it gives counts). Where it is read only from item pages, only those items count (materials first), so an opening is worth at least that ("only some contents counted"). Where the objects are: QuestieDB's Forever spawn points, plus the zones Wowhead names. Gold/hour = value per opening x openings an hour: ${num(STATE.settings.objects_per_hour || 30, 0)} from Settings, a guess, because how fast these objects come back in Forever is not known; your own time is never used. A zone whose mobs are more than 3 levels above you is marked, as for nodes. Objects opened fewer than 50 times in Wowhead's counts (a small sample) stay out of Top picks.`)}
        <div class="controls">${doableBox}</div>${oppTable(fixed, {cols: ['title', 'profit_unit', 'gph', 'flags'], export: false, heads: {profit_unit: 'Per opening'}, headTips: {profit_unit: perOpen, gph: 'Gold an hour: the value per opening x how many you open in an hour (Settings, "Objects opened per hour"). Never your own logged time.'}, empty: 'No Wowhead Forever counts read yet for objects at fixed spots.'})}</div>
        <div class="panel"><h2>Chests and dungeon objects <small>worth per opening, for when you come across one</small></h2>
        <div class="hint">A chest appears at a few of its many spawn points at a time, so there is no pace to farm it by, and a dungeon object comes once a run: these rows show what one opening gives, not gold an hour, and never reach Top picks. The game has several kinds of chest under one name (several Solid Chests, each with its own zones and loot): Wowhead counts each kind apart, so each has its own row with the zones it is found in. Some chests are locked (Lockpicking or a key); the app does not know which yet.</div>
        ${oppTable(once, {cols: ['title', 'profit_unit', 'flags'], export: false, heads: {profit_unit: 'Per opening'}, headTips: {profit_unit: perOpen + ' The market limit counts one opening\'s loot.'}, empty: 'No Wowhead Forever counts read yet for chests or dungeon objects.'})}</div>`;
    } else {
      const rows = await api('/api/opps?kind=gather&limit=600');
      body = `<div class="panel"><h2>What farmed materials are worth <small>per unit: best of selling on AH, to a vendor, or crafting it</small></h2>
        ${how('Each material is valued at the best of: the AH (lowest listing after the cut, or what it actually sells for if listings are far above sales), a vendor, or a recipe you can make with it. Set how many you gather per hour in an item\'s details to get gold/hour.')}
        ${oppTable(rows, {cols: ['title', 'profession', 'profit_unit', 'units_day', 'gph', 'flags']})}</div>`;
    }
    return intro + body;
  },
  async bags() {
    const inv = await api('/api/inventory');
    if (!inv.length) return '<div class="panel empty">No bag data yet. Syndicator saves it when you log out or /reload.</div>';
    return inv.map((c) => `<div class="panel"><h2>${esc(c.character)} <small>bags + bank worth ${money(c.total)}</small></h2>
      <div class="tablewrap"><table><thead><tr><th class="rk">#</th><th>Item</th><th class="num" title="How many this character has">Count</th><th title="The best use for it: sell on the AH, sell to a vendor, open it, or craft with it">Best thing to do</th><th class="num" title="What one brings that way, after the AH's cut where it sells on the AH">Each</th><th class="num" title="Count x each">Total</th><th title="Warnings and facts about it: hover one">Notes</th></tr></thead><tbody>
      ${c.items.map((i, n) => `<tr class="row" data-item="${i.item_id}">${rankCell(n + 1)}<td>${itemLink(i.item_id, i.name, i.quality)}</td><td class="num">${i.count}</td><td>${esc(i.action)}</td><td class="num">${money(i.unit_value)}</td><td class="num">${money(i.total)}</td><td>${flagHtml(i.flags)}</td></tr>`).join('')}
      </tbody></table></div></div>`).join('');
  },
  async invest() {
    const d = await api('/api/investments');
    const p = d.progression || {tiers: []};
    const tiers = p.tiers.map((t) => `<div class="tier"><div>${itemLink(t.id, t.name, 1)} <span class="pill">levels ${esc(t.levels)}</span></div>
      <div class="bar"><span style="width:${(t.share * 100).toFixed(1)}%"></span></div><div class="num">${chg(t.share, 1, false)}</div>
      <div class="num pill">${num(t.sold_per_day, 0)}/day${t.share_then !== null && t.share_then !== undefined ? ` · was ${(t.share_then * 100).toFixed(1)}%` : ''}</div></div>`).join('');
    const risk = {low: 'good', medium: 'warn', high: 'bad'};
    const rows = d.items.map((r, i) => {
      const t = r.trend || {};
      const span = t.scans ? `${t.scans} snapshots, ${new Date(t.from_ts * 1000).toLocaleString()} to ${new Date(t.to_ts * 1000).toLocaleString()}` : 'not enough snapshots yet';
      return `<tr class="row" data-item="${r.item_id}">${rankCell(i + 1)}<td>${itemLink(r.item_id, r.name, r.quality)} <span class="pill">${esc(r.category)}</span>
        <div class="thesis">${esc(r.thesis)}</div><div class="pill">When: ${esc(r.horizon)} · Risk: ${esc(r.risk_note)}</div>
        ${r.used_in_count ? `<div class="pill" title="${esc(r.used_in.join(', '))}">Used in ${r.used_in_count} Forever recipes</div>` : ''}</td>
        <td class="num">${money(r.buy)}<div class="pill">${num(r.listings, 0)} listed</div></td>
        <td class="num" title="Lowest listing compared with TSM's 14-day realm market value">${chg(r.vs_market)}<div class="pill">avg ${money(r.market)}</div></td>
        <td class="num" title="Buy price now compared with TSM's long-term realm average: below it is cheaper than usual">${chg(r.vs_long_term)}<div class="pill">avg ${money(r.long_term)}</div></td>
        <td class="num" title="${esc(span)}">${chg(t.change)}</td>
        <td class="num">${chg(t.change_7d)}</td>
        <td class="num">${num(r.sold_per_day, 0)}<div class="pill">${r.sale_rate !== null && r.sale_rate !== undefined ? (r.sale_rate * 100).toFixed(0) + '% sell' : ''}</div>${demandPill(r.demand, r.phase)}</td>
        <td class="num" title="What you'd lose if the price fell to what a vendor pays">${chg(r.downside)}<div class="pill">vendor ${money(r.vendor_sell)}</div></td>
        <td><span class="flag ${risk[r.risk] || ''}">${esc(r.risk)} risk</span>${flagHtml(r.flags)}</td>
        <td><button class="btn" data-watch="${r.item_id}">${r.watching ? 'Watching' : 'Watch'}</button></td></tr>`;
    }).join('');
    const dropped = d.dropped.length ? `<div class="hint">Left out because the item id no longer matches its name: ${d.dropped.map((x) => `${x.id} (expected ${esc(x.expected)}, found ${esc(x.found || 'nothing')})`).join(', ')}</div>` : '';
    return `<div class="panel banner"><b>Speculation, not advice.</b> The ideas below come from how these items went in WoW Classic and from how players progress, not from Forever data, and nothing here promises a return. The prices, trends, sales and recipes shown are Forever data (TSM, this app's own price history, Forever's recipe table). Buying to resell must beat the ${num(STATE.settings.ah_cut * 100, 0)}% AH cut: the price has to rise ${(d.break_even * 100).toFixed(1)}% just to break even, before deposits.</div>
      ${serverPanel(d.server)}
      <div class="panel"><h2>How far the server has levelled <small>each cloth tier's share of the region's cloth sales per day</small></h2>${tiers}
      <div class="hint">More Runecloth traded means more players near level 60, when raid and endgame demand starts. A rough sign only: sales mix supply and demand. ${p.then_ts ? `"was" = at the first price snapshot, ${new Date(p.then_ts * 1000).toLocaleDateString()}.` : 'A comparison over time appears after a day of price history.'}</div></div>
      <div class="panel"><h2>Candidates <small>list checked ${esc(d.checked || '?')} · price history since ${d.history_from ? new Date(d.history_from * 1000).toLocaleString() : 'none yet'}</small></h2>
      <div class="tablewrap"><table><thead><tr><th class="rk" title="Ranked by how cheap it is vs its long-term average x how well it sells x risk">#</th><th title="The item and why it might rise: from WoW Classic history and how players progress, so speculation, not Forever data">Item and idea</th><th class="num" title="What one costs now: your realm's lowest listing (its average when none are listed), and how many are listed">Buy now</th><th class="num" title="Lowest listing compared with TSM's 14-day realm market value: below it is cheaper than lately">vs 14-day avg</th><th class="num" title="Buy price now compared with TSM's long-term realm average: below it is cheaper than usual">vs long-term avg</th><th class="num" title="How the lowest listing changed over all of this app's price snapshots">Trend</th><th class="num" title="How the lowest listing changed over the last 7 days of snapshots">7 days</th><th class="num" title="How many sell a day across the region (TSM), and the share of listings that sell. Below: the demand trend, whether it sells more or less than a few weeks ago against the typical item (Market tab, Demand trends); hover it for the weeks and the likely reason">Sold/day (region)</th><th class="num" title="What you'd lose if the price fell to what a vendor pays">Worst case</th><th title="How risky the idea is (from the curated list), and warnings">Risk</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="hint">Trend: our own price snapshots (lowest listing); with a day or more of history each end is a 12-hour median, so one odd listing can't swing it. 7 days appears after a week. Worst case: what you'd lose if the price fell to what a vendor pays. Click a row for the item's details and price chart; Watch alerts you on big price moves.</div>${dropped}</div>`;
  },
  async market() {
    const id = +(sessionStorage.getItem('marketItem') || 0);
    let d = null;
    if (id) { try { d = await api('/api/market?id=' + id); } catch (e) { sessionStorage.removeItem('marketItem'); } }
    return `<div class="panel"><h2>Market <small>search any item: price history, trend and market signals</small></h2>
      <div class="ac"><input id="mq" placeholder="Type an item name…" autocomplete="off" spellcheck="false" value="${d ? esc(d.name) : ''}"><div id="ac-list" class="ac-list hidden"></div></div></div>
      ${d ? marketBody(d) : '<div class="empty">Start typing an item name, then pick it from the list (arrow keys and Enter work too).</div>'}
      ${await demandPanel()}
      ${await marketsPanel()}`;
  },
  async search() {
    const q = sessionStorage.getItem('search') || '';
    const rows = q ? await api('/api/search?q=' + encodeURIComponent(q)) : [];
    return `<div class="panel"><h2>Every item in the game</h2><div class="controls"><input id="sq" placeholder="Item name or id…" value="${esc(q)}" style="width:320px"><button class="btn primary" id="sb">Search</button></div>
      ${rows.length ? `<div class="tablewrap"><table><thead><tr><th class="rk">#</th><th>Item</th><th>Type</th><th class="num">Lowest</th><th class="num">Market</th><th class="num">Listings</th><th class="num">Sold/day (region)</th><th class="num">Vendor pays</th></tr></thead><tbody>
      ${rows.map((r, n) => `<tr class="row" data-item="${r.id}">${rankCell(n + 1)}<td>${itemLink(r.id, r.name, r.quality)}</td><td>${esc(r.category)}</td><td class="num">${money(r.min_buyout)}</td><td class="num">${money(r.market)}</td><td class="num">${num(r.listings, 0)}</td><td class="num">${num(r.sold_per_day)}</td><td class="num">${money(r.vendor_sell)}</td></tr>`).join('')}
      </tbody></table></div>` : (q ? '<div class="empty">No items found.</div>' : '<div class="hint">Search any of the ~32,000 items. Click one to see everything about it.</div>')}</div>`;
  },
  async changes() {
    const ev = await api('/api/events');
    return `<div class="panel"><h2>What changed <small>new top picks, snipes, watchlist moves and sales turning down past their peak, newest first</small></h2>
      ${ev.length ? `<table><tbody>${ev.map((e) => `<tr class="row" data-item="${e.item_id || ''}"><td class="pill" style="white-space:nowrap">${new Date(e.ts * 1000).toLocaleString()}</td><td>${linkName(e.text, e.item_id, e.item_name, e.quality)}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">Nothing yet. Changes appear after the next TSM price update.</div>'}</div>`;
  },
  async health() {
    const [audit, scans] = await Promise.all([api('/api/audit'), api('/api/scans')]);
    const fr = STATE.freshness.map((f) => `<div class="check"><div class="st ${f.status}">${esc(f.status.toUpperCase())}</div><div><b>${esc(f.label)}</b> ${f.version ? `<span class="pill">v${esc(String(f.version).replace(/^v/, ''))}</span>` : ''}<div class="pill">${esc(f.note)}</div>
      <div class="pill">${f.data_time ? 'data from ' + ago(f.data_time) + ' · ' : ''}${f.file_time ? 'file changed ' + ago(f.file_time) + ' · ' : ''}loaded ${ago(f.loaded_at)}</div></div></div>`).join('');
    const au = audit.map((a) => `<div class="check"><div class="st ${a.status}">${esc(a.status.toUpperCase())}</div><div><b>${esc(a.name)}</b><div class="pill">${esc(a.detail)}</div>${a.examples.length ? `<ul class="examples">${a.examples.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</div></div>`).join('');
    return `<div class="grid2"><div class="panel"><h2>Data sources <small>re-read automatically when files change</small></h2>${fr}
      <div class="controls" style="margin-top:10px"><button class="btn" id="refresh">Check for game data updates now</button></div></div>
      <div class="panel"><h2>Accuracy checks <small>cross-checks between sources</small></h2>${au}</div></div>
      <div class="panel"><h2>Price history <small>one snapshot per TSM realm scan</small></h2>${scans.length ? scans.slice(0, 30).map((s) => `<span class="flag">${new Date(s.ts * 1000).toLocaleString()}</span>`).join('') : '<div class="empty">No snapshots yet.</div>'}
      <div class="hint">How TSM numbers are used: "market value" is a 14-day average of realm <i>listings</i>; "region sold/day" and "region sale price" come from TSM users' sales records, so treat sold/day as a liquidity indicator, not an exact count.</div></div>`;
  },
  async settings() {
    const s = STATE.settings, det = STATE.detected || {}, chars = STATE.characters || {};
    const profs = ['First Aid', 'Cooking', 'Fishing', 'Skinning', 'Leatherworking', 'Herbalism', 'Mining', 'Tailoring', 'Alchemy', 'Blacksmithing', 'Engineering', 'Enchanting'];
    const auto = (k) => det[k] !== undefined ? `<span class="flag good" title="Detected from your saved addon data; your manual value is the fallback">auto: ${esc(k === 'gold' ? num(det[k], 2) + 'g' : (k === 'faction' ? (det[k] === 'H' ? 'Horde' : 'Alliance') : det[k]))}</span>` : '';
    const detProfs = det.professions || {};
    const motionNow = REDUCE.matches ? 'off' : 'on';
    return `<div class="panel"><h2>Motion <small>the page's animations</small></h2>
      <div class="controls"><label class="chk">Motion <select id="s-motion"><option value="system" ${MOTION === 'system' ? 'selected' : ''}>Follow Windows (now ${motionNow})</option>
        <option value="on" ${MOTION === 'on' ? 'selected' : ''}>On</option><option value="off" ${MOTION === 'off' ? 'selected' : ''}>Off</option></select></label></div>
      <div class="hint">What moves: the night sky in the header as you scroll (with its turning rune circle, rising embers and a light along the gold trim), panels and rows rising in when you open a tab, the gold line sliding to the tab you click, a shine on the medals, your gold counting up when it changes, and a sparkle when you tick a step done. Off keeps every colour, number and label the same, only still.
        "Follow Windows" turns it off when Windows asks apps for less motion (Windows Settings &gt; Accessibility &gt; Visual effects &gt; Animation effects)${REDUCE.matches ? ': that is off on this PC now, so pick On to see the animations' : ''}. Saved as soon as you pick.</div></div>
      <div class="panel"><h2>Detected from your game <small>read from ForeverMoneyBridge and TSM when you log out or /reload</small></h2>
      <div class="controls"><label class="chk"><input type="checkbox" id="s-auto" ${s.auto_detect !== false ? 'checked' : ''}> fill in my settings automatically</label>
      <label class="chk">character <select id="s-char"><option value="">last played (${esc(STATE.active_character || 'unknown')})</option>${Object.keys(chars).map((n) => `<option ${n === s.character ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>
      <label class="chk">gold counts <select id="s-gscope"><option value="faction" ${s.gold_scope !== 'character' ? 'selected' : ''}>all my characters on this faction</option><option value="character" ${s.gold_scope === 'character' ? 'selected' : ''}>only this character</option></select></label></div>
      ${Object.keys(chars).length ? `<table><thead><tr><th title="Your characters, from ForeverMoneyBridge and TSM">Character</th><th title="From ForeverMoneyBridge (TSM doesn't record levels)">Level</th><th class="num" title="Gold on that character">Gold</th><th title="Each profession and its skill">Professions</th><th title="Which addon these come from">From</th></tr></thead><tbody>${Object.entries(chars).map(([n, c]) => `<tr><td>${esc(n)}</td><td>${c.level ?? '<span class="pill">needs addon</span>'}</td><td class="num">${money(c.money)}</td><td>${Object.entries(c.professions || {}).map(([p, v]) => `${esc(p)} ${v.rank}`).join(', ')}</td><td class="pill">${esc(c.source)}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No characters detected yet.</div>'}
      <div class="hint">The ForeverMoneyBridge addon was installed into your AddOns folder. Enable it at the character screen; it saves level, gold, professions and what you loot where (with time spent). The values below are only used when nothing is detected.</div></div>
      <div class="panel"><h2>Your situation <small>manual fallback</small></h2><div class="kv">
      <div>Gold available</div><div><input type="number" step="0.01" id="s-gold" value="${s.gold}"> g ${auto('gold')}</div>
      <div>Character level</div><div><input type="number" id="s-level" value="${s.level}"> ${auto('level')}</div>
      <div>Realm (from TSM)</div><div><select id="s-realm">${(STATE.realms.length ? STATE.realms : [s.realm]).map((r) => `<option ${r === s.realm ? 'selected' : ''}>${esc(r)}</option>`).join('')}</select></div>
      <div>Faction</div><div><select id="s-faction"><option value="H" ${s.faction === 'H' ? 'selected' : ''}>Horde</option><option value="A" ${s.faction === 'A' ? 'selected' : ''}>Alliance</option></select> ${auto('faction')}</div>
      </div></div>
      <div class="panel"><h2>Professions <small>leave blank if you don't have it</small></h2><div class="kv">
      ${profs.map((p) => `<div>${p}${(s.preferred || []).includes(p) ? ' ★' : ''}</div><div><input type="number" class="s-prof" data-p="${p}" value="${s.professions[p] ?? ''}" placeholder="—"> ${det.professions ? (detProfs[p] !== undefined ? `<span class="flag good">auto: ${detProfs[p]}</span>` : (det.source === 'ForeverMoneyBridge' ? '<span class="flag">auto: not learned</span>' : '<span class="pill">not tracked by TSM; using your value</span>')) : ''}</div>`).join('')}
      </div><div class="hint">★ = preferred. Other professions only show as "worth switching" when they earn at least the switch factor more.</div></div>
      <div class="panel"><h2>Assumptions <small>change these if the numbers feel off</small></h2><div class="kv">
      <div>AH cut</div><div><input type="number" step="0.01" id="s-cut" value="${s.ah_cut}"> <span class="pill">0.05 = 5%, what Forever's own auction house table says a faction auction house takes from a sale</span></div>
      <div>AH listing time</div><div><select id="s-hours">${[2, 8, 24].map((h) => `<option value="${h}" ${+(s.ah_listing_hours ?? 24) === h ? 'selected' : ''}>${h} hours</option>`).join('')}</select> <span class="pill">the listing time the deposits are worked out for. A listing that expires unsold loses its deposit; one that sells gets it back. A longer listing costs a bigger deposit but has longer to sell</span></div>
      <div>New recipe: price spread over</div><div><input type="number" step="1" min="1" id="s-learndays" value="${s.learn_payback_days ?? 7}"> days <span class="pill">a recipe your character doesn't know yet (TSM's recipe list) is ranked by its profit over this many days minus what learning it costs, so a 30g pattern that earns 3g 90s a day doesn't top the first week</span></div>
      <div>Your share of daily sales</div><div><input type="number" step="0.05" id="s-share" value="${s.market_share}"> <span class="pill">0.2 = you expect to sell 20% of the region's tracked daily volume</span></div>
      <div>Hide items selling under</div><div><input type="number" step="0.5" id="s-minspd" value="${s.min_sold_per_day}"> per day <span class="pill">in the whole region; never below 1. Items where under 1 in 10 listings sells, or with over 10 days of sales already listed on your realm, are never suggested either</span></div>
      <div>Levelling: AH sales within</div><div><input type="number" step="1" min="0" id="s-levdays" value="${s.levelling_ah_days ?? 2}"> days <span class="pill">the levelling planner counts only as many AH sales of a product as your share of the region's sales in this many days; the rest go to a vendor or disenchanting. Keeps slow sellers (one sale every few days) from making a path look cheap</span></div>
      <div>Switch factor</div><div><input type="number" step="0.1" id="s-switch" value="${s.switch_bonus}"></div>
      <div>Fishing casts per hour</div><div><input type="number" id="s-casts" value="${s.casts_per_hour || 240}"></div>
      <div>Fishing skill bonus</div><div><input type="number" id="s-fbonus" placeholder="auto" value="${s.fishing_skill_bonus ?? ''}"> <span class="pill">leave empty to work it out from your bags, bank and gear (best pole + best lure + fishing hat and boots); type a number to override. Fewer fish get away when your skill plus this beats the zone's skill</span></div>
      <div>Herb nodes per hour</div><div><input type="number" id="s-hph" value="${s.herb_nodes_per_hour || 40}"> <span class="pill">until ForeverMoneyBridge has 10+ minutes of your herbalism</span></div>
      <div>Ore nodes per hour</div><div><input type="number" id="s-oph" value="${s.ore_nodes_per_hour || 40}"> <span class="pill">until ForeverMoneyBridge has 10+ minutes of your mining</span></div>
      <div>Objects opened per hour</div><div><input type="number" id="s-objph" value="${s.objects_per_hour || 30}"> <span class="pill">traps, clams and other objects at fixed spots (the Shellfish Traps in Desolace, the Giant Clams in Stranglethorn Vale) you open in an hour: used for their gold per hour on Gathering, "Chests &amp; traps". How fast they come back after someone opens them in Forever is not known, so keep it modest. Chests and dungeon objects have no hourly figure</span></div>
      <div>Your time is worth</div><div><input type="number" step="0.5" id="s-tv" value="${s.time_value_gold || ''}" placeholder="auto"> gold an hour <span class="pill">blank = half your best measured farming. Routines that earn less than their time is worth are marked "not worth your time"</span></div>
      <div>Kills per hour</div><div><input type="number" id="s-kph" value="${s.kills_per_hour || 60}"> <span class="pill">mobs of your level you kill (and skin) in an hour of farming: used for skinning and mob farming gold per hour; mob farming scales it by each mob's health</span></div>
      <div>Mob farming target</div><div><input type="number" id="s-target" value="${s.farm_target_gold ?? 100}"> gold an hour <span class="pill">the Mob farming tab marks the farms whose steady drops (ones you get at least once an hour) reach this, and says how far the best one is from it</span></div>
      <div>Busy farms</div><div><label class="chk"><input type="checkbox" id="s-busy" ${s.busy_farms !== false ? 'checked' : ''}> others farm the busiest mobs too</label> <span class="pill">on: a mob much busier than typical for its level (Wowhead Forever's loots per spawn point a day) counts only your share of its spawns, a guess; off: every spawn counts as yours</span></div>
      <div>AH sale price</div><div><select id="s-basis"><option value="realm" ${!['lower', 'min_buyout', 'actual_sales'].includes(s.sale_price_basis) ? 'selected' : ''}>your realm's lowest listing (what you'd list at; region data only for how fast it sells)</option><option value="lower" ${s.sale_price_basis === 'lower' ? 'selected' : ''}>the lower of the lowest listing and its usual sale price (what you can count on)</option><option value="min_buyout" ${s.sale_price_basis === 'min_buyout' ? 'selected' : ''}>current lowest buyout (what you'd list at)</option><option value="actual_sales" ${s.sale_price_basis === 'actual_sales' ? 'selected' : ''}>what items actually sell for (most conservative)</option></select> <span class="pill">nothing listed: the usual sale price in every case. With the first choice, tables show "up to" the profit at the lowest listing</span></div>
      <div>Fishing drop rates</div><div><label class="chk"><input type="checkbox" id="s-ownrates" ${s.own_logs_for_rates ? 'checked' : ''}> also use my own catch logs</label> <span class="pill">off: Wowhead Forever's big samples only; your logs still give your pace and got-away rate</span></div>
      <div>Fishing pools</div><div><label class="chk"><input type="checkbox" id="s-pools" ${s.fishing_pools ? 'checked' : ''}> count pool loot in gold/hour</label> <span class="pill">off: open water only; trunks, Stranglekelp and Rumsey Rum from pools shown as a bonus, since pools have to be found first</span></div>
      <div>Updates</div><div><label class="chk"><input type="checkbox" id="s-autoupd" ${s.auto_update !== false ? 'checked' : ''}> update the app when it starts</label> <span class="pill">gets the latest version from GitHub each time you start it (only in a folder made with git clone; your settings and data are never touched)</span></div>
      <div>Shared data key</div><div><input id="s-datakey" type="password" autocomplete="off" style="width:16em" value="${esc(s.data_key || '')}" placeholder="from the app's author"> <span class="pill">unlocks the Wowhead Forever data shared with friends (drop, skinning and fishing counts). Kept on this PC only. ${esc(STATE.pack_status || '')}</span></div>
      <div>Everloot key</div><div><input id="s-everkey" type="password" autocomplete="off" style="width:16em" value="${esc(s.everloot_key || '')}" placeholder="evl_..."> <label class="chk"><input type="checkbox" id="s-everauto" ${s.everloot_auto !== false ? 'checked' : ''}> refresh when the app starts, then once a day</label> <span class="pill">your own free key from everloot.app (sign in, then API keys): with it the app keeps Everloot's Forever drop rates fresh (a few requests a day; Everloot's terms ask for a key to copy its data in bulk). Kept on this PC only, never shown or logged</span></div>
      <div>Unverified recipes</div><div><label class="chk"><input type="checkbox" id="s-unver" ${s.include_unverified_recipes ? 'checked' : ''}> include</label></div>
      <div>Desktop alerts</div><div><label class="chk"><input type="checkbox" id="s-alerts" ${s.alerts.enabled ? 'checked' : ''}> on</label> when a new pick makes at least <input type="number" id="s-alertmin" value="${s.alerts.min_daily_profit_gold}"> g/day</div>
      <div>Stale after</div><div>realm prices <input type="number" id="s-stale-r" value="${s.stale_hours.realm}"> h, region <input type="number" id="s-stale-g" value="${s.stale_hours.region}"> h</div>
      </div><div class="controls" style="margin-top:12px"><button class="btn primary" id="save">Save and recalculate</button>
      <button class="btn" id="notif">Allow browser notifications</button></div></div>`;
  },
};

// Only the latest render draws (2026-12-07): a live update's redraw still loading when you switch tabs used to finish
// last, put the old tab's content under the new tab and wire the wrong controls (tools/screenshots.py check: "Cannot
// set properties of null" in wireView, on whichever tab it landed).
let RENDER_SEQ = 0;
async function render(opts = {}) {
  const seq = ++RENDER_SEQ;
  document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('active', b.dataset.tab === TAB));
  placeInk();
  const view = $('#view');
  // switching tabs: a shimmer if the view takes a moment, then its panels and rows rise in (live updates redraw quietly)
  const slow = opts.enter ? setTimeout(() => { view.classList.remove('enter'); view.innerHTML = SKELETON; }, 150) : null;
  let html;
  try { html = await VIEWS[TAB](); } catch (e) { html = `<div class="panel">Could not load: ${esc(e.message)}</div>`; }
  clearTimeout(slow);
  if (seq !== RENDER_SEQ) return;                 // a newer render started while this one loaded: it draws instead
  view.classList.toggle('enter', !!opts.enter && motionOn());
  view.innerHTML = html;
  if (view.classList.contains('enter')) markEntrance(view);
  runCounts();
  wireView();
  wirePlan();
  refreshTooltips();
  labelTables();          // phone cards at once, not only on the next paint (a hidden window never paints)
}

// the order things rise in: panels, the cards of a plan, the first 12 rows of each table (style.css #view.enter)
function markEntrance(view) {
  [...view.children].slice(0, 8).forEach((el, i) => el.style.setProperty('--i', i));
  view.querySelectorAll('.grid2').forEach((g) => [...g.children].forEach((el, i) => el.style.setProperty('--i', i + 1)));
  view.querySelectorAll('.plan-list').forEach((l) => [...l.children].slice(0, 10).forEach((el, i) => el.style.setProperty('--i', i + 1)));
  view.querySelectorAll('table').forEach((t) => [...t.querySelectorAll(':scope > tbody > tr')].slice(0, 12).forEach((tr, i) => tr.style.setProperty('--i', i)));
  clearTimeout(markEntrance.timer);
  markEntrance.timer = setTimeout(() => view.classList.remove('enter'), 1600);
}

// Narrow windows: tables become stacked cards (style.css), each value labelled with its column's name
function labelTables(root = document) {
  root.querySelectorAll('table').forEach((t) => {
    const heads = [...t.querySelectorAll(':scope > thead th')].map((th) => th.textContent.replace(/[?▲▼]/g, '').trim());
    if (!heads.length) return;
    t.classList.add('cardable');
    const first = heads.findIndex((h) => h && h !== '#');      // the item or what to do: the card's title
    t.querySelectorAll(':scope > tbody > tr').forEach((tr) => [...tr.children].forEach((td, i) => {
      if (td.dataset.label !== undefined) return;
      td.dataset.label = heads[i] === '#' || i === first ? '' : (heads[i] || '');
      if (i === first) td.classList.add('card-title');
    }));
  });
}
let labelQueued = false;
new MutationObserver(() => { if (!labelQueued) { labelQueued = true; requestAnimationFrame(() => { labelQueued = false; labelTables(); }); } })
  .observe(document.body, {childList: true, subtree: true});

function wireView() {
  document.querySelectorAll('#view tr.row[data-item]').forEach((tr) => { if (!tr.dataset.key) tr.onclick = (e) => { if (!e.target.closest('a') && tr.dataset.item) openItem(+tr.dataset.item); }; });
  if (TAB === 'profs' && $('#lp')) {
    $('#lp').onchange = (e) => { sessionStorage.setItem('levelProf', e.target.value); sessionStorage.removeItem('levelSkill'); render(); };
    $('#ls').onchange = (e) => { sessionStorage.setItem('levelSkill', e.target.value); render(); };
    $('#lt').onchange = (e) => { sessionStorage.setItem('levelTarget', e.target.value); render(); };
    $('#lde').onchange = (e) => { sessionStorage.setItem('levelDe', e.target.checked ? '1' : '0'); render(); };
  }
  if (TAB === 'profs' && $('#ah')) $('#ah').onchange = (e) => { sessionStorage.setItem('altHours', e.target.value); render(); };
  if (TAB === 'profs' && $('#rf-prof')) {
    const rset = (k, v) => { sessionStorage.setItem(k, v); sessionStorage.removeItem('rfLimit'); render(); };
    $('#rf-prof').onchange = (e) => rset('rfProf', e.target.value);
    $('#rf-learn').onchange = (e) => rset('rfLearn', e.target.value);
    $('#rf-how').onchange = (e) => rset('rfHow', e.target.value);
    $('#rf-sort').onchange = (e) => rset('rfSort', e.target.value);
    if ($('#rf-ahead')) $('#rf-ahead').onchange = (e) => rset('rfAhead', e.target.checked ? '1' : '');
    if ($('#rf-more')) $('#rf-more').onclick = () => { sessionStorage.setItem('rfLimit', String(+(sessionStorage.getItem('rfLimit') || 50) + 50)); render(); };
  }
  if (TAB === 'craft') { $('#cp').onchange = (e) => { sessionStorage.setItem('craftProf', e.target.value); render(); }; $('#cd').onchange = (e) => { sessionStorage.setItem('craftDoable', e.target.checked ? '1' : ''); render(); }; }
  document.querySelectorAll('.sells-only').forEach((c) => c.onchange = (e) => { sessionStorage.setItem('sellsOnly', e.target.checked ? '1' : '0'); render(); });
  if (TAB === 'market') {
    wireMarket();
    const set = (k, v) => { sessionStorage.setItem(k, v); sessionStorage.removeItem('mkLimit'); render(); };
    if ($('#mk-sort')) $('#mk-sort').onchange = (e) => set('mkSort', e.target.value);
    if ($('#mk-filter')) $('#mk-filter').onchange = (e) => set('mkFilter', e.target.value);
    if ($('#mk-more')) $('#mk-more').onclick = () => { sessionStorage.setItem('mkLimit', String(+(sessionStorage.getItem('mkLimit') || 100) + 100)); render(); };
    const dset = (k, v) => { sessionStorage.setItem(k, v); sessionStorage.removeItem('dmLimit'); render(); };
    if ($('#dm-dir')) $('#dm-dir').onchange = (e) => dset('dmDir', e.target.value);
    if ($('#dm-filter')) $('#dm-filter').onchange = (e) => dset('dmFilter', e.target.value);
    if ($('#dm-more')) $('#dm-more').onclick = () => { sessionStorage.setItem('dmLimit', String(+(sessionStorage.getItem('dmLimit') || 25) + 25)); render(); };
  }
  if (TAB === 'search') { const go = () => { sessionStorage.setItem('search', $('#sq').value); render(); }; $('#sb').onclick = go; $('#sq').onkeydown = (e) => { if (e.key === 'Enter') go(); }; $('#sq').focus(); }
  if (TAB === 'gather') {
    document.querySelectorAll('[data-gsel]').forEach((b) => b.onclick = () => { sessionStorage.setItem('gatherSel', b.dataset.gsel); render(); });
    if ($('#gd')) $('#gd').onchange = (e) => { sessionStorage.setItem('gatherDoable', e.target.checked ? '1' : ''); render(); };
    if ($('#fc')) $('#fc').onchange = (e) => { sessionStorage.setItem('fishConfirmed', e.target.checked ? '1' : ''); render(); };
  }
  if (TAB === 'invest') document.querySelectorAll('[data-watch]').forEach((b) => b.onclick = async (e) => {
    e.stopPropagation();
    const id = +b.dataset.watch, wl = new Set(STATE.settings.watchlist || []), on = !wl.has(id);
    if (on) wl.add(id); else wl.delete(id);
    await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({watchlist: [...wl]})});
    await loadState(); toast(on ? "Watching: you'll get an alert on big price moves" : 'No longer watching'); render();
  });
  if (TAB === 'health') $('#refresh').onclick = async () => { await api('/api/refresh', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}); toast('Checking for updates…'); };
  if (TAB === 'settings') {
    $('#s-motion').onchange = async (e) => {
      setMotion(e.target.value); STATE.settings.motion = e.target.value;
      try { await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({motion: e.target.value})}); toast(`Motion: ${e.target.selectedOptions[0].textContent}. Saved.`); }
      catch (err) { toast('Could not save the motion setting: ' + err.message); }
    };
    $('#notif').onclick = () => Notification.requestPermission().then((p) => toast('Notifications: ' + p));
    $('#save').onclick = async () => {
      const professions = {};
      document.querySelectorAll('.s-prof').forEach((i) => { if (i.value !== '') professions[i.dataset.p] = +i.value; });
      const body = {auto_detect: $('#s-auto').checked, character: $('#s-char').value || null, gold_scope: $('#s-gscope').value, gold: +$('#s-gold').value, level: +$('#s-level').value, realm: $('#s-realm').value, faction: $('#s-faction').value, professions,
        ah_cut: +$('#s-cut').value, ah_listing_hours: +$('#s-hours').value, learn_payback_days: Math.max(1, +$('#s-learndays').value || 7), market_share: +$('#s-share').value, min_sold_per_day: +$('#s-minspd').value, levelling_ah_days: $('#s-levdays').value === '' ? 2 : Math.max(0, +$('#s-levdays').value), switch_bonus: +$('#s-switch').value,
        casts_per_hour: +$('#s-casts').value, fishing_skill_bonus: $('#s-fbonus').value === '' ? null : +$('#s-fbonus').value, kills_per_hour: +$('#s-kph').value, farm_target_gold: +$('#s-target').value || 100, busy_farms: $('#s-busy').checked, time_value_gold: $('#s-tv').value === '' ? null : +$('#s-tv').value, herb_nodes_per_hour: +$('#s-hph').value, ore_nodes_per_hour: +$('#s-oph').value, objects_per_hour: +$('#s-objph').value || 30, own_logs_for_rates: $('#s-ownrates').checked, sale_price_basis: $('#s-basis').value, fishing_pools: $('#s-pools').checked,
        include_unverified_recipes: $('#s-unver').checked, data_key: $('#s-datakey').value.trim(), everloot_key: $('#s-everkey').value.trim(), everloot_auto: $('#s-everauto').checked, auto_update: $('#s-autoupd').checked,
        alerts: {enabled: $('#s-alerts').checked, min_daily_profit_gold: +$('#s-alertmin').value},
        stale_hours: {realm: +$('#s-stale-r').value, region: +$('#s-stale-g').value}};
      await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
      toast('Saved. Recalculating…');
    };
  }
}

// ---------- details drawer ----------
function openDrawer(html) { $('#drawer-body').innerHTML = html; $('#drawer').classList.remove('hidden'); refreshTooltips(); }
$('#drawer-close').onclick = () => $('#drawer').classList.add('hidden');
$('#drawer').onclick = (e) => { if (e.target.id === 'drawer') $('#drawer').classList.add('hidden'); };
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') $('#drawer').classList.add('hidden'); });

function oppDetail(o) {
  const d = o.detail || {};
  const notes = (o.flags || []).filter((f) => FLAGS[f]);
  const farmKind = ['fishing_zone', 'fishing_spot', 'skin_spot', 'herb_spot', 'mine_spot', 'farm_zone', 'mob_spot', 'object_spot', 'farm_area'].includes(o.kind);
  let html = `<h3>${farmKind ? farmTitle(o) : linkName(o.title, o.item_id, o.name, o.quality)} <small>${esc(KIND[o.kind] || o.kind)}</small></h3>${notes.length ? `<ul class="notes">${notes.map((f) => `<li><span class="flag ${FLAGS[f][0]}">${esc(FLAGS[f][1])}</span> ${esc(FLAGS[f][2])}</li>`).join('')}</ul>` : ''}
    <div class="kv" style="margin-top:8px">${['fishing_spot', 'fishing_zone', 'farm_zone', 'skin_spot', 'herb_spot', 'mine_spot', 'mob_spot', 'object_spot', 'farm_area'].includes(o.kind) ? '' : `<div>Profit each</div><div>${money(o.profit_unit)}</div><div>Cost each</div><div>${money(o.cost_unit)}</div>
    ${o.roi !== null && o.roi !== undefined ? `<div title="${esc(ROI_TIP)}">ROI <span class="qmark">?</span></div><div>${roiHtml(o.roi)} <span class="pill">${esc(moneyText(o.profit_unit))} profit ÷ ${esc(moneyText(o.cost_unit))} up front: ${esc(roiMeans(o.roi))}</span>${roiOthers(o)}</div>` : ''}
    ${cdHours(o) ? `<div>How often</div><div>One craft every ${esc(cdEvery(cdHours(o)))} (its cooldown) → ${money(o.profit_unit)} on the day you craft it<div class="pill" title="${esc(cdTip(o))}">about ${esc(moneyText(o.daily))} a day on average</div></div>` : `<div>Per day (estimate)</div><div>${num(o.units_day)} → ${money(o.daily)}/day</div>`}`}${o.gph ? `<div>Gold per hour</div><div>${money(o.gph)}</div>` : ''}
    ${o.needs ? `<div>Needs</div><div class="needs">${esc(o.needs)}</div>` : ''}</div>${d.price_check ? `<div class="hint">⚠ Second opinion: ${esc(d.price_check.text)}</div>` : ''}`;
  const ef = d.effort;
  if (ef) html += `<h3>Your time</h3><div class="kv"><div>About</div><div>${num(ef.minutes, 1)} minutes a day (${num(ef.posts, 0)} auction posts incl. reposts, ingredients, crafting, a vendor trip: estimates)</div><div>For</div><div>${money(o.daily)} a day (its profit a day: more time would not sell more)</div><div>Your time is worth</div><div>${money(ef.time_value)} an hour <span class="pill">half your best measured farming; change it in Settings</span></div></div>`;
  const rk = d.rank;
  if (rk) {
    const f = (v) => `×${(+v).toFixed(2)}`;
    html += `<h3>Why it's ranked here</h3><div class="kv"><div>Starts from</div><div>${money(rk.base)} ${esc(rk.basis)}</div>
      <div>How sure we are</div><div>${f(rk.confidence)} <span class="pill">data quality and how well it sells (the notes)</span></div>
      <div>Risk</div><div>${f(rk.risk)} <span class="pill">${rk.downside ? `you'd lose up to ${moneyText(rk.downside)} each if it doesn't sell` : 'little to lose'}</span></div>
      <div>Can you do it now</div><div>${f(rk.doable)}</div>
      ${rk.problems.length ? `<div>Problems</div><div>×0.20 <span class="pill">${rk.problems.map((p) => esc((FLAGS[p] || ['', p])[1])).join(', ')}</span></div>` : ''}
      ${rk.preferred > 1 ? '<div>Preferred profession</div><div>×1.10</div>' : ''}
      <div>Score</div><div><b>${money(rk.score)}</b></div></div>`;
  }
  const liq = d.liquidity;
  if (liq) html += `<h3>How well it sells <small>TSM, whole Forever EU region</small></h3><div class="kv"><div>Sold per day</div><div>${num(liq.sold_per_day, 1)}</div>
    <div>Listings that sell</div><div>${liq.sale_rate === null || liq.sale_rate === undefined ? '–' : (liq.sale_rate * 100).toFixed(0) + '%'}</div>
    <div>Listed on your realm</div><div>${liq.listed}${liq.days_of_supply !== null && liq.days_of_supply !== undefined ? ` (${num(liq.days_of_supply, 1)} days of the region's sales)` : ''}</div></div>${liq.why ? `<div class="hint">${esc(liq.why)}</div>` : ''}`;
  if (o.kind === 'craft') {
    const madeWith = (m) => m.made_with ? `<div class="hint">You can make this with a ${esc(m.made_with.tool)} (once every ${num(m.made_with.cooldown_hours, 0)} hours; see its own row on this tab). It is costed here at its price because selling it is what you give up by using it.</div>` : '';
    const learnText = !d.learn ? 'unknown / already known'
      : d.learn.how === 'item use' ? 'Nothing to learn: you use the item itself (game data: what using it does)'
      : d.learn.how === 'trainer' ? `Trainer, ${money(d.learn.cost)}${d.level_required ? ` (at character level ${d.level_required} or higher)` : ''}`
      : d.learn.how === 'tool' ? `Nothing to learn: you need a ${itemLink(d.learn.item_id, d.learn.name)}, which you keep (it is not used up). ${d.learn.owned ? 'You have one.' : `${d.learn.owned === false ? 'Your bags, bank and gear have none: ' : ''}it costs ${d.learn.cost !== null ? money(d.learn.cost) : '? (not on AH / vendor)'} (${esc(d.learn.source || '')}), once.`}`
      : `${esc(d.learn.name || 'recipe')}: ${d.learn.cost !== null ? money(d.learn.cost) : 'not on AH / vendor'} (${esc(d.learn.source || '')})`;
    html += `<h3>Ingredients <small>per craft</small></h3><table><tbody>${d.mats.map((m) => `<tr><td>${m.count}×</td><td>${itemLink(m.item_id, m.name)}${madeWith(m)}</td><td class="num">${money(m.unit)}</td><td>${esc(m.source)} ${flagHtml(m.flags)}${m.then ? `<div class="hint">the vendor has ${m.vendor_stock} at a time; the rest come from the AH at ${money(m.then.unit)} each (${esc(m.then.source)}), up to your share of its sales: about ${num(m.then.per_day, 1)} a day</div>` : ''}${bulkHint(m)}</td></tr>`).join('')}</tbody></table>${d.server_mats ? `<div class="hint">These are the materials the Forever server sent your client (its hotfix cache). The game files still list the old ones: ${d.server_mats.map((m) => `${itemLink(m.item_id, m.name)} ${m.before || 'none'} → ${m.now || 'none'}`).join(', ')}.</div>` : ''}
      <div class="kv" style="margin-top:8px">${d.disenchant ? `<div>Disenchanted (total) ${dePill(d.disenchant)}</div><div>about ${money(d.revenue)}: each one gives ${deMats(d.disenchant)}${deWho(d.disenchant)}</div>` : `<div>Sells for (total)</div><div>${money(d.revenue)} via ${esc(d.sell_channel)} (${esc(d.sell_source)})${d.sell_channel === 'AH' ? `, after the AH cut${d.deposit && d.deposit.measured ? ' and the deposits lost below' : ''}` : ''}</div>`}
      ${d.deposit ? `<div>Deposits lost</div><div>${depositText(d.deposit, d.product_count)}</div>` : ''}
      ${d.bulk_extra ? `<div>Buying a day's worth</div><div>+${money(d.bulk_extra)} a craft over the lowest listings (${money(d.cost_lowest)} a craft at the lowest listings) <span class="pill">estimate</span><div class="hint">You buy ${num(o.units_day, 2)} crafts' worth a day, and only the first few of each ingredient are at the lowest listing. TSM gives the lowest listing, how many listings there are, and the average of the cheapest 15-30% of them at the last scan; the later ones are taken to rise in a straight line through the cheapest 15% to match that average. Each listing is counted as one, so a stack makes the real cost lower.</div></div>` : ''}
      <div>Skill needed</div><div>${d.skill_required}${d.skill_exact ? '' : ' (estimated)'} ${d.thresholds ? `<span class="pill">orange/yellow/green/grey: ${d.thresholds.join(' / ')}</span>` : ''}</div>
      <div>${d.tool ? 'Tool' : 'Learn it'}</div><div>${learnText}${paybackText(d.learn_payback, o)}</div>
      ${(d.tools || []).length ? `<div>Tools in your bags</div><div>${d.tools.map((t) => `${t.item_id ? itemLink(t.item_id, t.name) : esc(t.name)}: ${t.have ? 'you have one' : t.have === false ? `none in your bags, bank or gear; ${t.cost !== null ? `${money(t.cost)} (${esc(t.source)})` : 'not on AH / vendor'}, once` : 'needed (your bags are not read: install Syndicator)'}`).join('<br>')}<div class="hint">The recipe needs this in your bags to be made; it is not used up.</div></div>` : ''}
      <div>Region sold/day</div><div>${num(d.sold_per_day)}</div>
      ${d.cooldown_hours ? `<div>Cooldown</div><div>${num(d.cooldown_hours, 1)} hours (game data): at most ${num(24 / d.cooldown_hours, 2)} a day${d.cooldown_group ? `<div class="needs">Shared with ${d.cooldown_shared_with} other recipes (${esc(d.cooldown_group)}): doing any of them starts this cooldown too</div>` : ''}</div>` : ''}</div>`;
  }
  if (o.kind === 'vendor_flip') {
    if (d.deposit) html += `<div class="kv" style="margin-top:8px"><div>Deposits lost</div><div>${depositText(d.deposit, 1)}</div></div>`;
    html += `<h3>Where to buy</h3><table><tbody>${(d.vendors || []).map((v) => `<tr><td>${npcLink(v.npc, v.name)}</td><td>${esc(v.zone)}</td><td>${v.coords ? v.coords.map((c) => (+c).toFixed(1)).join(', ') : ''}</td><td>${v.stock ? 'stock ' + v.stock : ''}</td></tr>`).join('')}</tbody></table>
      <div class="pill">${d.vendor_count > (d.vendors || []).length ? `+${d.vendor_count - d.vendors.length} more vendors` : ''}</div>`;
  }
  if (o.kind === 'fishing_zone') {
    html += `<h3>Your catches here <small>${d.casts} casts, ${d.caught} caught, ${d.got_away} got away</small></h3><table><thead><tr><th>Fish</th><th class="num">Caught</th><th class="num">Per cast</th><th class="num">Worth each</th></tr></thead><tbody>
      ${d.fish.map((f) => `<tr class="row" data-item="${f.item_id}"><td>${itemLink(f.item_id, f.name)}</td><td class="num">${f.count}</td><td class="num">${(f.share * 100).toFixed(1)}%</td><td class="num">${money(f.value)}</td></tr>`).join('')}</tbody></table>`;
  }
  if (o.kind === 'fishing_spot') html += fishingDetail(o);
  if (o.kind === 'herb_spot' || o.kind === 'mine_spot') {
    html += `<div class="kv" style="margin-top:8px"><div>Nodes in this zone</div><div>${num(d.node_count, 0)} spawn points</div><div>Nodes per hour</div><div>${num(d.nodes_per_hour, 0)} <span class="pill">${esc(d.pace_source)}</span></div><div>Sources</div><div class="pill">${esc(d.source)}</div></div>
      <h3>Nodes here <small>value per node at current prices</small></h3><table><thead><tr><th>Node</th><th class="num">Spawns</th><th class="num">Skill</th><th class="num">Per node</th><th>Gives (per node)</th></tr></thead><tbody>
      ${d.nodes.map((n) => `<tr><td>${esc(n.name)}${n.rare ? ' <span class="pill">rare, not averaged</span>' : ''}${n.can ? '' : ' <span class="needs">need skill</span>'}</td><td class="num">${n.count}</td><td class="num" title="${n.skill_source === 'gatherlite' ? 'From GatherLite (an addon for Forever): this node is not in the WoW Classic skill table' : n.skill_source === 'classic' ? 'From the WoW Classic skill table (Forever may differ)' : 'Not known: neither the WoW Classic skill table nor GatherLite has this node'}">${n.skill ?? '?'}</td><td class="num">${money(n.value)}</td>
        <td>${n.items.map((i) => `${itemLink(i.item_id, i.name)} ×${num(i.per_node, 2)}${stackPill(i)}${i.source === 'forever' ? '' : ` <span class="pill" title="${i.source === 'classic' ? 'From the WoW Classic node loot table, not Forever data' : 'Not in any table: counted as one of its herb or ore'}">${i.source === 'classic' ? 'Classic' : 'assumed'}</span>`}`).join(', ')}</td></tr>`).join('')}</tbody></table>
      <p class="note">Items without a label come from Wowhead Forever pages read by hand: what each gather gave, over all gathers Wowhead counted${d.nodes.some((n) => n.gathers_per_node !== 1) ? ', times the gathers a node allows (WoW Classic number)' : ''}${d.nodes.some((n) => !n.classic_loot && n.forever_share > 0) ? '; a node new in Forever (not in the WoW Classic tables) is counted as one gather, since how many it allows is not known' : ''}. Items labelled Classic come from the WoW Classic node loot table and keep this spot out of Top picks until their Forever pages are read.</p>`;
  }
  if (o.kind === 'skin_spot') {
    html += `<div class="kv" style="margin-top:8px"><div>Mob levels</div><div>${esc(d.levels)}</div><div>Skins per hour</div><div>${num(d.skins_per_hour, 0)} <span class="pill">${esc(d.pace_source)}</span></div>
      <div>Forever skins counted</div><div>${num(d.skins, 0)} <span class="pill">${esc(d.source)}</span></div>
      ${(d.skins_not_read || []).length ? `<div>Not read yet</div><div>${d.skins_not_read.map(esc).join(', ')} <span class="pill">mobs that give these are worth a bit more than shown</span></div>` : ''}</div>
      <h3>Mobs here <small>value per skin at current prices</small></h3><table><thead><tr><th>Mob</th><th>Level</th><th class="num">Skinned</th><th class="num">Per skin</th><th>Gives</th></tr></thead><tbody>
      ${d.mobs.map((m) => `<tr><td>${npcLink(m.npc, m.name)}${m.can_skin ? '' : ` <span class="needs">Skinning ${m.skill_needed}</span>`}${m.can_kill ? '' : ' <span class="needs">too high</span>'}</td><td>${esc(m.levels)}</td><td class="num">${num(m.skinned, 0)}</td><td class="num">${money(m.value)}</td>
        <td>${m.items.slice(0, 3).map((i) => `${itemLink(i.item_id, i.name)} ${(i.share * 100).toFixed(0)}%`).join(', ')}</td></tr>`).join('')}</tbody></table>`;
  }
  if (o.kind === 'mob_spot') {
    html += `<div class="kv" style="margin-top:8px"><div>Mob level</div><div>${esc(d.levels)}</div><div>Kills per hour</div><div>${o.gph == null ? 'not worked out: an elite, boss or dungeon mob can\'t be killed at your kills-per-hour pace, so only the value per kill is shown' : `${num(d.kills_per_hour, 0)} <span class="pill">${esc(d.pace_source)}</span>`}</div>
      ${d.busy ? `<div>Other players</div><div>you get about ${num(d.busy.share * 100, 0)}% of its spawns <span class="pill" title="A guess (Settings, Busy farms): Wowhead Forever counted ${num(d.busy.loots, 0)} loots of it by ${esc(d.busy.read)}, ${num(d.busy.days, 0)} days after Forever opened, over its ${num(d.busy.points, 0)} spawn points: ${num(d.busy.per_day, 1)} a spawn point a day. The typical mob within 10 levels of it (${num(d.busy.mobs, 0)} mobs with counts) has ${num(d.busy.typical, 1)}. Up to 1.25 times the typical traffic: every spawn is yours; above it, 1.25 × typical ÷ its own. Wowhead counts only the players who share their data, so it compares mobs; it is not how many players are there.">${num(d.busy.per_day / d.busy.typical, 1)} times the typical traffic for its level</span></div>` : ''}
      <div>Times looted in Forever</div><div>${num(d.looted, 0)}${d.own_looted && d.own_looted !== d.looted ? ` (its own page: ${num(d.own_looted, 0)}) <span class="pill" title="The mob's own Wowhead Forever page counts ${num(d.own_looted, 0)} kills; the drops marked &quot;item page&quot; come from an item's page that counts more kills of it (${num(d.looted, 0)} at most). The Seen column below gives each drop's own count.">two samples</span>` : ''} <span class="pill">${esc(d.source)}</span></div>
      <div>Drops worth</div><div>${money(d.drop_value)} a kill</div>
      ${d.steady_gph !== null && d.steady_gph !== undefined ? `<div>Steady gold an hour</div><div>${money(d.steady_gph)} <span class="pill">from drops you get at least once an hour, coins and the skin: the ranking uses this; your target is ${esc(moneyText(d.target || 1000000))} (Settings)</span></div>
      <div>Rare drops</div><div>${d.rare_gph ? `${money(d.rare_gph)} an hour on average <span class="pill">${esc((d.rare_items || []).map((r) => `${r.name}${r.one_in ? ` (1 in ${num(r.one_in, 0)} kills)` : ''}`).join(', '))}: less than once an hour, so an hour often brings none</span>` : '<span class="pill">none: every drop counted comes at least once an hour</span>'}</div>` : ''}
      ${d.own_page ? `<div>Coins</div><div>${d.coins ? `${money(d.coins)} a kill <span class="pill" title="The mob's Wowhead Forever page, Quick Facts: Worth, the coins a kill gives on average">Wowhead Forever: Worth</span>` : '<span class="pill" title="Its Wowhead Forever page shows no Worth: it drops no coins">none</span>'}</div>` : ''}
      ${d.skin_value ? `<div>Skin worth</div><div>${money(d.skin_value)} a skin ${d.can_skin ? '' : `<span class="needs">not counted: needs Skinning ${d.skin_needed}</span>`}</div>` : ''}
      ${d.pickpocket_value ? `<div>Pick Pocket worth</div><div>${money(d.pickpocket_value)} a pick ${d.pickpocket_counted ? '<span class="pill" title="You play a rogue: one pick before each kill is in the value per kill and the gold an hour">counted: you play a rogue</span>' : '<span class="needs">not counted: a rogue\'s</span>'} <span class="pill" title="The coins a pick gives are not on any page the app reads, so they are not counted">coins not counted</span></div>` : ''}</div>
      <h3>Drops counted <small>chance per kill × average stack, at current prices</small></h3><table><thead><tr><th>Item</th><th class="num">Per kill</th><th class="num" title="Per kill x kills an hour: how many you get in an hour on average. Under 1: a rare drop, shown apart from the steady gold">An hour</th><th class="num">Worth each</th><th class="num">Seen</th></tr></thead><tbody>
      ${d.drops.map((x) => `<tr class="row" data-item="${x.item_id}"><td>${itemLink(x.item_id, x.name)}${x.source === 'Everloot' ? ' <span class="flag warn" title="Rate from Everloot (uploaded by players, CC BY-SA 4.0): Wowhead Forever has none for this mob yet">Everloot</span>' : ''}${x.rare ? ' <span class="flag warn" title="Less than once an hour on average: not in the steady gold">rare</span>' : ''}${x.item_page ? ' <span class="pill" title="This rate comes from the item\'s own Wowhead Forever page (Dropped by), which counts more kills of this mob than the mob\'s page does: the bigger sample is used">item page</span>' : ''}${stackPill(x)}</td><td class="num">${num(x.per_kill, 3)}</td><td class="num">${x.per_hour === undefined ? '–' : num(x.per_hour, x.per_hour < 10 ? 1 : 0)}</td><td class="num">${money(x.value)}</td><td class="num">${num(x.count, 0)} of ${num(x.looted, 0)}</td></tr>`).join('')}</tbody></table>
      <p class="note">${d.own_page ? "From the mob's own Wowhead Forever page, read by hand: every item it dropped in Forever (gray items and gear too) and its coins." + (d.drops.some((x) => x.item_page) ? " A drop marked \"item page\" takes its rate from that item's own page instead, because it counts more kills of this mob (the pages are read on different days); \"Seen\" says how many." : '') :'Only items whose Wowhead Forever pages are read are counted (materials first); coins, gray items and gear are not, so a kill is worth more than this.'}</p>
      ${(d.pickpocket || []).length ? `<h3>Pick Pocket <small>what one pick gives in Forever, ${d.pickpocket_counted ? 'one pick before each kill, counted' : 'for a rogue: not counted'}</small></h3><table><thead><tr><th>Item</th><th class="num">Per pick</th><th class="num" title="Per pick x kills an hour (one pick before each kill)">An hour</th><th class="num">Worth each</th><th class="num" title="Picks that gave it, of the picks Wowhead counted">Seen</th></tr></thead><tbody>
      ${d.pickpocket.map((x) => `<tr class="row" data-item="${x.item_id}"><td>${itemLink(x.item_id, x.name)}${x.small ? ' <span class="flag warn" title="Fewer than 50 picks behind this rate: shown, not counted">small sample, not counted</span>' : x.rare ? ' <span class="flag warn" title="Less than once an hour on average: not in the steady gold">rare</span>' : ''}</td><td class="num">${num(x.per_pick, 3)}</td><td class="num">${num(x.per_hour, x.per_hour < 10 ? 1 : 0)}</td><td class="num">${money(x.value)}</td><td class="num">${num(x.count, 0)} of ${num(x.picked, 0)}</td></tr>`).join('')}</tbody></table>
      <p class="note">${d.pickpocket_own_page ? "From the mob's own Wowhead Forever page (its Pickpocketing tab)." : "Only items whose Wowhead Forever pages list this mob under \"Pick pocketed from\" are counted (the junkboxes' pages list 120 mobs each)."} A junkbox counts at what it holds (its own page). The coins a pick gives are not on any page the app reads, so they are not counted.</p>` : ''}`;
  }
  if (o.kind === 'farm_area') {
    const wait = Math.round((1 - (d.busy || 1)) * 60);
    const respawnText = (m) => m.respawn_min ? `${num(m.respawn_min, m.respawn_min < 10 ? 2 : 0)} min` : '–';
    html += `<div class="kv" style="margin-top:8px"><div>Where</div><div>${esc(d.zone)}, around ${num(d.centre[0], 1)}, ${num(d.centre[1], 1)} <span class="pill" title="Map coordinates of the area's centre (0 to 100 across the zone's map). A waypoint addon such as TomTom takes them as typed here">/way ${esc(d.zone)} ${num(d.centre[0], 1)} ${num(d.centre[1], 1)}</span></div>
      <div>Size</div><div>${num(d.radius, 0)} map units around that point <span class="pill">${num(d.spawn_points, 0)} spawn points of the mobs counted (QuestieDB, Forever)</span></div>
      <div>Kills an hour</div><div>${num(d.kills_per_hour, 0)} <span class="pill">shared between the mobs by their spawn points; each at its own pace (your setting, ${num(d.kills_setting, 0)} an hour, scaled by its health) and no faster than it comes back</span></div>
      ${wait > 0 ? `<div>Waiting</div><div>about ${num(wait, 0)} minutes of the hour <span class="pill">every mob here is at its respawn limit: a bigger pull or a second area nearby would fill it</span></div>` : ''}
      <div>Steady gold an hour</div><div>${money(d.steady_gph)} <span class="pill">from drops you get at least once an hour, coins and skins: the ranking uses this; your target is ${esc(moneyText(d.target || 1000000))} (Settings)</span></div>
      <div>Rare drops</div><div>${d.rare_gph ? `${money(d.rare_gph)} an hour on average <span class="pill">less than once an hour, so an hour often brings none</span>` : '<span class="pill">none: every drop counted comes at least once an hour</span>'}</div></div>
      <h3>Mobs counted <small>each from its Mob farming row: click one for its drops</small></h3><table><thead><tr><th>Mob</th><th>Level</th><th class="num" title="Its spawn points inside the circle (QuestieDB, Forever)">Spawn points</th><th class="num" title="How long it takes to come back: WoW Classic's database, as no Forever source has it (a guide)">Respawn</th><th class="num" title="Of its spawns, the share you get where others farm it too (a guess from Wowhead Forever's counts; Settings, Busy farms)">Yours</th><th class="num" title="Its share of your kills an hour, by its spawn points (fewer when others farm it too), and at most its spawn points x 60 / its respawn minutes">Kills an hour</th><th class="num">Per kill</th><th class="num">Gold an hour</th></tr></thead><tbody>
      ${d.mobs.map((m) => `<tr class="row" data-opp="${esc(m.key)}"><td>${npcLink(m.npc, m.name)}${m.doable ? '' : ` <span class="needs">${esc(m.needs || 'too high')}</span>`}${m.drops_partial ? ' <span class="pill" title="Only the drops whose Wowhead Forever item pages are read count for this mob: its own page is not read yet, so a kill is worth more than this">some drops</span>' : ''}</td><td>${esc(String(m.levels).replace(/^(\d+)-\1$/, '$1'))}</td><td class="num">${num(m.points, 0)}</td><td class="num" title="${esc(m.respawn_source || '')}">${respawnText(m)}</td><td class="num">${(m.share ?? 1) < 1 ? `<span class="flag warn" title="A busy farm: others get some of its spawns first (a guess from Wowhead Forever's counts)">${num(m.share * 100, 0)}%</span>` : 'all'}</td><td class="num">${num(m.kills, m.kills < 10 ? 1 : 0)}${m.capped ? ' <span class="flag warn" title="As many as its spawn points come back for: the rest of its share went to the other mobs">at its limit</span>' : ''}</td><td class="num">${money(m.value)}</td><td class="num">${money(m.gph)}</td></tr>`).join('')}</tbody></table>
      ${(d.chests || []).length ? `<h3>Chests here <small>not counted: they appear at a few of their spawn points at a time</small></h3><table><thead><tr><th>Chest</th><th class="num" title="Its spawn points inside the circle (QuestieDB, Forever): places one can appear, not how many are there">Spawn points</th><th class="num">Worth an opening</th></tr></thead><tbody>
      ${d.chests.map((c) => `<tr class="row" data-opp="${esc(c.key)}"><td>${objectLink(c.object, c.name)}</td><td class="num">${num(c.points, 0)}</td><td class="num">${money(c.value)}</td></tr>`).join('')}</tbody></table>` : ''}
      ${(d.nodes || []).length ? `<h3>Herbs and ore here <small>not counted: for a herbalist or a miner</small></h3><div class="kv">${d.nodes.map((n) => `<div>${n.kind === 'herb' ? 'Herbs' : 'Ore'}</div><div>${num(n.spots, 0)} spot${n.spots === 1 ? '' : 's'} <span class="pill" title="Places a node can appear (QuestieDB, Forever). Several kinds can share the same spots, so their numbers overlap">${esc(n.names.map((x) => `${x.name} ${x.points}`).join(', '))}</span></div>`).join('')}</div>` : ''}
      ${(d.others || []).length ? `<h3>Other mobs here <small>not counted: no Forever drop data for them yet</small></h3><table><thead><tr><th>Mob</th><th>Level</th><th class="num" title="Its spawn points inside the circle (QuestieDB, Forever)">Spawn points</th></tr></thead><tbody>
      ${d.others.map((x) => `<tr><td>${npcLink(x.npc, x.name)}</td><td>${esc(String(x.levels).replace(/^(\d+)-\1$/, '$1'))}</td><td class="num">${num(x.points, 0)}</td></tr>`).join('')}</tbody></table>
      <p class="note">If they are in your way they take kills too, and what they drop is not counted.</p>` : ''}
      <p class="note">${esc(d.source)}. The kills are spread by spawn points because you kill what is in front of you; travel inside the circle is not counted.</p>`;
  }
  if (o.kind === 'object_spot') {
    const zonesText = (d.zones || []).map((z) => `${esc(z.zone)}${z.spawns ? ` (${num(z.spawns, 0)})` : ''}${z.dungeon ? ' <span class="pill">dungeon</span>' : ''}`).join(', ');
    html += `<div class="kv" style="margin-top:8px"><div>Where</div><div>${zonesText || 'unknown'} <span class="pill" title="QuestieDB's Forever spawn points per zone (in brackets); a zone without a number is one Wowhead names for it where QuestieDB has none">spawn points</span></div>
      <div>Openings per hour</div><div>${d.opens_per_hour ? `${num(d.opens_per_hour, 0)} <span class="pill">${esc(d.pace_source)}</span>` : (d.what === 'dungeon' ? 'not worked out: a dungeon object comes once a run, so only the value per opening is shown' : 'not worked out: a chest appears at a few of its many spawn points at a time, so only the value per chest is shown')}</div>
      <div>Times opened in Forever</div><div>${num(d.opened, 0)} <span class="pill">${esc(d.source)}</span></div>
      <div>Worth</div><div>${money(o.profit_unit)} an opening</div>
      <div>Wowhead</div><div>${objectLink(d.object, d.name)} <span class="pill">object ${+d.object}; its counts read ${esc(d.read || '?')}</span></div></div>
      <h3>What one opening gives <small>chance per opening × average stack, at current prices</small></h3><table><thead><tr><th>Item</th><th class="num">Per opening</th>${d.opens_per_hour ? '<th class="num" title="Per opening x openings an hour: how many you get in an hour on average">An hour</th>' : ''}<th class="num">Worth each</th><th class="num" title="Openings that gave it, of all the openings Wowhead counted on that page">Seen</th></tr></thead><tbody>
      ${(d.contents || []).map((x) => `<tr class="row" data-item="${x.item_id}"><td>${itemLink(x.item_id, x.name)}${x.item_page ? ' <span class="pill" title="This rate comes from the item\'s own Wowhead Forever page (Contained in), which counts more openings of this object than the object\'s page does: the bigger sample is used">item page</span>' : ''}${stackPill(x)}</td><td class="num">${num(x.per_open, 3)}</td>${d.opens_per_hour ? `<td class="num">${num(x.per_hour, x.per_hour < 10 ? 1 : 0)}</td>` : ''}<td class="num">${money(x.value)}</td><td class="num">${num(x.count, 0)} of ${num(x.opened, 0)}</td></tr>`).join('')}</tbody></table>
      <p class="note">${d.own_page ? "From the object's own Wowhead Forever page, read by hand: every item it gave in Forever." : "Only items whose Wowhead Forever pages are read are counted (materials first): the object's own page is not read yet, so coins and other items it gives are not, and an opening is worth at least this."} Each item counts at what it is worth to you (the AH after the cut, a vendor, or a recipe), and only for as many as the market takes a day; the rest at the next best price.</p>`;
  }
  if (o.kind === 'realm_dip') {
    html += `<div class="kv" style="margin-top:8px"><div>Lowest listing</div><div>${money(d.min_buyout)}</div><div>Realm market</div><div>${money(d.realm_market)}</div><div>Region market</div><div>${money(d.region_market)}</div><div>Region avg sale</div><div>${money(d.region_sale)}</div><div>Relist at</div><div>${money(d.relist_at)}</div></div>`;
  }
  return html;
}
const pct = (v) => (v === null || v === undefined) ? '–' : (v * 100).toFixed(v < 0.01 ? 2 : 1) + '%';
function fishingDetail(o) {
  const d = o.detail || {};
  const has = (v) => v !== null && v !== undefined;
  const src = (d.confirmed_by || []).length ? `<span class="flag good">confirmed in Forever by ${esc(d.confirmed_by.join(' and '))}</span>`
    : (d.forever ? '<span class="flag warn">Forever data, small sample</span>' : '<span class="flag bad">Classic WoW 1.12 table, not confirmed in Forever</span>');
  let h = `<div class="kv" style="margin-top:8px">
    <div>Sources</div><div>${esc((d.sources || []).join(' + '))} ${src}</div>
    ${d.forever ? `<div>Classic table used</div><div>${d.classic_spot ? `${esc(d.classic_spot)} <span class="pill">only while Forever data is thin: weighs ${(100 - d.weight * 100).toFixed(0)}%</span>` : '<span class="pill">none (no Classic table matches what is caught here in Forever)</span>'}</div>` : ''}
    ${d.subzones && d.subzones.length ? `<div>Where</div><div>${esc(d.subzones.join(', '))}</div>` : ''}
    <div>Worth per catch</div><div>${money(d.value_per_catch)} ${has(d.classic_value) ? `<span class="pill">Classic table: ${money(d.classic_value)}</span>` : ''} ${has(d.observed_value) ? `<span class="pill">Forever catches: ${money(d.observed_value)}</span>` : ''}</div>
    <div>Your catches here</div><div>${d.casts ? `${d.casts} casts, ${d.caught} caught, ${d.got_away} got away` : (d.caught ? `${d.caught} caught` : 'none logged yet')}${d.forever && !d.own_logs_used ? ' <span class="pill">used for your pace and got-away rate, not drop rates (Settings)</span>' : ''}</div>
    ${(d.pool_loot || []).length ? `<div>Pool loot</div><div>${pct(d.pool_share)} of Forever catches here were pool loot (${d.pool_loot.slice(0, 4).map((f) => esc(f.name)).join(', ')}). ${d.pools_counted ? 'Counted in gold/hour (Settings).' : `Not counted, because pools have to be found first. If you fish every pool you pass: ${money(d.value_with_pools)} per catch${d.gph_with_pools ? `, about ${money(d.gph_with_pools)}/hour before the time spent finding them` : ''}.`}</div>` : ''}
    ${d.wowhead_fished ? `<div>Wowhead Forever</div><div>${num(d.wowhead_fished, 0)} catches in this zone <span class="pill">read by hand ${esc(d.wowhead_checked)}</span> <a href="${esc(d.wowhead_url)}" target="_blank" rel="noopener">source</a></div>` : ''}
    <div>Zone skill (Classic)</div><div>${d.zone_skill ?? 'unknown'} · you: ${d.your_skill} <span class="pill">${d.skill_bonus ? `your skill + ${d.skill_bonus}: ` : 'no bonus: '}${esc(d.skill_bonus_from || '')}</span></div>
    ${d.lure ? `<div>Lure</div><div>${d.lure.used ? `${esc(d.lure.name)} (+${d.lure.bonus}) used here: ${num(d.lure.per_hour, 0)} an hour at ${money(d.lure.each)} each = ${money(d.lure.cost_per_hour)} an hour, taken off the gold per hour <span class="pill">${money(d.lure.gph_with)}/h with it, ${money(d.lure.gph_without)}/h without</span>` : `${esc(d.lure.name)} not worth it here <span class="pill">${d.lure.gph_with > d.lure.gph_without ? '' : `${money(d.lure.gph_with)}/h with it (after ${money(d.lure.cost_per_hour)}/h of lures), ${money(d.lure.gph_without)}/h without`}</span>`} <span class="pill">price: ${esc(d.lure.price_source)}</span></div>` : ''}
    <div>Fish kept when hooked</div><div>${pct(d.keep)} <span class="pill">${esc(d.keep_source)}</span></div>
    <div>Catches per hour</div><div>${num(d.catches_per_hour, 0)} <span class="pill">${esc(d.pace_source === 'setting' ? `${d.casts_per_hour} casts/hour setting` : d.pace_source)}</span></div>
    ${has(d.coverage) && d.coverage < 0.9 ? `<div>Classic table</div><div class="needs">explains only ${pct(d.coverage)} of catches here; the rest is unknown</div>` : ''}
    ${!o.doable ? `<div>If you had the skill</div><div>${money(d.gph_if_skilled)}/hour</div>` : ''}
  </div>`;
  if ((d.new_in_forever || []).length) h += `<div class="panel">New in Forever here (not in the Classic tables or pools): ${d.new_in_forever.map((f) => `${itemLink(f.item_id, f.name)} ×${f.count}`).join(', ')}</div>`;
  if ((d.classic_missing || []).length) h += `<div class="panel">Classic says these are common here, but you haven't caught any: ${d.classic_missing.map((f) => `${itemLink(f.item_id, f.name)} (${pct(f.classic_share)})`).join(', ')}</div>`;
  if (d.wowhead_check) h += `<div class="pill">Wowhead Forever check ${esc(d.wowhead_check.checked || '')}: ${esc((d.wowhead_check.zones || []).join(', '))}${d.wowhead_check.note ? ' · ' + esc(d.wowhead_check.note) : ''}</div>`;
  h += `<h3>Fish <small>share per catch</small></h3><table><thead><tr><th>Fish</th><th class="num">Classic</th><th class="num">Forever</th><th class="num">Used</th><th class="num">Worth each</th><th>Notes</th></tr></thead><tbody>
    ${(d.fish || []).map((f) => `<tr class="row" data-item="${f.item_id}"><td>${itemLink(f.item_id, f.name)}</td><td class="num">${pct(f.classic_share)}</td><td class="num">${has(f.observed_share) ? `${pct(f.observed_share)} <span class="pill" title="your catches / Wowhead Forever">${f.count}${f.wowhead_count ? ' / ' + num(f.wowhead_count, 0) : ''}</span>` : '–'}</td><td class="num">${pct(f.share)}</td><td class="num">${money(f.value)}</td>
      <td>${f.quest ? '<span class="flag">quest item</span>' : ''}${f.seasonal ? `<span class="flag" title="Classic season schedule">${esc(f.seasonal)}${f.in_season === false ? ' (out of season)' : (f.in_season ? ' (in season)' : '')}</span>` : ''}${(f.pools || []).length ? `<span class="flag" title="${esc(f.pools.join(', '))}">from pools</span>` : ''}</td></tr>`).join('')}</tbody></table>`;
  return h;
}
function mobTarget(rows) {
  // the user's target for an hour of mob farming (Settings, 100g): how many farms reach it from steady drops alone
  const target = (STATE.settings.farm_target_gold ?? 100) * 10000;
  const hourly = rows.filter((o) => o.gph !== null && o.gph !== undefined && o.doable && (o.detail || {}).steady_gph);
  if (!hourly.length) return '';
  const best = hourly.reduce((a, b) => (b.detail.steady_gph > a.detail.steady_gph ? b : a));
  const reach = hourly.filter((o) => o.detail.steady_gph >= target);
  return `<p class="note">Your target: ${esc(moneyText(target))} an hour from steady drops (Settings). ${reach.length ? `${reach.length} farm${reach.length > 1 ? 's' : ''} you can do now reach${reach.length > 1 ? '' : 'es'} it (marked "reaches your target").` : `None you can do now reaches it yet: the best steady farm is ${esc(farmName(best))} at ${esc(moneyText(best.detail.steady_gph))} an hour (${Math.round(100 * best.detail.steady_gph / target)}% of it).`} The figures use ${num(STATE.settings.kills_per_hour || 60, 0)} kills an hour (Settings): if you kill faster, a farm earns more, but only up to what the market takes a day (your share of the region's sales); loot beyond that counts at a vendor's price.</p>`;
}
const farmName = (o) => String(o.title || '').replace(/^Kill /, '');
function openOpp(o) { if (!o) return; if (['fishing_zone', 'fishing_spot', 'skin_spot', 'herb_spot', 'mine_spot', 'mob_spot', 'object_spot', 'farm_area'].includes(o.kind)) { openDrawer(oppDetail(o)); wireDrawer(); return; } openItem(o.item_id, o); }

function spark(hist) {
  const pts = hist.filter((h) => h.min_buyout || h.market);
  if (pts.length < 2) return '<div class="hint">Price history builds up with every TSM scan (about hourly).</div>';
  const W = 700, H = 120, t0 = pts[0].ts, t1 = pts[pts.length - 1].ts;
  const vals = pts.flatMap((p) => [p.min_buyout, p.market, p.region_market].filter(Boolean));
  const lo = Math.min(...vals), hi = Math.max(...vals) || 1;
  const x = (t) => 6 + (W - 12) * (t - t0) / Math.max(1, t1 - t0), y = (v) => H - 8 - (H - 16) * (v - lo) / Math.max(1, hi - lo);
  const line = (k, color) => `<polyline fill="none" stroke="${color}" stroke-width="2" points="${pts.filter((p) => p[k]).map((p) => `${x(p.ts).toFixed(1)},${y(p[k]).toFixed(1)}`).join(' ')}"/>`;
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${line('region_market', '#6b7280')}${line('market', '#6ea8fe')}${line('min_buyout', '#e8c060')}</svg>
    <div class="legend"><span style="color:#e8c060">● lowest listing</span><span style="color:#6ea8fe">● realm market</span><span style="color:#9ca3af">● region market</span><span class="pill">${money(lo)} – ${money(hi)}</span></div>`;
}

// Checklist B3 (the user, 2026-12-10): deposits lost on listings that don't sell, buying a day's worth of an ingredient,
// and when a recipe you don't know yet pays back. Every number says where it comes from.
const depositText = (dep, per) => {
  if (!dep.measured) return `not counted yet <span class="pill" title="What a listing's deposit costs in Forever is in the game's code, not in any file the app can read, so the app asks your game: open the auction house once with Gold Ever After 1.6.12 or newer (it asks the game for the deposit on each kind of item in your bags; nothing is posted), then /reload. Until then no deposit is counted anywhere.">deposit not measured yet</span>`;
  const rate = dep.sale_rate ? `${num(dep.sale_rate * 100, 0)}% of listings sell (TSM, the whole region)` : 'no sale rate recorded (taken as 1 in 2)';
  return `${money(dep.lost)}${per > 1 ? ` for ${num(per, 0)} (about ${money(dep.lost_each)} a sale)` : ' a sale'} <div class="hint">A ${dep.hours}-hour listing costs a ${money(dep.each)} deposit${dep.own_item ? ' (your game\'s own figure for this item)' : ' (your game\'s rule: a share of what a vendor pays for it)'}. It comes back when the item sells and is lost when the listing expires or is cancelled. ${rate}, so a sale takes about ${num(dep.listings_per_sale, 1)} listings, and the ${num(dep.listings_per_sale - 1, 1)} before it lose their deposit. Already taken off what it sells for.</div>`;
};
const bulkHint = (m) => !m.bulk ? '' : `<div class="hint">${num(m.bulk.units, 1)} a day of ${num(m.bulk.listed, 0)} listings on your realm: about ${money(m.bulk.each)} each on average <span class="pill">estimate</span>${m.bulk.deep ? ' <span class="pill flag" title="More than the cheapest 15% of the listings: TSM says nothing about the prices beyond them, so this is a floor">beyond the cheap listings</span>' : ''}</div>`;
const paybackText = (lp, o) => {
  if (!lp) return '';
  if (lp.known) return '<div class="hint">You know it (TSM\'s recipe list for your character).</div>';
  const who = lp.known === false ? 'TSM\'s recipe list for your character doesn\'t have it.' : `TSM has no recipe list for your ${esc(o.profession || '')} (open the profession once in game with TSM installed); if you know it already, ignore this.`;
  if (lp.cost === null || lp.cost === undefined) return `<div class="hint">${who} No gold price: it only drops or comes from a quest, so when it pays back isn't known.</div>`;
  if (!lp.crafts) return `<div class="hint">${who} At this profit it never pays back its ${money(lp.cost)}.</div>`;
  return `<div class="hint">${who} Pays back its ${money(lp.cost)} after ${num(lp.crafts, 1)} crafts${lp.pays_back_days ? `, about ${num(lp.pays_back_days, 1)} days at ${num(o.units_day, 2)} a day` : ''}. ${lp.known === false ? `Over the first ${num(lp.days, 0)} days that is ${money(lp.week_daily)} a day after its price: Top picks take its price off this way (Settings; "Why it's ranked here").` : 'Top picks don\'t count its price, since TSM can\'t say whether you know it.'}</div>`;
};
// disenchanting: TSM's disenchant table first (the user, 2026-12-07), else Wowhead Forever counts where the item's
// page is read, else (no TSM) ForeverRecipes' WoW Classic reference table; estimates are never a Top pick
const deMats = (de) => de.mats.map((m) => de.forever
  ? `${itemLink(m.item_id, m.name)} ${num(m.per_de, m.per_de < 1 ? 2 : 1)} a disenchant (in ${num(m.count, 0)} of ${num(m.outof, 0)}, ${money(m.each)} each)`
  : `${itemLink(m.item_id, m.name)} ${m.min === m.max ? m.min : `${m.min}-${m.max}`} (${num(m.chance * 100, 0)}%, ${money(m.each)} each)`).join(', ');
const dePill = (de) => de.forever
  ? `<span class="pill" title="${esc(de.source)}: what players got from each disenchant in WoW: Forever${de.small_sample ? '. Fewer than 50 disenchants: the results can be off' : ''}">Wowhead Forever${de.small_sample ? ', few seen' : ''}</span>`
  : de.source_kind === 'tsm'
    ? `<span class="pill" title="${esc(de.source)}: an estimate, nearly the same as WoW Classic's table, not counted Forever results">TSM estimate</span>`
    : `<span class="pill" title="${esc(de.source || 'WoW Classic table (ForeverRecipes), an estimate')}">Classic table</span>`;
const deWho = (de) => `<div class="hint">Needs Enchanting ${de.skill} (estimated, WoW Classic rule). ${de.enchanter ? `${esc(de.enchanter)} has ${de.enchanter_skill}${de.can ? ': can do it now (mail it there).' : '.'}` : 'None of your characters has Enchanting.'} ${de.forever ? `The results are WoW: Forever counts: ${esc(de.source)}.` : de.source_kind === 'tsm' ? 'The results and chances are TSM\'s disenchant table (its Forever section): an estimate, nearly the same as WoW Classic\'s, not counted Forever results.' : 'The results and chances are WoW Classic reference data (ForeverRecipes calls them provisional estimates), not Forever data.'}</div>`;
// The item's details: what opening it gives (checklist B4), from where, its coins and lock; the quests it is for.
function openBlock(v) {
  if (!v || !v.openable) return '';
  const rows = (v.contents || []).map((c) => `<tr class="row" data-item="${c.item_id}"><td>${itemLink(c.item_id, c.name)}</td><td class="num">${num(c.per_open, 3)}</td><td class="num">${money(c.value)}</td><td>${c.source === 'your openings' ? `<span class="flag warn" title="From the ${num(c.opened, 0)} you opened yourself (ForeverMoneyBridge): no Wowhead Forever count has this item yet, so it is a small sample">your ${num(c.opened, 0)} opening${c.opened === 1 ? '' : 's'}</span>` : `<span class="pill" title="Wowhead Forever: how many of the box's openings gave it, of ${num(c.opened, 0)} counted">Wowhead Forever, ${num(c.opened, 0)} opened</span>`}</td></tr>`).join('');
  const open = (v.channels || {}).open;
  const coins = v.coins ? `<div>Coins inside</div><div>${money(v.coins[0])} to ${money(v.coins[1])} <span class="pill" title="Wowhead Forever doesn't list the coins inside a box, so this is WoW Classic's range (its database, cMaNGOS): shown, not added to the value">WoW Classic, not counted</span></div>` : '';
  const lock = (v.flags || []).includes('locked') ? `<div>Locked</div><div>${v.lock_skill != null ? `needs Lockpicking ${num(v.lock_skill, 0)}` : 'needs Lockpicking or a key'} <span class="pill" title="The skill its lock asks for, from the game's own Lock table: a rogue picks it (Pick Lock), or a key opens it">the game's Lock table</span></div>` : '';
  const unknown = (v.flags || []).includes('contents_unknown');
  return `<h3>Open it <small>what one opening gives in Forever, at what each is worth to you</small></h3><div class="kv">
      <div>Worth opened</div><div>${open !== undefined ? `${money(open)} an opening${v.channel === 'open' ? ' <span class="pill">its best use</span>' : ''}` : (unknown ? 'not known: what it contains in Forever is not read yet' : '–')}</div>
      ${v.contents_source ? `<div>Counts from</div><div>${esc(v.contents_source)} ${flagHtml((v.flags || []).filter((f) => ['contents_partial', 'contents_own'].includes(f)))}</div>` : ''}
      ${coins}${lock}</div>
    ${rows ? `<table><thead><tr><th>Item</th><th class="num" title="How many an opening gives on average: how often it came out x its average stack">Per opening</th><th class="num" title="What one is worth to you: the AH after the cut, a vendor, or a recipe">Worth each</th><th title="Where the count comes from: Wowhead Forever first; your own openings only for items no Wowhead Forever count has">From</th></tr></thead><tbody>${rows}</tbody></table>` : ''}`;
}
function questBlock(v) {
  const qs = (v && v.quests) || [];
  if (!qs.length) return '';
  const items = (list) => list.map((i) => `${i.count > 1 ? i.count + 'x ' : ''}${itemLink(i.item_id, i.name)} <span title="What it is worth to you today">${money(i.value)}</span>`).join(', ');
  const rows = qs.map((q) => `<tr><td><a href="https://www.wowhead.com/forever/quest=${q.quest}" target="_blank" rel="noopener">${esc(q.name)}</a></td>
      <td>${q.starts && !q.needs ? 'starts it' : `needs ${num(q.needs, 0)}`}</td>
      <td>${[q.money ? money(q.money) : '', q.max_level_money ? `${money(q.max_level_money)} more at level 60` : ''].filter(Boolean).join(', ') || '–'}</td>
      <td>${q.items.length ? items(q.items) : ''}${q.choice.length ? `${q.items.length ? '; ' : ''}one of: ${items(q.choice)}` : ''}${!q.items.length && !q.choice.length ? '–' : ''}</td>
      <td>${q.repeatable ? '<span class="pill" title="WoW Classic marks this quest as one you can do again">can be repeated</span>' : '<span class="pill" title="A quest pays once per character">once</span>'}</td></tr>`).join('');
  return `<h3>Quests it is for <small>what each pays, once per character: shown, never added to its value</small></h3>
    <div class="tablewrap"><table><thead><tr><th title="The quest, in Forever's own quest list (QuestieDB); opens on Wowhead">Quest</th><th title="How many of this item the quest asks for, or whether this item starts it">Asks</th><th title="Gold the quest pays, and the gold paid on top at level 60 (instead of experience): WoW Classic's figures">Gold</th><th title="Reward items (and a choice of one), each at what it is worth to you today">Items</th><th title="Whether the quest can be done again">How often</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="note">The rewards are WoW Classic's (its database, cMaNGOS): Wowhead pages the app reads don't list them, and Forever may pay differently. A quest pays once per character, so its reward is never counted as what the item is worth, in your bags or per kill.</p>`;
}
async function openItem(id, opp) {
  openDrawer('<div class="empty">Loading…</div>');
  const it = await api('/api/item?id=' + id);
  const p = it.prices || {};
  const farm = (STATE.settings.farm_rates || {})[id] ?? '';
  const watching = (STATE.settings.watchlist || []).includes(id);
  let html = `<h2>${itemLink(it.id, it.name, it.quality)} <small>${esc(it.category)} · item ${it.id}</small></h2>
    <div class="controls"><a class="btn" href="${it.wowhead}" target="_blank" rel="noopener">Open on Wowhead (comments, tips)</a>
    <button class="btn" id="watch">${watching ? 'Stop watching' : 'Watch price'}</button> <button class="btn" id="to-market">Market chart</button>
    <label class="chk">I gather <input type="number" id="farmrate" value="${farm}" placeholder="—"> per hour</label> <button class="btn" id="saverate">Save</button></div>
    ${it.tip ? `<div class="panel">💡 ${esc(it.tip.summary || '')}${it.tip.source ? `<div class="pill">from ${esc(it.tip.source)}</div>` : ''}</div>` : ''}
    ${opp ? oppDetail(opp) : ''}
    <h3>Prices on your realm</h3><div class="kv">
      <div>Realistic sale price</div><div>${money(it.ah_sell)} <span class="pill">${esc(it.ah_sell_source || '')}</span> ${flagHtml(it.ah_sell_flags)}</div>
      <div>Lowest listing</div><div>${money(p.minBuyout)} (${num(p.numAuctions || 0, 0)} listings)</div>
      <div>Realm market value</div><div>${money(p.marketValue)} <span class="pill">14-day listing average</span></div>
      <div>Realm 60-day</div><div>${money(p.historical)}</div>
      <div>Region market / 60-day</div><div>${money(p.regionMarketValue)} / ${money(p.regionHistorical)}</div>
      <div>Region avg sale price</div><div>${money(p.regionSale)} <span class="pill">TSM users' sales</span></div>
      <div>Region sold/day · sale rate</div><div>${num(p.regionSoldPerDay)} · ${p.regionSalePercent !== undefined ? (p.regionSalePercent * 100).toFixed(1) + '%' : '–'}</div>
      <div>Vendor pays</div><div>${money(it.vendor_sell)}</div>
      ${it.vendor_price ? `<div>Vendor sells for</div><div>${money(it.vendor_price)}</div>` : ''}
      ${it.best_use ? `<div>Best crafting use</div><div>${money(it.best_use.value)} each via ${esc(it.best_use.profession)}: ${esc(it.best_use.recipe)}${it.best_use.doable ? '' : ' <span class="pill">(you can\'t yet)</span>'}${it.best_use.capped ? `<div class="hint" style="margin:2px 0 0">That is what buying one costs on your realm's AH. The craft would make ${money(it.best_use.margin)} from each, but one you have only saves you buying one, so that profit is on the craft's own row (Crafting tab).</div>` : ''}</div>` : ''}
      <div>Required level · item level</div><div>${it.req_level ?? '–'} · ${it.item_level ?? '–'}</div>
      ${it.disenchant ? `<div>Disenchant it ${dePill(it.disenchant)}</div><div>about ${money(it.disenchant.value)} each: ${deMats(it.disenchant)}${deWho(it.disenchant)}</div>` : ''}
    </div>${spark(it.history)}${openBlock(it.value)}${questBlock(it.value)}`;
  if (it.opportunities.length && !opp) html += `<h3>Ways to make money with it</h3>${oppTable(it.opportunities, {cols: ['title', 'profit_unit', 'roi', 'daily', 'flags'], export: false})}`;
  if (it.vendors.length) html += `<h3>Sold by <small>your faction</small></h3><table><tbody>${it.vendors.slice(0, 15).map((v) => `<tr><td>${npcLink(v.npc, v.name)}</td><td>${esc(v.zone)}</td><td>${v.coords ? v.coords.map((c) => (+c).toFixed(1)).join(', ') : ''}</td><td>${v.stock ? 'limited: ' + v.stock : ''}</td></tr>`).join('')}</tbody></table>`;
  if ((it.fished_in || []).length) html += `<h3>Where to catch it <small>share per catch; Classic rows are unconfirmed in Forever</small></h3><table><tbody>${it.fished_in.map((f) => `<tr><td>${esc(f.title)}</td><td class="num">${pct(f.share)}</td><td>${f.count ? `<span class="pill">you caught ${f.count}</span>` : ''}${flagHtml(f.flags.filter((x) => ['classic_unconfirmed', 'wowhead_forever', 'forever_only', 'seasonal', 'forever_change'].includes(x)))}</td><td class="pill">zone skill ${f.zone_skill ?? '?'}</td></tr>`).join('')}</tbody></table>`;
  if (it.drops.length) html += `<h3>Dropped by <small>NPCs from QuestieDB Forever; drop % is Wowhead <b>Classic</b> data bundled with QuestieDB, Forever may differ</small></h3><table><tbody>${it.drops.slice(0, 20).map((d) => `<tr><td>${npcLink(d.npc, d.name)}</td><td>${esc(d.zone)}</td><td>lvl ${esc(d.level)}</td><td class="num">${d.rate ? d.rate.toFixed(1) + '%' : ''}</td></tr>`).join('')}</tbody></table>`;
  if (it.objects.length) html += `<h3>Found in</h3><table><tbody>${it.objects.map((o) => `<tr><td>${esc(o.name)}</td><td>${esc(o.zone)}</td></tr>`).join('')}</tbody></table>`;
  if (it.made_by.length) html += `<h3>Made by</h3><table><tbody>${it.made_by.map((r) => `<tr><td>${esc(r.profession)}</td><td>${esc(r.name)}${r.count !== 1 ? ' ×' + r.count : ''}</td><td>${r.mats.map((m) => `${m.count}× ${itemLink(m.item_id, m.name)}`).join(', ')}</td><td class="pill">${r.thresholds ? r.thresholds.join('/') : ''}</td></tr>`).join('')}</tbody></table>`;
  if (it.used_in.length) html += `<h3>Used in <small>${it.used_in.length} recipes</small></h3><table><tbody>${it.used_in.slice(0, 30).map((r) => `<tr class="row" data-item="${r.product_id}"><td>${esc(r.profession)}</td><td>${r.count}× → ${itemLink(r.product_id, r.product)}</td></tr>`).join('')}</tbody></table>`;
  openDrawer(html);
  $('#to-market').onclick = () => { sessionStorage.setItem('marketItem', id); TAB = 'market'; localStorage.setItem('tab', TAB); $('#drawer').classList.add('hidden'); render({enter: true}); };
  $('#watch').onclick = async () => {
    const wl = new Set(STATE.settings.watchlist || []); watching ? wl.delete(id) : wl.add(id);
    await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({watchlist: [...wl]})});
    await loadState(); toast(watching ? 'No longer watching' : 'Watching: you\'ll get an alert on big price moves'); openItem(id, opp);
  };
  $('#saverate').onclick = async () => {
    const rates = {...(STATE.settings.farm_rates || {})}; const v = $('#farmrate').value;
    if (v === '') delete rates[id]; else rates[id] = +v;
    await api('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({farm_rates: rates})});
    toast('Saved your gather rate; gold/hour will update');
  };
  wireDrawer();
}
function wireDrawer() {
  document.querySelectorAll('#drawer-body tr.row[data-item]').forEach((tr) => tr.onclick = (e) => { if (!e.target.closest('a')) openItem(+tr.dataset.item); });
  // a farm area's mobs and chests open their own rows (fetched by key: they may not be on any table shown yet)
  document.querySelectorAll('#drawer-body tr.row[data-opp]').forEach((tr) => tr.onclick = async (e) => {
    if (e.target.closest('a')) return;
    const k = tr.dataset.opp, o = ROWS[k] || (await api(`/api/opps?key=${encodeURIComponent(k)}&limit=1`))[0];
    if (o) { ROWS[k] = o; openOpp(o); }
  });
}

// ---------- live updates ----------
function connect() {
  const es = new EventSource('/api/stream');
  es.addEventListener('update', async (e) => {
    const data = JSON.parse(e.data);
    const rb = $('#refresh-now'), refreshed = rb.disabled;
    if (refreshed) { rb.disabled = false; rb.textContent = 'Refresh now'; }
    await loadState();
    if (refreshed) toast(refreshMessage());
    if (!['settings', 'search'].includes(TAB)) render();
    (data.events || []).forEach((ev) => {
      toast(ev.text);
      if (ev.important && window.Notification && Notification.permission === 'granted') new Notification('WoW Forever Money', {body: ev.text});
    });
  });
  es.addEventListener('tick', async () => { await loadState(); });
  es.onerror = () => { $('#status').textContent = 'Lost connection to the app. Is it still running?'; };
}

// After "Refresh now": prices come from the TSM app's sync; bags, gold and professions only update when the addons save,
// which happens on /reload or logout in game. Say when that last happened and recommend a /reload when it's been a while.
const RELOAD_AFTER_MIN = 10;
function refreshMessage() {
  const f = (n) => (STATE.freshness || []).find((x) => x.name === n) || {};
  const saved = Math.max(f('inventory').file_time || 0, f('profile').file_time || 0);
  const tsm = f('tsm');
  const prices = `Prices are from TSM's last download (${tsm.data_time ? ago(tsm.data_time) : 'unknown'}; the TSM desktop app updates them about hourly).`;
  if (!saved) return `Refreshed. ${prices} Your bags and gold aren't read yet: they need Syndicator or ForeverMoneyBridge, saved by a /reload in game.`;
  const mins = (Date.now() / 1000 - saved) / 60;
  return mins > RELOAD_AFTER_MIN
    ? `Refreshed. Your bags, gold and professions were last saved in game ${ago(saved)}: type /reload in game to save them now, then refresh again. ${prices}`
    : `Refreshed. Your bags, gold and professions were saved in game ${ago(saved)}. ${prices}`;
}

$('#refresh-now').onclick = async () => {
  const b = $('#refresh-now'); b.disabled = true; b.textContent = 'Refreshing...';
  try { await api('/api/refresh', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}); } catch (e) { toast('Refresh failed: ' + e.message); }
  setTimeout(() => { b.disabled = false; b.textContent = 'Refresh now'; }, 4000);
};
document.querySelectorAll('#tabs button').forEach((b) => b.onclick = () => { TAB = b.dataset.tab; localStorage.setItem('tab', TAB); render({enter: true}); });
(async () => { await loadState(); await render({enter: true}); connect(); })();
