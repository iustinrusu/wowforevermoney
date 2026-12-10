# Costs the profits don't count yet (checklist B3)

Status: **decided and built** (2026-12-10). The user: "Yes, as proposed", every recommended option in "Decisions for
you" below. What was built, and Claude's choices within it, are in `docs/PROJECT_LOG.md` (Decisions, 2026-12-10). The
proposal is kept as written. All numbers come from the user's data on 2026-12-10 (TSM
Forever-EU, the active character, 80g, market share 20%, AH cut 5%).

Today a row's profit is: what the product sells for on your realm's AH after the 5% cut, minus the ingredients at the
cheapest of vendor and lowest AH listing. Four costs are left out, and the page says so ("Not in the cost, as in the
profits: AH deposits, listings that don't sell, a recipe's own price ...").

| Cost | What a Forever source says | Proposed method | How much it changes today's top rows |
|---|---|---|---|
| 1. AH deposit | Forever's client table: faction AH deposit rate 5, cut 5% (Blackwater 25 and 15%). The size per listing duration has to come from the game | Measure it in game (addon), then count it | On its own, nothing: the deposit comes back when the item sells |
| 2. Listings that don't sell | TSM's region sale rate (`regionSalePercent`) | Expected lost deposits per sale = deposit x unsold listings per sale | Large on armour crafts, if the reported 24 h rate holds: Chimeric Vest and Ironfeather Leggings become losses, Blue Suede Bracers and Warbear Woolies drop to almost nothing |
| 3. Buying several of an ingredient | TSM gives only the lowest listing, the number of listings and the average of the cheapest 15-30% (`marketValueRecent`) | Estimate, labelled: the price rises from the lowest listing toward that average as you buy into the stock | Small for most rows: +0 to 73s a craft |
| 4. Recipe learning cost | Trainer fees (SkillUpForever, Classic database), patterns (TSM, vendors) | A payback line on every row, and Top picks ranked by the first week's gold after the cost | Blue Suede Bracers (30g pattern) takes 8 days to pay back; others pay back within a day or two |

## 1. AH deposits

**What we know, Forever sources only:**
- Forever's own client table `AuctionHouse` (wago.tools, build 1.60.1.71346): the faction auction houses have
  DepositRate 5 and ConsignmentRate 5. The ConsignmentRate is the AH cut, so Forever's own data confirms the 5% cut
  the app already uses. The neutral Blackwater AH has 25 and 15%. These numbers are the same in
  Classic Era 1.15.9 and in retail 12.1.7, which use different listing times. So the table gives a rate, not what a
  listing costs: the duration multiplier is in the game's code.
- TSM's Forever code (`LibTSMWoW/Source/API/AuctionHouse.lua`, `AuctionHouseWrapper.lua`): listing times on Forever
  are **2, 8 and 24 hours**. TSM has no deposit formula: it asks the game (`C_AuctionHouse.CalculateItemDeposit`,
  `CalculateCommodityDeposit`) each time. TSM's saved data records expired and cancelled listings but no deposits.
- Forever news (Icy Veins, 8 and 12 Nov 2026): at launch every listing cost at least 1 silver. Blizzard changed the
  minimum to 1 copper with the weekly maintenance of 17 November.
- Guides (not checked, and they say it is the WoW Classic rule): 5% of the item's vendor price for 2 hours, 20% for 8,
  60% for 24. The deposit comes back when the item sells. It is lost when the listing expires or is cancelled.
  **Not used as fact:** this is the Classic formula, which the project's rules say never to assume.

**Proposed method:** ForeverMoneyBridge measures the real deposit in game (addon 1.6.12):
- Whenever the AH is open, it asks the game for the deposit on each item in your bags at 2, 8 and 24 hours. This is
  the same call TSM makes, and nothing is posted.
- From every "Auction successful" mail (`GetInboxInvoiceInfo`), it records the deposit refunded and the cut taken.
  This confirms on Forever that the deposit comes back on a sale and that the cut is 5%.
- The app works out the deposit's share of the vendor price for each listing time and checks it is the same on
  every measured item. A measured item uses its own number, every other item the share. This is re-checked after
  every patch, like the in-game vendor price checks.

The deposit is based on the vendor price, so it only matters for items with a high vendor price: armour, weapons,
some recipes. Trade goods have tiny vendor prices.

**Open questions:**
- Which listing time should profits assume? Proposed: **24 hours**, as a setting. It is the longest and the most
  likely to sell. TSM's sale rate doesn't separate listing times.
- Until the addon has measured it: count nothing and say "deposit not measured yet", or use the guides' 5/20/60%
  labelled "WoW Classic rule, not checked in Forever"? See the effect below: this one number moves hundreds of rows.
  A quicker way: at the AH, put any item in the sell slot and read the deposit for 2, 8 and 24 hours (with the
  item's vendor price, one item tells us the rule).

## 2. Listings that don't sell

**Source:** TSM's region sale rate (`regionSalePercent`): the share of TSM users' listings in Forever-EU that sold.
The app already uses it for "slow to sell" and for the time a craft takes (reposts).

**Proposed method:** if r of every listing sells, a sale takes 1/r listings on average, so 1/r - 1 of them expire
unsold and lose their deposit. Lost per sale = deposit x (1/r - 1). This uses the same cap as the time estimate: at
most 5 listings per sale. Below a 10% sale rate a row is already "hard to sell" and kept out of suggestions.
- The relisting time is already in each row's minutes.
- A lower price after an undercut is already shown as the "at usual" line.

So this adds only the lost deposits. It goes wherever the app values an AH sale, the same everywhere. That way
crafts, flips, farming loot, My bags and the levelling planner's "Back" all agree, and an item whose AH value minus
lost deposits is below its vendor price is valued at the vendor.

**Worked examples** (24-hour deposit at the guides' 60%, only to show the size; at the 2-hour 5%, the loss is 12
times smaller):

| Row (Top picks) | Profit each now | Vendor price | Sale rate | Unsold listings a sale | Lost deposits a sale | Profit each after | A day now -> after |
|---|---|---|---|---|---|---|---|
| Craft Devilsaur Leggings | 5g 5s | 2g 57s | 30% | 2.3 | 3g 58s | 1g 47s | 10g 10s -> 2g 94s |
| Craft Volcanic Breastplate | 3g 50s | 95s | 36% | 1.8 | 1g 2s | 2g 48s | 3g 77s -> 2g 68s |
| Craft Blue Suede Bracers | 1g 2s | 1g 1s | 41% | 1.4 | 87s | 15s | 3g 90s -> 59s |
| Craft Warbear Woolies | 2g 72s | 2g 22s | 34% | 2.0 | 2g 62s | 10s | 3g 2s -> 11s |
| Craft Chimeric Vest | 1g 15s | 1g 84s | 41% | 1.4 | 1g 56s | **-41s** | 3g 9s -> a loss |
| Craft Ironfeather Leggings (slow) | 6g 35s | 3g 36s | 19% | 4 (cap) | 8g 7s | **-1g 73s** | a loss |
| Craft Red Dragonscale Breastplate (slow) | 9g 66s | 2g 98s | 26% | 2.8 | 5g 2s | 4g 64s | |
| Craft Mongoose Boots (slow) | 19g 47s | 2g 13s | 23% | 3.4 | 4g 36s | 15g 11s | |
| Buy Recipe: Baked Salmon, sell on AH | 3g 56s | 50s | 40% | 1.5 | 46s | 3g 10s | |
| Salt Shaker: Refined Deeprock Salt | 33g 36s | 10s | 78% | 0.3 | 2s | 33g 34s | |
| Buy Gromsblood, sell on AH | 66s | 3s | 76% | 0.3 | 0 | 66s | |

Across everything:

| Deposit for a 24 h listing | Profitable AH crafts and flips that become a loss | Items now sold on the AH that would be worth more at a vendor |
|---|---|---|
| 60% of the vendor price (guides) | 230 of 1,156 | 2,601 of 7,041 |
| 5% of the vendor price | 23 of 1,156 | 557 of 7,041 |

The items that move to a vendor are mostly green weapons and armour, which sell near their vendor price. They
matter for mob farming: a green drop is worth its vendor price, not more.

**Open questions:**
- TSM's sale rate probably counts listings cancelled to undercut as not sold (TSM doesn't say). TSM users cancel
  and repost often, so the rate is likely lower than what you'd see listing once and waiting. That makes the lost
  deposits on the high side. Proposed: count it as it is and say so in the explanation, rather than invent a
  correction.
- Your own TSM accounting has your expired and cancelled listings. Not proposed as a rate (the rule: your own logs are
  never rates); it could be a check on Data health.

## 3. Buying several of an ingredient

**Today:** every unit is costed at the lowest listing. For a craft you make 2 or 4 a day, or a levelling path that
buys 500 Rugged Leather, the later units cost more.

**What TSM gives:**
- per item on your realm: the lowest listing, the number of listings (not units: a listing can be a stack), and
  `marketValueRecent`, TSM's average of the cheapest 15-30% of the listings at the last scan;
- nothing deeper. Any price past the cheapest few is an estimate and must be labelled as one.

**Proposed method (estimate, labelled "estimate: buying N of M listed"):** the prices rise from the lowest listing to
about twice TSM's recent average minus the lowest, across the cheapest 15% of the listings. If the rise is a straight
line, that stretch averages exactly TSM's number. Buying a share f of that stretch then costs, on average,
lowest + (recent average - lowest) x f.
- Each listing is taken as one unit. That is the steep end: real listings are often stacks, so the true cost is
  between the lowest listing and this estimate.
- Past the cheapest 15% (you'd buy more than that every day), the price is unknown. It is counted at TSM's average
  as a floor, and flagged "buys deeper than TSM can see".
- The same estimate applies to the levelling planner's shopping list, where it matters most (hundreds of units).

**Worked examples** (units a day = per craft x crafts a day):

| Row | Ingredient bought a day | Listed | Lowest | TSM recent average | Extra cost a craft |
|---|---|---|---|---|---|
| Craft Devilsaur Leggings | 28 Devilsaur Leather | 83 | 50s | 53s | +41s (all ingredients +50s: profit 5g 5s -> 4g 55s) |
| Craft Warbear Woolies | 15.5 Warbear Leather | 118 | 40s | 46s | +70s (all +73s: 2g 72s -> 1g 99s) |
| Craft Red Dragonscale Breastplate | 30 Red Dragonscale | 239 | 15s | 17s | +42s (all +50s) |
| Craft Elemental Fire x3 (another profession) | 92 Heart of Fire | 89 | 67s | 75s | +8s, floor: you'd buy every listing on the realm each day |
| Craft Mongoose Boots, Stormshroud Pants, Volcanic Breastplate | | | | | +0 to 18s |

TSM's recent averages are within 0-15% of the lowest listings for most ingredients today, so the change is small.
Elemental Fire shows the real limit: the market caps it (92 crafts a day is your share of the region's sales), but
your realm lists only 89. That cap is already in the row. The price beyond is unknown.

**Alternative (later, exact but short-lived):** when you search an item at the AH, the addon records the price
ladder (units at each price). That gives the exact cost of buying N at that moment, which goes stale within hours.

## 4. Recipe learning costs

**Today:** the row's details show "Learn it: Pattern: Blue Suede Bracers 30g (lowest listing)", but the profit and
the ranking ignore it. Only the levelling planner subtracts it, once. Recipes TSM shows your character knows (38
today) cost nothing. TSM only knows recipes from professions you opened with TSM.

**Options:**
- (a) **Payback line** on every row whose recipe you don't know: "pays back its 30g pattern after 30 crafts, about
  8 days at your share". Profit each stays what a craft earns once you have it.
- (b) **First week in Top picks:** "Do these now" ranks a recipe you don't know by the first week's gold minus the
  learning cost, divided by 7. Rows and their profit each are unchanged. The 7 days would be a setting.
- (c) **Spread over the first N crafts:** profit each minus fee / N. Simple, but the row's profit is then wrong after
  N crafts, and N is arbitrary.

Proposed: **(a) and (b)**. Also, a recipe you don't know yet makes the row say "Learn it first: Pattern ... 30g (AH)"
under Needs. Today such rows count as doable now.

**Worked examples:**

| Row | Learning cost | Profit a day | Pays back after | First week, a day after the cost |
|---|---|---|---|---|
| Craft Blue Suede Bracers | 30g (pattern, AH) | 3g 90s | 29 crafts, about 8 days | **-38s** (drops out of "Do these now" for the first week) |
| Craft Elemental Fire x3 (another profession) | 12g (pattern) | 166g 61s | 7 crafts, under a day | 164g 89s |
| Craft Ironfeather Leggings | 4g 20s | 3g 45s | 1 craft, about 1 day | 2g 83s |
| Craft Devilsaur Leggings | 1g 99s | 10g 10s | under 1 craft | 9g 82s |
| Craft Warbear Woolies, Chimeric Vest, Volcanic Breastplate, Delicate Arcanite Converter | 50s-2g | | about 1 craft | almost unchanged |

**Open questions:** Trainer fees come from SkillUpForever's tables (the WoW Classic database), already labelled in
the levelling planner. Should a row whose recipe only drops (no price) show "pattern only drops: no payback known"?
Proposed: yes.

## Where it goes in the app (if decided)

- `pricing.py`: `lost_deposits(vendor_price, sale_rate, deposit_share)` and `bulk_cost(lowest, recent_avg, listed,
  units)`, each with tests on worked numbers.
- `Engine.sell_value`: AH proceeds minus the expected lost deposits, so every view values an AH sale the same way.
  The AH-or-vendor choice includes them.
- Crafts: the ingredients at the bulk estimate for the units a day, the payback line and the first-week rank for
  recipes you don't know. Flips: the lost deposits.
- Levelling planner: the lost deposits in "Back", the bulk estimate on the shopping list.
- ROI: the same profit and cost, so the new costs are included. Its hover help changes from "not counted" to what is
  counted.
- Every new number gets plain hover help and a "How this is worked out" sentence: the source (the game's own deposit
  measured on N items; TSM's sale rate; TSM's recent average), and "estimate" where it is one.
- Addon 1.6.12 (ForeverMoneyBridge): the deposit and invoice records, read by the app and shown on Data health
  ("AH deposit: measured on N items, 24 h = X% of the vendor price").

## Decisions for you

1. **Deposits and unsold listings:** count the expected lost deposits (deposit x unsold listings a sale, TSM's sale
   rate) everywhere an AH sale is valued? Proposed: yes.
2. **Where the deposit size comes from:** the addon measures it at the AH (exact, Forever). Until then: count nothing
   ("not measured yet"), or the guides' WoW Classic 5/20/60%, labelled? Proposed: the addon, counting nothing until it
   has measured. Or read one item's deposit at the AH and tell me: that unblocks it today.
3. **Listing time** the profits assume: 24 hours (proposed), 8 or 2, as a setting.
4. **Buying several:** the labelled estimate from TSM's recent average (proposed), only a warning flag, or the
   addon's price ladder later?
5. **Learning costs:** payback line and first-week ranking in Top picks (proposed), spread over N crafts, or only
   the payback line?

## Spotted while researching (not B3)

Icy Veins, 9 Dec 2026: a Forever hotfix cut the materials of over 150 recipes (examples: Pattern: Bottomless
Reagent Bag Mooncloth 12 -> 4; Schematic: Unsanctified Grenade Enchanted Thorium Bar -> Thorium Bar). The app's
hotfix cache reader (`wfm/hotfix.py`) decodes only the item tables (`TABLE_HASH`: ItemSparse, Item), not
SpellReagents. So those recipes may still be costed with their old materials, unless wago.tools' tables for build
71346 already include the change. Worth checking as its own task.
