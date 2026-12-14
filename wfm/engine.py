"""The money-making engine: turns items, recipes, vendors and prices into ranked opportunities.

Every opportunity carries a profit per unit, an estimate of units per day you can realistically move,
whether you can do it right now, and flags that explain any uncertainty. Money is in copper.
"""
from __future__ import annotations

import math
import re
import statistics
import time
from datetime import date
from dataclasses import asdict, dataclass, field

from . import anomalies, classicspawns, farmareas, fishing, gamedata, nodes, plan, pricing, skinning, valuation
from . import wowhead_items
from . import deposits as deposits_mod
from . import everloot as everloot_mod
from . import profile as profile_mod
from . import levelling as levelling_mod
from . import foreverrecipes as foreverrecipes_mod
from . import tsmdestroy as tsmdestroy_mod
from . import gatherlite as gatherlite_mod
from .pricing import Quote, ah_buy, ah_sell, liquidity, proceeds, roi, sold_per_day

# Real professions a player can learn (excludes racials, riding, poisons, test lines).
PROFESSIONS = {'Alchemy', 'Blacksmithing', 'Cooking', 'Enchanting', 'Engineering', 'First Aid', 'Fishing',
               'Herbalism', 'Leatherworking', 'Mining', 'Skinning', 'Tailoring',
               'Poisons',                          # rogues (2026-11-19: missing until then; ForeverRecipes has them)
               gamedata.NO_PROFESSION}             # made by using an item anyone can use (essences, Darkmoon cards)
GATHER_SOURCE = {5: 'Mobs (cloth)', 6: 'Skinning', 7: 'Mining', 8: 'Mobs (meat)', 9: 'Herbalism', 10: 'Mobs / gathering',
                 12: 'Enchanting'}
GATHER_PROFESSION = {6: 'Skinning', 7: 'Mining', 9: 'Herbalism'}     # a guess from the item's kind only
GATHERING = ('Herbalism', 'Mining', 'Skinning')
# kinds of trade goods everyone farms from mobs (cloth, meat, elementals): never "yours" or a gathering row's profession,
# even where a gathering skill gives some too (Wowhead Forever: skinning sheep gives Wool Cloth)
MOB_KINDS = {5, 8, 10}
NODE_PROFESSION = {'ore': 'Mining', 'herb': 'Herbalism'}           # GatherLite's node types
ORE_NODE = re.compile(r'\b(Vein|Deposit|Chunk|Formation)\b')       # QuestieDB object names, where GatherLite is missing
# profession ranks by the skill they let you reach (Apprentice comes with the profession)
RANK_NAMES = {75: 'Apprentice', 150: 'Journeyman', 225: 'Expert', 300: 'Artisan'}
NO_RANKS = {'Poisons'}          # rogue poisons rise with the character's level (your Poisons cap: 250 at level 50)
FISH_WORDS = re.compile(r'\b(Fish|Snapper|Lobster|Eel|Squid|Salmon|Sagefish|Yellowtail|Catfish|Mackerel|Grouper|'
                        r'Bass|Redgill|Mudfish|Albacore|Loach|Darter|Mightfish|Clam|Mullet|Smallfish|Whisker|'
                        r'Longjaw|Firefin|Blackmouth|Stonescale|Sunscale|Nightfin|Bristle|Trout|Perch|Bluegill|'
                        r'Mud Snapper|Raw .*Fin)\b')
EVENT_WORDS = ('holiday', 'festival', 'darkmoon', 'fireworks vendor', 'lunar', 'midsummer', 'winter veil',
               'hallow', 'brewfest', 'love is in the air', 'noblegarden', "children's week")
DARKMOON_ZONES = {12, 215}       # Elwynn Forest + Mulgore: where the Darkmoon Faire alternates
# Event-only vendors found on their Wowhead Forever pages, whose subtitle doesn't say so (checklist A7, 2026-11-27):
# Javnir Nashak's one quest, Honoring a Hero, is a Harvest Festival quest, and the page's comment says he comes then
EVENT_NPCS = {15012: 'Harvest Festival'}
# How sure we are of an opportunity's numbers, from its flags (1 = no doubts). Used to rank picks, not to change
# the numbers shown: a pick with doubtful prices ranks below an equally good one with solid prices.
DOUBT = {'price_check': 0.7, 'price_check_fails': 0.4, 'listed_far_above_sales': 0.8, 'sale_price_outlier': 0.7, 'slow_to_sell': 0.7, 'crowded': 0.7, 'sells_lower': 0.6, 'price_looks_off': 0.6, 'none_listed': 0.8, 'mat_not_listed': 0.8, 'small_sample': 0.8,
         'limited_mat': 0.9, 'limited_stock': 0.9, 'seasonal': 0.9, 'vendor_price_unconfirmed': 0.95,
         'skill_estimated': 0.95, 'tool_unchecked': 0.9, 'classic_disenchant': 0.6, 'tsm_disenchant': 0.6, 'disenchant_small_sample': 0.8, 'assumed_rate': 0.95, 'assumed_kill_rate': 0.9, 'assumed_object_rate': 0.9, 'skins_partial': 0.95, 'classic_yields': 0.85, 'dungeon': 0.6, 'snapshot': 0.9, 'craft_limited_demand': 0.8}


def vendor_sell(item) -> int:
    """What a vendor pays for one, or 0 if unknown or from a source the game showed is often wrong."""
    return 0 if not item or 'sell_price' in getattr(item, 'untrusted', ()) else item.sell_price


def confidence(flags) -> float:
    c = 1.0
    for f in set(flags):
        c *= DOUBT.get(f, 1.0)
    return round(c, 3)


# Return on investment (the user, 2026-11-27: "add ROI (return of investment %) on suitable entries"; pricing.roi):
# rows where you put gold in up front and get it back when you sell: crafts (the ingredients), vendor flips (the
# vendor's price), AH -> vendor and cheap relists (the listing). Farming costs time, not gold, so its rows have none.
ROI_KINDS = ('craft', 'vendor_flip', 'ah_to_vendor', 'realm_dip')


# Ranking (Engine.rank). Score = expected profit x how sure we are x risk x can-do-now x problems x preference.
HOURLY_KINDS = ('fishing_spot', 'fishing_zone', 'farm_zone', 'skin_spot', 'herb_spot', 'mine_spot', 'mob_spot', 'object_spot',
                'farm_area')
ELITE = {1, 2, 3}          # Wowhead classification (Questie rank): elite, rare elite, boss; 4 = rare
# Steady and rare drops (the user, 2026-11-28: "I want consistent farms, not extremely low drops", then "Essence of
# Water is a farm I like, the drop is not very steady, but still high compared to rare epic items ... this is the way we
# want to go when building the mob farming tab"; target 100g an hour). A drop you get less than once an hour on average
# at the mob's pace is a rare drop (Destiny: 1 in 333 kills, 0.2 an hour); Essence of Water (1 in 6-20 kills, 3-10 an
# hour) is steady. Mob farming ranks by the steady part; rare drops are shown apart, never left out of gold an hour.
RARE_PER_HOUR = 1.0
FARM_TARGET_GOLD = 100     # the user's target for an hour of mob farming (Settings: farm_target_gold)
# Busy farms (the user, 2026-12-14: "some areas are contested ... I might not get every one that spawns"; then "Guess
# from Wowhead"): how busy a mob is = the loots Wowhead Forever counted per spawn point per day since Forever opened
FOREVER_OPENED = date(2026, 11, 6)   # about a week before 2026-11-13 (docs/plans/skinning-mobs-investments.md)
BUSY_BAND = 10             # compared with mobs within this many levels of it
BUSY_MIN_MOBS = 20         # fewer mobs with counts at those levels: no comparison, no guess
BUSY_FLOOR = 0.1           # the least share of a mob's spawns a busy farm leaves you
BUSY_SLACK = 1.25          # up to this many times the typical traffic counts as typical (the counts aren't more precise)
BUSY_FLAG = 0.8            # flagged "busy farm" when it leaves you less than this share
# Kill speed (the user, 2026-11-20: "kill speed from mob health and level"): the typical health of a normal mob at each
# level 1-63, the median of the WoW Classic database (cMaNGOS 1.12; smoothed at 58, 60 and 61, where special creatures
# pull the median down). A WoW Classic rule, labelled: it matches Forever where its pages show health (Toxic Horror
# 3,293 at level 54: 3,292 here; Gusting Vortex 2,218 at 45: 2,217). Wowhead shows a mob's health at its highest level.
MOB_HEALTH = [42, 55, 71, 86, 102, 120, 137, 156, 176, 198, 222, 247, 273, 300, 328, 356, 386, 417, 449, 484, 531, 573,
              617, 664, 712, 787, 840, 895, 950, 1002, 1106, 1162, 1221, 1279, 1342, 1468, 1536, 1604, 1677, 1752, 1902,
              1981, 2059, 2138, 2217, 2398, 2487, 2577, 2672, 2768, 2979, 3082, 3188, 3292, 3398, 3643, 3758, 3804, 3849,
              3960, 4165, 4370, 4496]
PACE_MIN, PACE_MAX = 0.5, 1.5    # a mob is killed at most twice as slowly or 1.5 times as fast as a typical one


def typical_health(level) -> int | None:
    """The health of a normal mob at this level (MOB_HEALTH), None outside 1-63."""
    lv = int(level or 0)
    return MOB_HEALTH[lv - 1] if 1 <= lv <= len(MOB_HEALTH) else None
ONE_OFF_KINDS = ('realm_dip', 'ah_to_vendor')
PROBLEM_FLAGS = {'not_worth_time', 'hard_to_sell', 'slow_seller', 'no_sales_data', 'unverified_recipe', 'above_region', 'black_market',
                 'event_vendor', 'classic_unconfirmed'}
PROBLEM_FACTOR = 0.2        # a flagged problem sinks a row below every clean one of similar profit
SKILL_GAP_FACTOR = 0.5      # your profession, but more skill needed
OTHER_PROFESSION_FACTOR = 0.25   # a profession you don't have
UNAFFORDABLE_SHARE = 0.1    # what more gold would add counts 10%: what you can afford now ranks first
RISK_WEIGHT = 0.05          # risking 20x the profit (if it doesn't sell) halves the score
PREFERRED_BONUS = 1.1
# Effort: estimated seconds of your play time (shown in the app as estimates)
POST_SECONDS = 10            # post one auction (or one stack)
BUY_SECONDS = 15             # buy one ingredient type on the AH
CRAFT_SECONDS = 3            # one craft
VENDOR_TRIP_SECONDS = 120    # go to a vendor and back, once a day
POST_STACK = 5               # stackable items are posted a few at a time
TIME_VALUE_SHARE = 0.5       # AH and crafting time is worth half of what your best farming earns an hour
DEFAULT_TIME_VALUE = 20000   # 2g an hour when no Forever-backed farming spot is known
DAILY_ROUTINE = 1.0         # "Daily routines" (was "Do these now") need about one sale a day or more; slower = occasional flip

COOLDOWN_MIN_MS = 10 * 60 * 1000   # a recipe cooldown of 10+ minutes limits how many you can make a day

# Objects you open in the world (checklist B9, 2026-12-07): Shellfish Traps, Giant Clams, chests, dungeon crates.
# Openings an hour of an object at fixed spots (Settings: objects_per_hour); a guess like the node paces: how fast traps
# and clams come back in Forever is not known, and they are often under water.
OBJECTS_PER_HOUR = 30
# A chest appears at a few of many spawn points at a time (Battered Chest: 25-41 points a zone), so there is no pace to
# farm it by: its value is per chest found. Claude's choice, from the name (GatherLite types traps and clams as
# containers too, so its types can't tell them apart).
CHEST_NAME = re.compile(r'\b(Chest|Footlocker|Strongbox|Lockbox|Booty|Coffer|Cache|Treasure|Crate|Tribute)\b')
# fishing pools that a page lists as "Contained in" (Strange Debris, Durotar): the Fishing tab, not an object row
POOL_NAME = re.compile(r'\b(School|Swarm|Debris|Wreckage|Oil Spill|Elemental Water)$')
OTHERS_SHARE = 0.5         # a farm area where hostile mobs with no drop data have half as many spawn points or more is flagged


def cooldown_per_day(recipe) -> float | None:
    """Most crafts a day a recipe's cooldown allows (Transmute: Arcanite 47 h: 0.51), or None if no cooldown."""
    ms = getattr(recipe, 'cooldown_ms', 0) or 0
    return 86_400_000 / ms if ms >= COOLDOWN_MIN_MS else None


MAX_UNITS_PER_DAY = 200          # sanity cap when demand is effectively unlimited (e.g. selling to vendors)
# A recipe you don't know yet (checklist B3, the user's decision of 2026-12-10): ranked by its first week's gold after
# the learning cost, i.e. its daily profit minus the cost / 7 (setting learn_payback_days)
LEARN_DAYS = 7.0
COPPER_PER_GOLD = 10000


class _CraftCheck:
    """A recipe seen as a craft row, for anomalies.second_opinion (Engine.best_uses)."""
    kind = 'craft'

    def __init__(self, item_id: int, detail: dict):
        self.item_id, self.detail = item_id, detail


@dataclass
class Opportunity:
    kind: str                 # craft | vendor_flip | ah_to_vendor | realm_dip | gather | farm_zone | fishing_spot
    key: str                  # stable id for change tracking
    item_id: int
    title: str
    profit_unit: int          # copper profit per unit (or per craft / per cast)
    cost_unit: int            # copper needed up front per unit
    units_day: float          # estimated units/crafts you can move per day
    daily: int                # estimated copper profit per day
    gph: int | None = None    # copper per hour, when we know a rate
    doable: bool = True
    needs: str = ''
    profession: str | None = None
    preferred: bool = False
    flags: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)
    score: float = 0.0        # ranking score (Engine.rank): higher = do it first
    roi: float | None = field(default=None, init=False)   # profit each / cost each (roi()), for ROI_KINDS only

    def __post_init__(self):
        # profit and cost each are final when a row is made (ticking part of it done changes only how many a day)
        self.roi = roi(self.profit_unit, self.cost_unit) if self.kind in ROI_KINDS else None

    def to_dict(self) -> dict:
        return asdict(self)


def box_contents(w) -> dict[int, dict]:
    """What each box gives an opening (valuation.merge_contents): Wowhead Forever first (the containers file, the box's
    own page, items' "Contained in" rows), your own openings only for what no Wowhead Forever count has."""
    return valuation.merge_contents(getattr(w, 'forever_containers', None),
                                    (getattr(w, 'profile', None) or {}).get('containers'),
                                    wowhead_items.box_contents(getattr(w, 'forever_pages', None) or {}))


class Engine:
    def __init__(self, world, settings: dict):
        self.w = world
        self.s = settings
        self.gd = world.gamedata
        self.prices = world.prices
        self.q = world.questie
        self.su = world.skillup
        self.cut = float(settings.get('ah_cut', 0.05))
        # the listing time the deposits assume (2, 8 or 24 hours on Forever; checklist B3, 2026-12-10)
        hours = int(settings.get('ah_listing_hours') or deposits_mod.DEFAULT_HOURS)
        self.listing_hours = hours if hours in deposits_mod.LISTING_HOURS else deposits_mod.DEFAULT_HOURS
        # a recipe you don't know yet: its price spread over this many days in the ranking (setting learn_payback_days)
        self.learn_days = max(1.0, float(settings.get('learn_payback_days') or LEARN_DAYS))
        self.sale_basis = settings.get('sale_price_basis', 'realm')   # see pricing.ah_sell
        self.share = float(settings.get('market_share', 0.2))
        self.gold = float(settings.get('gold', 0)) * COPPER_PER_GOLD
        self.time_value = DEFAULT_TIME_VALUE
        self.time_value_source = 'default'
        self.profs = {k: int(v) for k, v in (settings.get('professions') or {}).items()}
        self.preferred = list(settings.get('preferred') or [])
        self.faction = settings.get('faction', 'H')
        self._vendor_cache: dict[int, tuple[int, list] | None] = {}
        self._vendor_flags: dict[int, tuple] = {}
        self._spell_to_recipe_items = self._index_recipe_items()
        self._valuer: valuation.Valuer | None = None
        # things made by using a tool you keep (the Salt Shaker), not by a recipe: product -> its recipe
        self.tool_made = {r.product_id: r for r in self.gd.recipes if getattr(r, 'tool_id', 0)}

    # ---------- shared helpers ----------
    def name(self, iid: int) -> str:
        it = self.gd.items.get(iid)
        if it and it.name:
            return it.name
        qi = self.q.items.get(iid) if self.q else None
        return (qi or {}).get('name') or f'Item {iid}'

    def price(self, iid: int) -> dict | None:
        return self.prices.get(iid)

    def wowhead_vendors(self) -> dict[int, dict[int, dict]]:
        """Vendors whose Wowhead Forever page was read: npc -> {item: {'stock', 'cost'}} (wowhead_items.vendor_lists)."""
        if '_wh_vendors' not in self.__dict__:
            self._wh_vendors = wowhead_items.vendor_lists(getattr(self.w, 'forever_pages', None) or {})
        return self._wh_vendors

    def vendors_for(self, iid: int) -> list[dict]:
        """The vendors you can use that sell an item: QuestieDB's Forever data, and where a vendor's Wowhead Forever
        page was read (checklist A0, 2026-11-20), that page's Sells list instead: it says what the vendor sells in
        Forever, how many a restock (or unlimited) and the price. QuestieDB had Borya selling Pattern: Invoker's Cord and
        Wizzle Brassbolts selling Copper Modulator; their Forever pages list neither."""
        out = []
        qi = self.q.items.get(iid) if self.q else None
        wh = self.wowhead_vendors()
        npcs = list((qi or {}).get('vendors') or [])
        npcs += [n for n, items in wh.items() if iid in items and n not in npcs]   # Forever vendors QuestieDB lacks
        for npc_id in npcs:
            sold = wh.get(npc_id)
            if sold is not None and iid not in sold:
                continue                       # its Forever page's Sells list doesn't have this item
            row = (sold or {}).get(iid)
            if row is not None and (row.get('other_cost') or row.get('cost') == 0):
                continue                       # sold for a currency or items, not gold (Fizzlefuse's schematics)
            npc = (self.q.npcs.get(npc_id, {}) if self.q else {}) or {}
            friendly = npc.get('friendlyToFaction') or ''
            if friendly and self.faction not in friendly:
                continue
            zone_id = npc.get('zoneID')
            spawn = None
            spawns = npc.get('spawns')
            spawn_zones = set(spawns) if isinstance(spawns, dict) else set()
            if isinstance(spawns, dict) and spawns:
                z, pts = next(iter(spawns.items()))
                zone_id = zone_id or z
                if pts:
                    spawn = pts[0]
            sub = str(npc.get('subName') or '').lower()
            # Event-only vendors: holiday vendors, and the Darkmoon Faire (its NPCs spawn in both Elwynn Forest
            # and Mulgore, where the Faire alternates). Vendors with no known spawn may not be reachable at all.
            event = any(w in sub for w in EVENT_WORDS) or DARKMOON_ZONES <= spawn_zones or npc_id in EVENT_NPCS
            seen = (((getattr(self.w, 'profile', None) or {}).get('vendors') or {}).get(npc_id) or {}).get('items') or {}
            seen_stock = (seen.get(iid) or {}).get('stock')
            per_buy = int((row or {}).get('stack') or 1)    # Light Shot: 200 a purchase, for the price shown
            if row is not None and row.get('stock') is not None:
                # Wowhead Forever: how many a restock, -1 = unlimited (Forever data: before the Classic list)
                listed, known, source = (row['stock'] * per_buy if row['stock'] > 0 else None), True, 'Wowhead Forever'
            else:
                listed = (self.su.limited_stock.get(iid) or {}).get(npc_id)
                source = 'Classic database' if listed is not None else None
                if listed is None and seen_stock is not None and seen_stock > 0:
                    listed, source = int(seen_stock), 'your visit'   # as the addon saw it (what was left then: a floor)
                known = listed is not None or seen_stock is not None
            out.append({'npc': npc_id, 'name': npc.get('name', f'NPC {npc_id}'), 'zone': self.gd.zones.get(zone_id, ''),
                        'coords': spawn, 'friendly': friendly, 'stock': listed,
                        'stock_known': known, 'stock_source': source,
                        'wowhead_cost': (row['cost'] / per_buy if row and row.get('cost') else (row or {}).get('cost')),
                        'event': event, 'located': bool(spawn_zones or zone_id)})
        return out

    def vendor_price(self, iid: int) -> tuple[int, list] | None:
        """(copper per unit, vendor list) if a vendor you can use sells this item.

        Questie's Forever database decides *whether* a vendor sells it (an old Classic list in SkillUpForever
        wrongly includes e.g. Refined Deeprock Salt). The price, best first (2026-11-19, "TSM should be the king"):
        what ForeverMoneyBridge saw at the vendor, TSM's VendorBuy (its merchant records, read in game), SkillUpForever's
        list, and only then the game files (ItemSparse BuyPrice / VendorStackCount).
        """
        if iid in self._vendor_cache:
            return self._vendor_cache[iid]
        result = None
        item = self.gd.items.get(iid)
        vendors = self.vendors_for(iid)
        seen = self.observed_vendor_price(iid, vendors)
        if seen is not None:
            result = (seen, vendors)
            self._vendor_flags[iid] = ('vendor_price_seen',)
        else:
            tsm_buy = int((((getattr(self.w, 'profile', None) or {}).get('tsm_vendor') or {}).get('buy') or {}).get(iid)
                          or 0)
            listed = int(self.su.vendor_prices.get(iid, 0) or 0)
            # a vendor's Wowhead Forever page gives its price too (Forever data, after TSM's record of what you paid)
            wh_cost = min((int(v['wowhead_cost']) for v in vendors if v.get('wowhead_cost')), default=0)
            price = tsm_buy or wh_cost or listed or (item.buy_price if item and item.buy_price > 0 else 0)
            if vendors and price > 0:
                # Game files hold a base price; Black Market agents charge far more (Frilled Lichen: 4g 50s, not
                # the file's 1s 20c, seen in game 2026-11-13). If only they sell it, the real price is unknown until
                # ForeverMoneyBridge sees it, so this vendor isn't used for flips or ingredient costs at all.
                black = ['black market' in str((self.q.npcs.get(v['npc']) or {}).get('subName', '')).lower()
                         for v in vendors]
                if all(black) and not wh_cost:
                    self._vendor_flags[iid] = ('black_market',)
                else:
                    result = (price, vendors)
                    self._vendor_flags[iid] = (('black_market',) if any(black) else
                                               ('vendor_price_tsm',) if tsm_buy else
                                               ('vendor_price_wowhead',) if wh_cost else ('vendor_price_unconfirmed',))
        if result and not any(v.get('located', True) and not v.get('event') for v in result[1]):
            # every vendor is event-only (Darkmoon Faire, holidays) or has no known location
            self._vendor_flags[iid] = self._vendor_flags.get(iid, ()) + ('event_vendor',)
        self._vendor_cache[iid] = result
        return result

    def observed_vendor_price(self, iid: int, vendors: list) -> int | None:
        """Cheapest per-unit price ForeverMoneyBridge actually saw at a vendor (money only, no token costs)."""
        seen = (getattr(self.w, 'profile', None) or {}).get('vendors') or {}
        prices = []
        for npc_id, v in seen.items():
            it = (v.get('items') or {}).get(iid)
            if it and it.get('price') and not it.get('ext'):
                prices.append(int(it['price']) / max(1, int(it.get('qty') or 1)))
        return int(round(min(prices))) if prices else None

    def vendor_flags(self, iid: int) -> tuple:
        self.vendor_price(iid)
        return self._vendor_flags.get(iid, ())

    def vendor_stock_cap(self, iid: int) -> int | None:
        """If every vendor you can use has limited stock, the most you can buy per restock."""
        vp = self.vendor_price(iid)
        if not vp:
            return None
        stocks = [v.get('stock') for v in vp[1]]
        if stocks and all(stocks):
            return max(stocks)
        return None

    def after_vendor_stock(self, iid: int, vendor_each: int) -> dict:
        """For an ingredient whose cheapest source is a vendor with only a few a restock: that stock, and where the
        rest come from. The AH, when it lists the item (at its price, and only your share of its market a day). Until
        2026-11-27 the vendor's stock was the end of it: Vi'el's 2 Felcloth a restock held every Felcloth craft to 2
        Felcloth a day, while 196 were listed at 91s 87c (the user: "fel cloth marked as limited supply from vendor,
        but it also drops from mobs"). Looting it yourself is not counted: farming has its own rows."""
        out = {'vendor_stock': self.vendor_stock_cap(iid) or 0}
        q = ah_buy(self.price(iid))
        if q and q.value >= vendor_each:
            out['then'] = {'unit': q.value, 'source': q.source, 'flags': list(q.flags),
                           'per_day': round(sold_per_day(self.price(iid)) * self.share, 2)}
        return out

    def cheapest_in_bulk(self, iid: int) -> Quote | None:
        """The price of an ingredient bought by the dozen (the levelling planner): the cheapest source, except that a
        vendor with only a few a restock gives way to the AH when the AH lists it (a path needs far more than the
        vendor's few; 2026-11-27). Without an AH listing the vendor's price stays, flagged limited_stock."""
        q = self.cheapest(iid)
        if q and q.source == 'vendor' and 'limited_stock' in q.flags:
            ah = ah_buy(self.price(iid))
            if ah:
                return ah
        return q

    def bulk_extra(self, mats: list, n: float, mark: bool = True) -> int:
        """What a craft costs more when you buy n crafts' worth of each AH ingredient at once (checklist B3, an
        estimate: pricing.bulk_unit, from TSM's lowest listing, listings and recent market value). Only ingredients
        costed at the lowest listing. mark: note it on each ingredient (m['bulk']) for the row's details."""
        add = 0.0
        for m in mats:
            if m.get('source') != 'lowest listing':
                continue
            p = self.price(m['item_id']) or {}
            listed, recent = int(p.get('numAuctions') or 0), int(p.get('marketValueRecent') or 0)
            b = pricing.bulk_unit(int(p.get('minBuyout') or 0), recent, listed, m['count'] * n)
            more = max(0, b['each'] - m['unit'])
            add += more * m['count']
            if mark:
                m['bulk'] = ({'each': b['each'], 'units': round(m['count'] * n, 1), 'listed': listed,
                              'recent_avg': recent, 'deep': b['deep'], 'share': b['share']}
                             if (more or b['deep']) else None)
        return int(round(add))

    def cheapest(self, iid: int) -> Quote | None:
        options = []
        vp = self.vendor_price(iid)
        if vp:
            cap = self.vendor_stock_cap(iid)
            flags = (('limited_stock',) if cap else ()) + tuple(f for f in self.vendor_flags(iid) if f == 'event_vendor')
            options.append(Quote(vp[0], 'vendor', flags))
        q = ah_buy(self.price(iid))
        if q:
            options.append(q)
        return min(options, key=lambda o: o.value) if options else None

    def item_values(self, valuer: valuation.Valuer) -> dict[int, int]:
        """What the app values every priced item at (copper a unit, as My bags shows it): the farm meter's prices
        (ForeverMoneyBridge Prices.lua) and the value checks (anomalies.check_values). Items with a TSM price or a
        vendor price."""
        ids = set(self.prices) | {i for i, it in self.gd.items.items() if it.sell_price}
        return {i: valuer.value(i).value for i in ids if i in self.gd.items}

    def buy_now(self, iid: int) -> int | None:
        """What buying one more costs on your realm's AH right now, or None when none are listed. With only a few
        listed (pricing.ODD_LISTINGS), the higher of the lowest listing and the realm's market value: a thin supply
        won't last, so the cheapest one is not what the next one costs."""
        p = self.price(iid)
        if not pricing.listed(p):
            return None
        value = int(p['minBuyout'])
        if p.get('numAuctions', 0) <= pricing.ODD_LISTINGS:
            value = max(value, int(p.get('marketValue') or 0))
        return value

    # ---------- AH deposits (checklist B3, the user's decision of 2026-12-10; deposits.py) ----------
    def deposit_rule(self) -> deposits_mod.Rule | None:
        """What the game says a listing's deposit is (ForeverMoneyBridge 1.6.12 measures it when the AH opens). None
        until it has: then no deposit is counted anywhere, never an assumed formula."""
        if '_deposit_rule' not in self.__dict__:
            self._deposit_rule = deposits_mod.fit((getattr(self.w, 'profile', None) or {}).get('ah_deposits'))
        return self._deposit_rule

    def deposit_each(self, iid: int) -> int | None:
        """The deposit for listing one for the listing time in Settings, or None while it is not measured."""
        rule = self.deposit_rule()
        if not rule:
            return None
        item = self.gd.items.get(iid)
        return rule.deposit(iid, item.sell_price if item else 0, self.listing_hours)

    def lost_deposits(self, iid: int) -> int:
        """Copper lost to deposits for each one sold on the AH: the deposits of the listings that expire unsold before
        it sells (pricing.lost_deposits, TSM's sale rate). 0 while the deposit is not measured."""
        each = self.deposit_each(iid)
        return pricing.lost_deposits(each, pricing.sale_rate(self.price(iid))) if each else 0

    def deposit_detail(self, iid: int, per: float = 1) -> dict:
        """For a row's details: the deposit, the listings a sale takes and the deposits lost, per unit and per row."""
        each = self.deposit_each(iid)
        if each is None:
            return {'measured': False, 'hours': self.listing_hours}
        rate = pricing.sale_rate(self.price(iid))
        rule = self.deposit_rule()
        lost = self.lost_deposits(iid)
        return {'measured': True, 'hours': self.listing_hours, 'each': each, 'sale_rate': rate or None,
                'listings_per_sale': round(pricing.listings_per_sale(rate), 2), 'lost_each': lost,
                'lost': int(round(lost * per)), 'own_item': iid in rule.measured}

    def deposit_summary(self) -> dict:
        """For the page and Data health: what the game said a deposit is, and what the sale mails show."""
        rule = self.deposit_rule()
        prof = getattr(self.w, 'profile', None) or {}
        saved = prof.get('ah_invoices') or {}
        rows = [r for r in (saved.values() if isinstance(saved, dict) else saved) if isinstance(r, dict)]
        wanted = {r.get('item') for r in rows}
        names = {it.name: i for i, it in self.gd.items.items() if it.name in wanted} if wanted else {}
        inv = deposits_mod.invoices(saved, names,
                                    lambda i: self.gd.items[i].sell_price if i in self.gd.items else 0)
        out = {'measured': bool(rule), 'hours': self.listing_hours, 'learn_days': self.learn_days,
               'cut_setting': self.cut, 'invoices': inv}
        if rule:
            out.update(rule.to_dict())
            out['misses'] = [{'item_id': i, 'name': self.name(i), 'hours': h, 'game': a, 'rule': p}
                             for i, h, a, p in rule.misses]
        return out

    def sell_value(self, iid: int) -> tuple[int, str, Quote | None]:
        """Best of AH (after the cut and the deposits lost on listings that don't sell) and vendor, per unit.
        Returns (copper, channel, ah quote)."""
        item = self.gd.items.get(iid)
        q = ah_sell(self.price(iid), self.sale_basis)
        if not gamedata.can_auction(item):
            q = None          # binds when picked up, or a bound quest item: no AH sale, whatever TSM lists
        ah_val = proceeds(q, self.cut)
        if ah_val > 0:
            ah_val -= self.lost_deposits(iid)
        vendor_val = vendor_sell(item)
        if ah_val >= vendor_val and ah_val > 0:
            return ah_val, 'AH', q
        return vendor_val, 'vendor', q

    def demand_per_day(self, iid: int, channel: str) -> float:
        if channel == 'vendor':
            return MAX_UNITS_PER_DAY
        return sold_per_day(self.price(iid)) * self.share

    def affordable(self, cost: int) -> float:
        if cost <= 0:
            return MAX_UNITS_PER_DAY
        return math.floor(self.gold / cost)

    def required_skill(self, recipe) -> tuple[int, bool]:
        if getattr(recipe, 'tool_id', 0) or getattr(recipe, 'use_item', 0):
            return max(1, recipe.min_rank), True    # the item's own skill requirement (game data): Salt Shaker 250
        th = self.su.thresholds.get(recipe.spell_id)
        if th and th[0] and (th[0] > 1 or recipe.spell_id in getattr(self.su, 'requirement_known', ())):
            return int(th[0]), True
        if recipe.trivial_low:
            return max(1, recipe.trivial_low - 40), False   # classic pattern: orange = yellow - 40
        return 1, False

    def _index_recipe_items(self) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for iid, qi in (self.q.items.items() if self.q else []):
            spell = qi.get('teachesSpell')
            if spell:
                out.setdefault(int(spell), []).append(iid)
        for k, v in (self.su.recipe_scrolls or {}).items():
            if isinstance(v, int):                  # older SkillUpForever: {item: spell}
                scroll, spell = k, v
            elif isinstance(v, list) and v and isinstance(v[0], int):
                spell, scroll = k, v[0]             # since 2026-11: {spell: [item, skill]} (was read as nothing)
            else:
                continue
            out.setdefault(int(spell), [])
            if scroll not in out[int(spell)]:
                out[int(spell)].append(scroll)
        return out

    def owned_items(self) -> set | None:
        """What the character you play has in bags, bank and equipped (Syndicator). None: bags not read."""
        if not hasattr(self, '_owned'):
            syn = getattr(self.w, 'syndicator', None) or {}
            key = plan.character_key(syn, self.character())
            self._owned = None if not key else (set((getattr(self.w, 'inventory', None) or {}).get(key) or {})
                                                | set(syn[key].get('equipped') or {}))
        return self._owned

    def owns(self, iid: int) -> bool | None:
        """Does the character you play have this item in bags, bank or equipped (Syndicator)? None: bags not read."""
        have = self.owned_items()
        return None if have is None else iid in have

    def enchanter(self) -> tuple[str, int] | None:
        """Your character with the most Enchanting (any of them: you can mail items to it), and its skill."""
        if not hasattr(self, '_enchanter'):
            best = None
            for name, c in ((getattr(self.w, 'profile', None) or {}).get('characters') or {}).items():
                rank = int(((c.get('professions') or {}).get('Enchanting') or {}).get('rank') or 0)
                if rank and (best is None or rank > best[1]):
                    best = (name.split('-')[0], rank)
            mine = self.profs.get('Enchanting')
            if mine and (best is None or mine > best[1]):
                best = (self.character().split('-')[0] or 'you', int(mine))
            self._enchanter = best
        return self._enchanter

    def disenchant(self, iid: int) -> dict | None:
        """What disenchanting one of this item gives: each material's share x what it sells for, from the first source
        that has the item (`source_kind`; the user, 2026-12-07: "tsm should come first everywhere"):
        - 'tsm': TSM's disenchant table, its Forever section, by TSM's own rules (tsmdestroy): an estimate;
        - 'forever': else the item's Wowhead Forever page's Disenchanting counts (checklist B15): what players got;
        - 'classic': else, only when TSM's table isn't there at all, ForeverRecipes' tables (WoW Classic reference data,
          its author's provisional estimates; the user's yes to a labelled fallback, 2026-11-19).
        Wowhead's counts are also compared with TSM's table on Data health. The Enchanting skill needed is the WoW
        Classic rule (estimated) either way. None when no source has the item."""
        cache = self.__dict__.setdefault('_de_cache', {})
        if iid in cache:
            return cache[iid]
        fr, it = getattr(self.w, 'forever_recipes', None), self.gd.items.get(iid)
        td = getattr(self.w, 'tsm_disenchant', None)
        if not it:
            cache[iid] = None
            return None
        forever, rows, total, out = self.forever_disenchants().get(iid), [], 0.0, None
        tsm = tsmdestroy_mod.materials(td, iid, it.class_id, it.quality, it.item_level) if td else []
        if tsm:
            for mid, chance, lo, hi, per in tsm:
                each = self.sell_value(mid)[0]
                total += per * each
                rows.append({'item_id': mid, 'name': self.name(mid), 'chance': chance, 'min': lo, 'max': hi,
                             'per_de': round(per, 3), 'each': each})
            out = {'source_kind': 'tsm', 'forever': False, 'small_sample': False,
                   'source': "TSM's disenchant table, its Forever section (TradeSkillMaster's estimate)"}
        elif forever:
            for mid, per in forever['items'].items():
                each = self.sell_value(mid)[0]
                total += per * each
                count, outof = forever['counts'][mid]
                rows.append({'item_id': mid, 'name': self.name(mid), 'chance': round(count / outof, 4),
                             'per_de': round(per, 3), 'each': each, 'count': count, 'outof': outof})
            out = {'source_kind': 'forever', 'forever': True, 'times': forever['times'],
                   'small_sample': forever['small_sample'],
                   'source': f"Wowhead Forever: disenchanted {forever['times']:,} times (read {forever['read']})"}
        elif fr and not td:
            pid, _ = foreverrecipes_mod.disenchant_profile(fr, iid, it.class_id, it.subclass_id, it.quality, it.item_level)
            for mid, chance, lo, hi in foreverrecipes_mod.disenchant_materials(fr, pid):
                each = self.sell_value(mid)[0]
                per = chance * (lo + hi) / 2
                total += per * each
                rows.append({'item_id': mid, 'name': self.name(mid), 'chance': chance, 'min': lo, 'max': hi,
                             'per_de': round(per, 3), 'each': each})
            if rows:
                out = {'source_kind': 'classic', 'forever': False, 'small_sample': False,
                       'source': 'ForeverRecipes disenchant table (WoW Classic reference data, provisional estimates)'}
        if out:
            rows.sort(key=lambda r: -r['per_de'] * r['each'])
            skill = foreverrecipes_mod.disenchant_skill(it.quality, it.item_level)
            who = self.enchanter()
            out.update({'value': int(total), 'mats': rows, 'skill': skill, 'can': bool(who and who[1] >= skill),
                        'enchanter': who[0] if who else None, 'enchanter_skill': who[1] if who else None})
        cache[iid] = out
        return out

    def forever_disenchants(self) -> dict[int, dict]:
        """Item pages' Disenchanting tabs (wowhead_items.disenchants), worked out once per run."""
        if '_forever_de' not in self.__dict__:
            self._forever_de = wowhead_items.disenchants(getattr(self.w, 'forever_pages', None) or {})
        return self._forever_de

    def tools_for(self, recipe) -> list[dict]:
        """The tools a recipe needs in your bags (SpellTotems: a Philosopher's Stone, Blacksmith Hammer, Runed rod...),
        whether you have one (None: bags not read), and the cheapest way to get one (vendor or AH)."""
        out = []
        have = self.owned_items()
        kinds = {self.gd.items[i].totem_category for i in (have or ()) if i in self.gd.items
                 and self.gd.items[i].totem_category}
        for cat in getattr(recipe, 'tools_needed', ()) or ():
            name = (self.gd.totem_categories.get(cat) or (f'tool {cat}',))[0]
            ok = None if have is None else any(gamedata.tool_fits(self.gd, k, cat) for k in kinds)
            items = [i for i, it in self.gd.items.items() if it.totem_category == cat]
            quotes = [(q.value, i, q.source) for i in items for q in [self.cheapest(i)] if q]
            best = min(quotes) if quotes else None
            out.append({'name': name, 'have': ok, 'item_id': best[1] if best else (items[0] if items else None),
                        'cost': best[0] if best else None, 'source': best[2] if best else 'not on AH / vendor'})
        for iid in getattr(recipe, 'tool_items', ()) or ():
            q = self.cheapest(iid)
            out.append({'name': self.name(iid), 'have': self.owns(iid), 'item_id': iid,
                        'cost': q.value if q else None, 'source': q.source if q else 'not on AH / vendor'})
        return out

    def _fr_sources(self, spell: int) -> dict | None:
        """ForeverRecipes' sources for a recipe, for your faction (cached)."""
        cache = self.__dict__.setdefault('_fr_src', {})
        if spell not in cache:
            cache[spell] = foreverrecipes_mod.sources(getattr(self.w, 'forever_recipes', None), spell, self.faction)
        return cache[spell]

    def recipe_sources(self, recipe) -> dict:
        """Every way to learn a recipe, for the levelling page: the trainers (fee and the skill they ask for), the
        recipe items (on the AH now, from TSM), who sells them (price, limited stock), who drops them (top recorded
        chances), chests, quests. Trainers, vendors, drops and quests from ForeverRecipes (Forever client data and its
        author's observations; some drop chances are Classic reference data), vendors also from QuestieDB."""
        src = dict(self._fr_sources(recipe.spell_id) or {'automatic': False, 'trainers': [], 'items': [],
                                                          'sold_by': [], 'dropped_by': [], 'other_drops': [],
                                                          'quests': [], 'tradeable': None})
        sold = list(src['sold_by'])
        items = list(dict.fromkeys(list(src['items']) + self._spell_to_recipe_items.get(recipe.spell_id, [])))
        src['items'] = []
        for i in items:
            q = ah_buy(self.price(i))
            src['items'].append({'item_id': i, 'name': self.name(i),
                                 'ah': {'cost': q.value, 'source': q.source} if q else None})
            vp = self.vendor_price(i)
            if vp and not any(v['item'] == i for v in sold):          # QuestieDB's vendors, the app's price
                sold += [{'npc': v['npc'], 'name': v['name'], 'zone': v['zone'], 'x': (v['coords'] or [None, None])[0],
                          'y': (v['coords'] or [None, None])[1], 'item': i, 'cost_text': None, 'copper': vp[0],
                          'limited': bool(v.get('stock'))} for v in vp[1]]
        src['sold_by'] = sold
        fee = self.su.trainer_fees.get(recipe.spell_id)
        src['fee'] = int(fee[0]) if fee else None
        src['fee_skill'] = int(fee[1]) if fee and len(fee) > 1 else None
        src['trainer_count'] = len(src['trainers'])
        src['trainers'] = src['trainers'][:3]
        return src

    def learn_cost(self, recipe) -> dict | None:
        if getattr(recipe, 'use_item', 0):
            return {'how': 'item use', 'cost': 0}
        tool = getattr(recipe, 'tool_id', 0)
        if tool:                    # nothing to learn: you need the tool once (it is not used up)
            q = self.cheapest(tool)
            return {'how': 'tool', 'item_id': tool, 'name': self.name(tool), 'cost': q.value if q else None,
                    'source': q.source if q else 'not on AH / vendor', 'owned': self.owns(tool)}
        fr = getattr(self.w, 'forever_recipes', None)
        if fr and recipe.spell_id in fr.automatic:          # learned with the profession (ForeverRecipes)
            return {'how': 'with profession', 'cost': 0}
        fee = self.su.trainer_fees.get(recipe.spell_id)
        if fee:
            return {'how': 'trainer', 'cost': int(fee[0]), 'skill': int(fee[1]) if len(fee) > 1 else None}
        best = None
        scrolls = list(dict.fromkeys(self._spell_to_recipe_items.get(recipe.spell_id, [])
                                     + list((fr.teach.get(recipe.spell_id) if fr else None) or [])))
        for scroll in scrolls:
            q = self.cheapest(scroll)
            if q and (best is None or best['cost'] is None or q.value < best['cost']):
                best = {'how': 'recipe item', 'item_id': scroll, 'name': self.name(scroll), 'cost': q.value,
                        'source': q.source,
                        # none on your realm's AH now (a market value, or the region's): you may have to wait for one
                        'wait': q.source != 'vendor' and bool({'none_listed', 'no_realm_data'} & set(q.flags))}
            elif best is None:
                best = {'how': 'recipe item', 'item_id': scroll, 'name': self.name(scroll), 'cost': None,
                        'source': 'drop / not on AH'}
        if best is None or best['cost'] is None:     # a vendor price only ForeverRecipes knows (your faction)
            sold = [v for v in (self._fr_sources(recipe.spell_id) or {}).get('sold_by', []) if v['copper']]
            if sold:
                v = sold[0]
                best = {'how': 'recipe item', 'item_id': v['item'], 'name': self.name(v['item']), 'cost': v['copper'],
                        'source': f"vendor {v['name']}{' (limited stock)' if v['limited'] else ''} (ForeverRecipes)"}
        return best

    def known_recipes(self) -> tuple[set, set]:
        """(recipe spells the character you play knows, professions TSM has a recipe list for), from TSM's crafting
        data. TSM lists a profession's recipes once you open it in game with TSM installed."""
        if '_known' not in self.__dict__:
            active = self.s.get('character') or ((getattr(self.w, 'profile', None) or {}).get('active') or '')
            known = set(profile_mod.known_for(getattr(self.w, 'known_crafts', None), active))
            profs = {r.profession for r in self.gd.recipes if r.spell_id in known}
            self._known = (known, profs)
        return self._known

    def learn_payback(self, r, learn: dict | None, profit: int, per_day: float) -> dict | None:
        """A recipe you may still have to learn (checklist B3, the user's decision of 2026-12-10): its price, whether
        TSM shows you know it, and when it pays back at this row's profit and crafts a day. None when there is nothing
        to learn for gold (an item you use, a tool you keep, a recipe that comes with the profession)."""
        if not learn or learn.get('how') not in ('trainer', 'recipe item'):
            return None
        known, profs = self.known_recipes()
        if r.spell_id in known:
            return {'known': True}
        cost = learn.get('cost')
        out = {'known': False if r.profession in profs else None, 'cost': cost, 'days': self.learn_days}
        if cost and profit > 0:
            out['crafts'] = round(cost / profit, 1)
            if per_day > 0:
                out['pays_back_days'] = round(cost / (profit * per_day), 1)
            out['week_daily'] = int(profit * per_day - cost / self.learn_days)
        return out

    def gathered(self) -> dict[int, set[str]]:
        """item -> the gathering professions that give it, from Forever data only (2026-11-19: by the item's kind it was
        too wide, Ironfeather and Cured Rugged Hide showed "yours" to a skinner):
        - Skinning: Wowhead Forever's "Skinned from" pages (data/wowhead_forever_skinning.json, the items read and the
          skinning items still to read)
        - Mining, Herbalism: QuestieDB's objectDrops from an ore or herb node; GatherLite types the nodes (else an ore
          node by its name, a herb node named like the herb). Herbalism also: GatherLite's herb nodes by their names
          ('golden_sansam'): QuestieDB lists only chests for Sungrass, Blindweed, Golden Sansam, Dreamfoil and Mountain
          Silversage
        - Mining also: a bar you smelt when its ores are mined (or sold by a vendor, Coal)"""
        if '_gathered' in self.__dict__:
            return self._gathered
        out: dict[int, set[str]] = {}
        sk = getattr(self.w, 'forever_skinning', None) or {}
        for iid in list(sk.get('items') or {}) + list(sk.get('not_read') or {}):
            out.setdefault(int(iid), set()).add('Skinning')
        gl = getattr(self.w, 'gatherlite', None) or {}
        types = gl.get('types') or {}
        herbs = {it.name for it in self.gd.items.values() if it.class_id == 7 and it.subclass_id == 9 and it.name}
        herb_ids = {gatherlite_mod.node_key(it.name): iid for iid, it in self.gd.items.items()
                    if it.class_id == 7 and it.subclass_id == 9 and it.name}
        for o, node in (gl.get('names') or {}).items():
            if types.get(o) == 'herb' and node in herb_ids:
                out.setdefault(herb_ids[node], set()).add('Herbalism')
        kind_of = {}
        for iid, qi in (self.q.items.items() if self.q else []):
            for o in qi.get('objectDrops') or []:
                if o not in kind_of:
                    kind = types.get(o)
                    if kind is None:
                        name = (self.q.objects.get(o) or {}).get('name') or ''
                        kind = 'ore' if ORE_NODE.search(name) else ('herb' if name in herbs else None)
                    kind_of[o] = kind
                prof = NODE_PROFESSION.get(kind_of[o])
                if prof:
                    out.setdefault(int(iid), set()).add(prof)
        smelt = [r for r in self.gd.recipes if r.profession == 'Mining' and r.reagents]
        grew = True
        while grew:                      # Bronze Bar: from Copper and Tin Bars, smelted from mined ore
            grew = False
            for r in smelt:
                mined = ['Mining' in out.get(m, ()) for m, _ in r.reagents]
                if 'Mining' not in out.get(r.product_id, ()) and any(mined) and \
                        all(x or self.sold_by_vendor(m) for x, (m, _) in zip(mined, r.reagents)):
                    out.setdefault(r.product_id, set()).add('Mining')
                    grew = True
        self._gathered = out
        return out

    def farm_source(self, iid: int, gathered: dict | None = None) -> bool:
        """Something other than a recipe gives this item: a mob, a node or object, a container (QuestieDB), a gathering
        profession (Engine.gathered), a container read on Wowhead Forever, or a Wowhead Forever item page's source tab."""
        qi = (self.q.items.get(iid) or {}) if self.q else {}
        if qi.get('npcDrops') or qi.get('objectDrops') or qi.get('itemDrops'):
            return True
        if iid in (gathered if gathered is not None else self.gathered()):
            return True
        if any(str(iid) in {str(r[0]) for r in (c.get('items') or [])}
               for c in (getattr(self.w, 'forever_containers', None) or {}).values()):
            return True
        page = ((getattr(self.w, 'forever_pages', None) or {}).get('items') or {}).get(str(iid)) or {}
        return any(t.get('rows') for t in (page.get('tabs') or {}).values())

    def gather_profession(self, iid: int, item, gathered: dict | None = None) -> str | None:
        """The gathering profession a "Farm" row needs: Forever data first (Engine.gathered); a herb, ore or leather that
        mobs drop and no gathering is known to give needs none (Ironfeather, Deeprock Salt); with no data at all, a guess
        from the item's kind, as before 2026-11-19 (Frostsaber Leather: no Forever skinning page read yet)."""
        kind = item.subclass_id if item and item.class_id == 7 else None
        if kind in MOB_KINDS:
            return None
        got = (gathered if gathered is not None else self.gathered()).get(iid) or set()
        guess = GATHER_PROFESSION.get(kind)
        if guess in got:
            return guess
        mobs = bool(self.q and (self.q.items.get(iid) or {}).get('npcDrops'))
        if got:
            return None if mobs else sorted(got)[0]
        return None if (guess and mobs) else guess

    def skill_line(self, profession: str) -> int | None:
        line = next((k for k, v in (getattr(self.gd, 'professions', None) or {}).items() if v == profession), None)
        return line or next((r.skill_line for r in self.gd.recipes if r.profession == profession), None)

    def npc_place(self, npc: int) -> dict | None:
        """An NPC's name, faction ('A', 'H' or '' for both) and where: ForeverRecipes first, then QuestieDB."""
        fr = getattr(self.w, 'forever_recipes', None)
        if fr and npc in fr.npcs:
            name, f, zone, x, y = fr.npcs[npc]
            return {'npc': npc, 'name': name, 'faction': f, 'zone': zone, 'x': x, 'y': y}
        n = (self.q.npcs.get(npc) if self.q else None) or {}
        if not n.get('name'):
            return None
        side = n.get('friendlyToFaction') or ''
        return {'npc': npc, 'name': n['name'], 'faction': '' if side in ('', 'AH') else side,
                'zone': self.gd.zones.get(n.get('zoneID'), '') if n.get('zoneID') else '', 'x': None, 'y': None}

    def rank_training(self, profession: str, skill: int, target: int) -> list[dict]:
        """The profession ranks to train on the way from skill to target (Journeyman to pass 75, Expert 150, Artisan
        225): at a trainer for a fee, from a book (Cooking, First Aid: Expert) or a quest (their Artisan), with the skill
        and character level each asks for. From SkillUpForever's tables, which take them from the WoW Classic database
        (CMaNGOS classic-db, base fees before reputation discounts; books from the game files): labelled, never
        presented as Forever fact. A rank you have is left out: the cap your addon reads (ForeverMoneyBridge or TSM)
        when you plan from your own skill, else any skill past the rank's start."""
        line = self.skill_line(profession)
        if not line or not self.su:
            return []
        level = int(self.s.get('level') or 0)
        have_cap = int((self.s.get('profession_caps') or {}).get(profession) or 0)
        mine = self.profs.get(profession) == skill
        ranks: dict[int, dict] = {}
        for cap, fee, req, lvl in (getattr(self.su, 'rank_trainers', None) or {}).get(line, []):
            trainers = []
            for npc, top in (getattr(self.su, 'profession_trainers', None) or {}).get(line, []):
                p = self.npc_place(int(npc)) if int(top) >= cap else None
                if p and p['faction'] in ('', self.faction):
                    trainers.append(p)
            ranks[int(cap)] = {'how': 'trainer', 'cost': int(fee), 'trainers': trainers[:3],
                               'trainer_count': len(trainers), 'skill': int(req), 'level': int(lvl)}
        for cap, book, price, req, lvl in (getattr(self.su, 'rank_books', None) or {}).get(line, []):
            if int(cap) not in ranks:
                q = self.cheapest(int(book))
                ranks[int(cap)] = {'how': 'book', 'item_id': int(book), 'book_name': self.name(int(book)),
                                   'cost': q.value if q else int(price),
                                   'source': q.source if q else 'its list price (game files)',
                                   'skill': int(req), 'level': int(lvl)}
        for cap, quest, req, lvl, side in (getattr(self.su, 'rank_quests', None) or {}).get(line, []):
            if int(cap) not in ranks and side in ('', self.faction):
                # the quest itself from QuestieDB's Forever data where it has it: its name, who gives it, the skill
                # and level it asks for (Clamlette Surprise: Cooking 225, level 35, Dirge Quikcleave)
                fr = getattr(self.w, 'forever_recipes', None)
                qq = ((getattr(self.q, 'quests', None) or {}).get(int(quest)) if self.q else None) or {}
                qm = (fr.quests.get(int(quest)) if fr else None) or {}
                need = qq.get('requiredSkill') or []
                givers = ((qq.get('startedBy') or [[]])[0] or []) if isinstance(qq.get('startedBy'), list) else []
                ranks[int(cap)] = {'how': 'quest', 'quest': int(quest), 'quest_name': qq.get('name') or qm.get('name'),
                                   'givers': [p for p in (self.npc_place(int(n)) for n in givers[:3]) if p],
                                   'cost': 0, 'skill': int(need[1]) if len(need) > 1 and need[0] == line else int(req),
                                   'level': int(qq.get('requiredLevel') or lvl), 'forever_quest': bool(qq)}
        if not ranks and profession not in NO_RANKS:
            # no rank tables (SkillUpForever not installed, 2026-11-19): the rows still say where your skill stops,
            # with no fee or place (not counted in the totals)
            ranks = {cap: {'how': 'unknown', 'cost': 0, 'skill': 0, 'level': 0} for cap in (150, 225, 300)}
        out = []
        for cap in sorted(ranks):
            start = cap - 75                       # the skill where the rank below stops you
            if not (skill <= start < target) or (mine and have_cap >= cap):
                continue
            r = dict(ranks[cap], at=start, cap=cap, name=RANK_NAMES.get(cap, f'rank to {cap}'))
            r['level_short'] = bool(r['level'] and level and level < r['level'])
            out.append(r)
        return out

    def levelling(self, profession: str, skill: int | None = None, known: set[int] | None = None,
                  crafts: list | None = None, target: int = levelling_mod.MAX_SKILL, use_de: bool = True) -> dict:
        """The cheapest way from your skill (or any skill) to a target skill, 300 by default, in a crafting profession
        (levelling.py), and what it unlocks on the way (crafts: this run's craft rows, for their profit once you have
        the skill)."""
        skill = int(skill if skill is not None else (self.profs.get(profession) or 1))
        target = max(skill + 1, min(int(target), levelling_mod.MAX_SKILL))
        min_spd = float(self.s.get('min_sold_per_day', 0.5))
        gather = set(GATHERING) & set(self.profs)            # the gathering professions you have
        gathered = self.gathered()
        # the AH takes only a couple of days of your share of a product's sales (the user, 2026-11-19: slow sellers must
        # not drive the route); setting levelling_ah_days
        days = self.s.get('levelling_ah_days')
        ah_days = max(0.0, float(levelling_mod.AH_DAYS if days is None else days))
        options = []
        for r in self.gd.recipes:
            th = self.su.thresholds.get(r.spell_id)
            if r.profession != profession or not th or len(th) < 4 or not th[3]:
                continue
            if getattr(r, 'cooldown_ms', 0):
                # one craft per cooldown (Mooncloth 4 days, Transmute: Arcanite 2 days): no use for levelling, and
                # the path used them for 20 points in a row (caught on real data, 2026-11-19)
                continue
            # SkillUpForever stores 0/1 as the orange threshold when it doesn't know it: the engine's estimate then
            # (yellow - 40), never "craftable from skill 1" (Heavy Scorpid Bracers needs 255)
            orange = int(th[0]) if th[0] and th[0] > 1 else self.required_skill(r)[0]
            colors = (orange, int(th[1]), int(th[2]), int(th[3]))
            mats, cost, ok = [], 0, True
            for mid, cnt in r.reagents:
                q = self.cheapest_in_bulk(mid)        # a path buys dozens: a vendor's few a restock don't last
                it = self.gd.items.get(mid)
                own = bool(gathered.get(mid, set()) & gather) and not (it and it.class_id == 7 and
                                                                       it.subclass_id in MOB_KINDS)
                each = q.value if q else None
                if own:          # a material you gather yourself costs what you'd get for selling it
                    sold = self.sell_value(mid)[0]
                    each = sold if sold > 0 else each
                if each is None:
                    ok = False
                    break
                mats.append((mid, cnt, int(each), own))
                cost += each * cnt
            if not ok:
                continue
            item = self.gd.items.get(r.product_id)
            p = self.price(r.product_id)
            q = ah_sell(p, self.sale_basis)
            sells = q and item and item.bonding != 1 and not ({'hard_to_sell', 'no_sales_data'} &
                                                            set(liquidity(p, min_spd)['flags']))
            # each sale at the lower of the lowest listing and the region's usual sale price: what you can count on
            # (a listing above what buyers usually pay may sit unsold), as the Crafting table's "at the average sale"
            each = q.value if q else 0
            usual = pricing.usual_sale(p)
            if usual and usual < each:
                each = usual
            # after the cut and the deposits lost on listings that don't sell (checklist B3; 0 until measured)
            ah_value = (int((int(each * (1 - self.cut)) - self.lost_deposits(r.product_id)) * r.product_count)
                        if sells else 0)
            ah_value = max(0, ah_value)
            per_day = sold_per_day(p) * self.share                # products your share sells a day
            de = self.disenchant(r.product_id)       # Forever counts or the Classic table, labelled; counted if you can
            learn = self.learn_cost(r)
            if learn is None:                # starting recipes (orange at 1) come with the profession
                learn_cost = 0 if orange <= 1 else None
            else:                            # a recipe item that is not on the AH (a drop) can't be bought
                learn_cost = None if learn.get('cost') is None else int(learn['cost'])
            # every recipe in the game counts (the user, 2026-11-19): one you can't buy with gold now is used only
            # where nothing you can buy gives a point, and the page says where to find it
            find = '' if learn_cost is not None else (
                foreverrecipes_mod.find_how(self._fr_sources(r.spell_id)) or 'unknown')
            options.append(levelling_mod.Option(
                spell_id=r.spell_id, name=r.name, colors=colors, ingredients=int(cost),
                ah_value=ah_value, vendor_value=int(vendor_sell(item) * r.product_count),
                ah_cap=per_day * ah_days / max(r.product_count, 1), ah_per_day=per_day,
                learn=learn_cost, learn_wait=bool((learn or {}).get('wait')),
                learn_how=(learn or {}).get('how', 'starting recipe' if orange <= 1 else ''), product_id=r.product_id,
                mats=mats, de_value=int(de['value'] * r.product_count) if de else 0, de_can=bool(de and de['can']),
                de_source=(de or {}).get('source_kind', ''), find=find))
        training = self.rank_training(profession, skill, target)

        def bulk(mid: int, units: float) -> dict | None:
            """The path's whole need of an AH ingredient at once (checklist B3, an estimate): None if not AH-bought."""
            q = self.cheapest_in_bulk(mid)
            if not q or q.source != 'lowest listing':
                return None
            p = self.price(mid) or {}
            return pricing.bulk_unit(int(p.get('minBuyout') or 0), int(p.get('marketValueRecent') or 0),
                                     int(p.get('numAuctions') or 0), units)
        out = levelling_mod.plan(options, skill, target, known=known, use_de=use_de, training=training, bulk=bulk)
        for m in out['shopping']:
            m['name'] = self.name(m['item_id'])
        who = self.enchanter()
        out['enchanter'] = {'name': who[0], 'skill': who[1]} if who else None
        by_spell = {r.spell_id: r for r in self.gd.recipes if r.profession == profession}
        for st in out['steps']:
            st['product'] = self.name(st['product_id'])
            if not st['known'] and st['spell_id'] in by_spell:
                st['sources'] = self.recipe_sources(by_spell[st['spell_id']])
            st['mats'] = [{'item_id': m, 'name': self.name(m), 'count': c, 'each': e, 'own': own}
                          for m, c, e, own in st['mats']]
        unlocks = []
        for o in crafts or []:
            req = o.detail.get('skill_required') or 0
            if o.kind == 'craft' and o.profession == profession and skill < req <= target \
                    and not (set(o.flags) & {'hard_to_sell', 'no_sales_data', 'price_check_fails', 'unverified_recipe'}):
                at = next((st['cumulative'] for st in out['steps'] if st['to'] >= req), None)
                it = self.gd.items.get(o.item_id)
                unlocks.append({'skill': req, 'title': o.title, 'item_id': o.item_id, 'key': o.key,
                                'name': it.name if it else '', 'quality': it.quality if it else 1,
                                'daily': int(o.detail.get('daily_if_affordable', o.daily) or 0),
                                'profit_unit': o.profit_unit, 'cost_to_reach': at})
        unlocks.sort(key=lambda u: -u['daily'])
        out.update(deposits_measured=bool(self.deposit_rule()), listing_hours=self.listing_hours)
        out.update(profession=profession, unlocks=unlocks[:12], options=len(options), ah_days=ah_days,
                   known=len(known or ()), own_materials=sorted(gather), level=int(self.s.get('level') or 0) or None,
                   cap=int((self.s.get('profession_caps') or {}).get(profession) or 0) or None)
        return out

    # ---------- opportunity builders ----------
    def crafts(self) -> list[Opportunity]:
        out = []
        # Without SkillUpForever nothing can be verified: show every craft flagged "unverified recipe" (kept out of
        # Top picks) rather than an empty Crafting tab (a friend's install showed nothing at all, 2026-11-13).
        include_unverified = self.s.get('include_unverified_recipes', False) or not self.su.thresholds
        for r in self.gd.recipes:
            if r.profession not in PROFESSIONS or not r.reagents:
                continue
            tool, use_item = getattr(r, 'tool_id', 0), getattr(r, 'use_item', 0)
            verified = r.spell_id in self.su.thresholds or bool(tool or use_item)   # item uses: from the game data
            if not verified and not include_unverified:
                continue
            mats, cost, unpriced = [], 0, []
            for mid, cnt in r.reagents:
                q = self.cheapest(mid)
                if not q:
                    unpriced.append(self.name(mid))
                    continue
                cost += q.value * cnt
                mats.append({'item_id': mid, 'name': self.name(mid), 'count': cnt, 'unit': q.value, 'source': q.source,
                             'flags': list(q.flags)})
                if q.source == 'vendor' and 'limited_stock' in q.flags:
                    mats[-1].update(self.after_vendor_stock(mid, q.value))
                made = self.tool_made.get(mid)
                if made:          # Refined Deeprock Salt: costed at what it sells for, but your Salt Shaker makes it
                    mats[-1]['made_with'] = {'tool': self.name(made.tool_id), 'tool_id': made.tool_id,
                                             'key': f'craft:{made.spell_id}',
                                             'cooldown_hours': round(made.cooldown_ms / 3_600_000, 2)}
            if unpriced:
                continue
            unit_val, channel, q = self.sell_value(r.product_id)
            sale_revenue = int(unit_val * r.product_count)
            variants = [('sell', sale_revenue, channel, q, None)] if sale_revenue > cost else []
            de = self.disenchant(r.product_id)
            if de and de['value'] > 0 and int(de['value'] * r.product_count) > max(cost, sale_revenue):
                # craft it to disenchant it: a separate row, labelled, never a Top pick (Classic table)
                variants.append(('disenchant', int(de['value'] * r.product_count), 'disenchant', None, de))
            for variant, revenue, channel, q, de in variants:
                self._craft_row(out, r, variant, revenue, channel, q, de, cost, mats, tool, use_item, verified)
        return out

    def _craft_row(self, out, r, variant, revenue, channel, q, de, cost, mats, tool, use_item, verified):
        """One craft row: sold (variant 'sell'), or disenchanted (variant 'disenchant', Classic table)."""
        mats = [dict(m) for m in mats]          # this row's notes (bulk buying) stay on this row
        cost_in = cost
        profit = revenue - cost
        if variant == 'disenchant':
            # what the markets of its materials take at your share, in crafts a day
            crafts_demand = min((sold_per_day(self.price(m['item_id'])) * self.share / (m['per_de'] * r.product_count)
                                 for m in de['mats'] if m['per_de'] * m['each'] >= 0.2 * max(de['value'], 1)),
                                default=0.0)
        else:
            crafts_demand = self.demand_per_day(r.product_id, channel) / max(r.product_count, 1)
        crafts_uncapped = min(crafts_demand, MAX_UNITS_PER_DAY)          # as if you had the gold for it
        mat_limit = None
        topped_up = [m for m in mats if m.get('then')]    # a vendor's few a restock, then the AH (after_vendor_stock)
        for m in mats:
            if m['source'] == 'vendor' and 'limited_stock' in m['flags']:
                cap = (m.get('vendor_stock') or self.vendor_stock_cap(m['item_id']) or 0) / m['count']
                if m.get('then'):           # beyond the stock: your share of the AH's market a day
                    cap += m['then']['per_day'] / m['count']
                    if cap < crafts_uncapped:
                        mat_limit = m['name']
                crafts_uncapped = min(crafts_uncapped, cap)
            elif m['source'] != 'vendor':
                # you can't buy more of an AH ingredient a day than its market trades at your share
                cap = sold_per_day(self.price(m['item_id'])) * self.share / m['count']
                if cap < crafts_uncapped:
                    crafts_uncapped, mat_limit = cap, m['name']
        market_crafts = crafts_uncapped     # what the market (and the ingredients' markets) take a day at your share
        per_cooldown = cooldown_per_day(r)
        if per_cooldown is not None and per_cooldown < crafts_uncapped:
            crafts_uncapped, mat_limit = per_cooldown, None

        def extra(n: float) -> float:
            """What buying beyond the vendors' stock on the AH adds to n crafts (each copy at the AH price)."""
            return sum(max(0.0, n * m['count'] - m['vendor_stock']) * (m['then']['unit'] - m['unit'])
                       for m in topped_up)
        if topped_up:
            # crafts beyond a vendor's stock cost more: make only as many as still pay (the total is concave in n)
            points = {crafts_uncapped} | {m['vendor_stock'] / m['count'] for m in topped_up
                                          if m['vendor_stock'] / m['count'] < crafts_uncapped}
            crafts_uncapped = max(sorted(points), key=lambda n: n * profit - extra(n))     # a tie: the fewer crafts
        avg_extra = (lambda n: extra(n) / n if n > 0 else 0.0)
        crafts_day = min(crafts_uncapped, self.affordable(cost + avg_extra(crafts_uncapped)))
        beyond = [m for m in topped_up if crafts_uncapped * m['count'] > m['vendor_stock'] + 1e-9]
        total_uncapped = crafts_uncapped * profit - extra(crafts_uncapped)
        if topped_up:                   # the average craft: its share of the dearer AH copies
            n = crafts_day if crafts_day > 0 else crafts_uncapped
            cost = int(round(cost + avg_extra(n)))
            profit = revenue - cost
        # Buying several of an AH ingredient (checklist B3, an estimate; the user's decision of 2026-12-10): the later
        # units cost more than the lowest listing (pricing.bulk_unit). Make as many a day as earn the most at that.
        base_cost = cost
        n0 = crafts_day if crafts_day > 0 else crafts_uncapped
        if n0 > 1:
            tries = sorted({n0} | {n0 * k / 4 for k in (1, 2, 3) if n0 * k / 4 >= 1} | {1.0})
            best_n = max(tries, key=lambda n: (n * (revenue - base_cost - self.bulk_extra(mats, n, mark=False)), -n))
            if best_n < n0:
                crafts_day = min(crafts_day, best_n) if crafts_day > 0 else crafts_day
                crafts_uncapped = min(crafts_uncapped, best_n)
                if mat_limit is None:
                    mat_limit = 'buying more a day costs more than it earns (estimate)'
        bulk_add = self.bulk_extra(mats, max(1.0, crafts_day if crafts_day > 0 else crafts_uncapped))
        if bulk_add:
            cost = base_cost + bulk_add
            profit = revenue - cost
            crafts_day = min(crafts_day, self.affordable(cost))
        # as if you had the gold: the crafts the markets take, each at its bulk estimate and vendor-then-AH price
        total_uncapped = (crafts_uncapped * (revenue - cost_in - self.bulk_extra(mats, max(1.0, crafts_uncapped),
                                                                                mark=False))
                          - extra(crafts_uncapped))
        if variant == 'sell' and profit <= 0:
            return                      # a day's buying (at the estimate) eats the whole profit
        req, exact = self.required_skill(r)
        have = self.profs.get(r.profession)
        flags = list(q.flags) if (q and channel == 'AH') else []
        if not verified:
            flags.append('unverified_recipe')
        if per_cooldown is not None:
            flags.append('cooldown')
            if getattr(r, 'cooldown_group', ''):
                flags.append('shared_cooldown')
        if not exact:
            flags.append('skill_estimated')
        if channel == 'vendor':
            flags.append('sell_to_vendor')
        if any('none_listed' in m['flags'] for m in mats):
            flags.append('mat_not_listed')
        if beyond:
            flags.append('vendor_then_ah')    # the vendor's few, the rest bought on the AH (in the cost)
        # only where the vendor's stock really holds the crafts down: Felcloth Bag sells 0.07 a day, and Vi'el's 2
        # Felcloth cover it; Mooncloth waits for its cooldown. Both showed "ingredient in limited stock" before.
        if any('limited_stock' in m['flags'] and m not in beyond and m['source'] == 'vendor'
               and crafts_uncapped * m['count'] >= (m.get('vendor_stock') or 0) - 1e-9 for m in mats):
            flags.append('limited_mat')
        if any('event_vendor' in m['flags'] for m in mats):
            flags.append('event_vendor')      # an ingredient is only sold during events
        server_mats = None
        if getattr(r, 'client_reagents', None) is not None:     # the server changed what it takes (hotfix cache)
            flags.append('server_mats')
            server_mats = [{'item_id': m, 'name': self.name(m), 'before': a, 'now': b}
                           for m, a, b in gamedata.material_changes(r.client_reagents, r.reagents)]
        if bulk_add:
            flags.append('bulk_estimate')     # buying a day's worth costs more than the lowest listing (estimate)
        if any((m.get('bulk') or {}).get('deep') for m in mats):
            flags.append('bulk_deep')         # a day's worth goes beyond the cheap listings TSM can see
        if self.affordable(cost) < 1:
            flags.append('cant_afford')
        learn = self.learn_cost(r)
        payback = self.learn_payback(r, learn, profit, crafts_day)
        if payback and payback.get('known') is False:
            flags.append('learn_first')       # TSM shows you don't know this recipe yet: its price is in the ranking
            price = payback.get('cost')
            if price and profit * max(1.0, crafts_day * self.learn_days) <= price:
                # the first days' sales (at least one) don't pay for learning it: not a pick (out of Top picks)
                flags.append('slow_payback')
        level_req = (getattr(self.su, 'level_required', None) or {}).get(r.spell_id, 0)
        if r.profession == gamedata.NO_PROFESSION:
            needs, doable = '', True
        elif have is None:
            needs, doable = f'Learn {r.profession}', False
            flags.append('other_profession')
        elif level_req > int(self.s.get('level', 60) or 60):
            needs, doable = f'Level {level_req} to learn it (you are {self.s.get("level")})', False
        elif have < req:
            needs, doable = f'{r.profession} {req}{"" if exact else "~"} (you have {have})', False
        else:
            needs, doable = '', True
        owned = self.owns(tool) if tool else None
        if tool and owned is False:
            flags.append('needs_tool')
            if doable:
                needs, doable = f'Get a {self.name(tool)} (once: you keep it)', False
        elif tool and owned is None:
            flags.append('tool_unchecked')
        tools = self.tools_for(r)                 # a hammer, a Philosopher's Stone, a runed rod
        missing = [t for t in tools if t['have'] is False]
        if missing:
            flags.append('needs_tool')
            if doable:
                needs, doable = f'Get a {missing[0]["name"]} (once: you keep it)', False
        elif any(t['have'] is None for t in tools) and 'tool_unchecked' not in flags:
            flags.append('tool_unchecked')
        if variant == 'disenchant':
            # Forever counts from the product's Wowhead page (2026-12-07), else the Classic table (never a Top pick)
            if de.get('forever'):
                flags.append('forever_disenchant')
                if de.get('small_sample'):
                    flags.append('disenchant_small_sample')
            elif de.get('source_kind') == 'tsm':
                flags.append('tsm_disenchant')         # TSM's estimate table: like the Classic one, never a Top pick
            else:
                flags.append('classic_disenchant')
            if not de['can'] and doable:
                needs, doable = (f"Enchanting {de['skill']}~ on any character to disenchant it"
                                 + (f" ({de['enchanter']} has {de['enchanter_skill']})" if de['enchanter'] else ''), False)
        product = self.gd.items.get(r.product_id)
        count_text = f' x{r.product_count:g}' if r.product_count != 1 else ''
        if use_item:      # "Turn 3 Lesser Eternal Essence into Greater Eternal Essence", "Combine 8 items into ..."
            made = f'{r.product_count:g} {self.name(r.product_id)}' if r.product_count != 1 else self.name(r.product_id)
            title = (f'Turn {r.reagents[0][1]} {self.name(r.reagents[0][0])} into {made}' if len(r.reagents) == 1
                     else f'Combine {sum(c for _, c in r.reagents)} items into {made}')
        else:
            title = (f'{self.name(tool)}: make {self.name(r.product_id)}{count_text}' if tool
                     else f'Craft {self.name(r.product_id)}{count_text}')
        if variant == 'disenchant':
            title = f'Craft {self.name(r.product_id)}{count_text} and disenchant it'
        out.append(Opportunity(
            kind='craft', key=f'craft:{r.spell_id}' if variant == 'sell' else f'craft_de:{r.spell_id}',
            item_id=r.product_id, title=title,
            profit_unit=profit, cost_unit=cost, units_day=round(crafts_day, 2), daily=int(profit * crafts_day),
            doable=doable, needs=needs, profession=r.profession, preferred=r.profession in self.preferred,
            flags=flags,
            detail={'recipe_spell': r.spell_id,
                    'recipe': f'use your {self.name(tool)} to make {self.name(r.product_id)}' if tool else r.name,
                    'tool': {'item_id': tool, 'name': self.name(tool), 'owned': owned,
                             'charges': getattr(r, 'tool_charges', 0)} if tool else None,
                    'tools': tools, 'use_item': use_item or None, 'level_required': level_req or None,
                    'disenchant': de if variant == 'disenchant' else None,
                    'mats': mats, 'revenue': revenue, 'server_mats': server_mats,
                    'sell_channel': channel, 'sell_source': q.source if q else 'vendor',
                    'sell_price': q.value if (q and channel == 'AH') else None,
                    'product_count': r.product_count, 'skill_required': req, 'skill_exact': exact,
                    'thresholds': self.su.thresholds.get(r.spell_id), 'learn': learn, 'learn_payback': payback,
                    # checklist B3: deposits lost on listings that don't sell (in the revenue), buying several (cost)
                    'deposit': (self.deposit_detail(r.product_id, r.product_count)
                                if channel == 'AH' and variant == 'sell' else None),
                    'bulk_extra': bulk_add or None, 'cost_lowest': base_cost if bulk_add else None,
                    'req_level': product.req_level if product else 0,
                    'sold_per_day': sold_per_day(self.price(r.product_id)),
                    'daily_if_affordable': int(total_uncapped), 'limited_by_mat': mat_limit,
                    'cooldown_hours': round(r.cooldown_ms / 3_600_000, 2) if per_cooldown is not None else None,
                    # the cooldown sets the pace (not the market or your gold): the profit comes once a cooldown, on
                    # the day you craft it, so the page shows a craft's profit and how often (the user, 2026-11-20:
                    # "profit a day doesnt make sense on items that have cds, profit is only on craft day")
                    'cooldown_limits': per_cooldown is not None and crafts_day >= per_cooldown * 0.999,
                    'cooldown_group': getattr(r, 'cooldown_group', '') or None,
                    # before the cooldown's limit: how many more a second character could sell (altplanner.py)
                    'market_crafts_day': round(market_crafts, 3),
                    'cooldown_shared_with': sum(1 for x in self.gd.recipes if x is not r and getattr(r, 'cooldown_group', '')
                                                and getattr(x, 'cooldown_group', '') == r.cooldown_group)}))

    def vendor_flips(self) -> list[Opportunity]:
        out = []
        candidates = set(self.su.vendor_prices) | {iid for iid, qi in (self.q.items.items() if self.q else [])
                                                   if qi.get('vendors')} \
            | {i for items in self.wowhead_vendors().values() for i in items}     # Wowhead Forever vendor pages
        for iid in candidates:
            vp = self.vendor_price(iid)
            if not vp:
                continue
            cost, vendors = vp
            if cost <= 0 or not vendors:
                continue
            q = ah_sell(self.price(iid), self.sale_basis)
            if not q:
                continue
            value = proceeds(q, self.cut) - self.lost_deposits(iid)     # deposits lost on unsold listings (B3)
            profit = value - cost
            if profit <= max(25, cost * 0.1):
                continue
            stock = [v['stock'] for v in vendors if v.get('stock')]
            stock_unknown = not any(v.get('stock_known') for v in vendors)
            demand = sold_per_day(self.price(iid)) * self.share
            units_uncapped = min(demand, MAX_UNITS_PER_DAY, max(stock) if stock else MAX_UNITS_PER_DAY)
            units = min(demand, self.affordable(cost), MAX_UNITS_PER_DAY)
            flags = list(q.flags) + [f for f in self.vendor_flags(iid) if f != 'vendor_price_seen']
            if stock:
                flags.append('limited_stock')
                units = min(units, max(stock))
            if stock_unknown and not stock:
                flags.append('stock_unknown')      # no list or visit says how many the vendor has
            if self.affordable(cost) < 1:
                flags.append('cant_afford')
            item = self.gd.items.get(iid)
            out.append(Opportunity(
                kind='vendor_flip', key=f'vflip:{iid}', item_id=iid, title=f'Buy {self.name(iid)} from vendor, sell on AH',
                profit_unit=profit, cost_unit=cost, units_day=round(units, 2), daily=int(profit * units),
                doable=True, flags=flags,
                detail={'vendor_price': cost, 'ah_sell': q.value, 'ah_source': q.source, 'vendors': vendors[:8],
                        'deposit': self.deposit_detail(iid),
                        'vendor_count': len(vendors), 'limited_stock': max(stock) if stock else None,
                        'is_recipe': bool(item and item.class_id == 9),
                        'sold_per_day': sold_per_day(self.price(iid)),
                        'daily_if_affordable': int(profit * units_uncapped)}))
        return out

    def ah_to_vendor(self) -> list[Opportunity]:
        out = []
        for iid, p in self.prices.items():
            item = self.gd.items.get(iid)
            if not item or vendor_sell(item) <= 0 or not pricing.listed(p):     # unconfirmed vendor prices: no flip
                continue
            mb = int(p['minBuyout'])
            if mb >= item.sell_price:
                continue
            profit = item.sell_price - mb
            flags = ['snapshot'] + (['cant_afford'] if self.affordable(mb) < 1 else [])
            if p.get('marketValue') and p['marketValue'] < item.sell_price:
                flags.append('often_below_vendor')
            out.append(Opportunity(
                kind='ah_to_vendor', key=f'ah2v:{iid}', item_id=iid,
                title=f'Buy {self.name(iid)} on AH, sell to vendor',
                profit_unit=profit, cost_unit=mb, units_day=1, daily=profit, doable=True, flags=flags,
                detail={'min_buyout': mb, 'vendor_sell': item.sell_price, 'listings': p.get('numAuctions', 0)}))
        return out

    def realm_dips(self) -> list[Opportunity]:
        """A listing far below what the item has *recently* sold and listed for.

        The game launched in November 2026 and prices are still falling, so 60-day averages
        (historical) mostly reflect launch prices. The relist target is the lowest of: the realm's
        14-day market value, the region's market value, and the region's recorded average sale price.
        """
        out = []
        for iid, p in self.prices.items():
            if not pricing.listed(p):
                continue
            mb = int(p['minBuyout'])
            refs = [v for v in (p.get('marketValue', 0), p.get('regionMarketValue', 0), p.get('regionSale', 0)) if v]
            if len(refs) < 3 or p.get('regionSoldPerDay', 0) < 2 or p.get('regionSalePercent', 0) < 0.15:
                continue
            target = min(refs)
            if mb >= 0.6 * target:
                continue
            profit = int(target * (1 - self.cut)) - self.lost_deposits(iid) - mb
            if profit <= max(100, mb * 0.3):
                continue
            out.append(Opportunity(
                kind='realm_dip', key=f'dip:{iid}', item_id=iid,
                title=f'Buy cheap {self.name(iid)} and relist',
                profit_unit=profit, cost_unit=mb, units_day=1, daily=profit, doable=True,
                flags=['risky', 'snapshot'] + (['cant_afford'] if self.affordable(mb) < 1 else []),
                detail={'min_buyout': mb, 'realm_market': p.get('marketValue', 0),
                        'region_market': p.get('regionMarketValue', 0), 'region_sale': p.get('regionSale', 0),
                        'relist_at': target, 'listings': p.get('numAuctions', 0),
                        'sold_per_day': p.get('regionSoldPerDay', 0), 'sale_rate': p.get('regionSalePercent', 0)}))
        return out

    def best_uses(self) -> dict[int, dict]:
        """For every reagent: the most a unit is worth when crafted into something (value per unit of it).

        'value'/'recipe' is the best recipe overall; 'doable_value'/'doable_recipe' the best one you can make
        now. What something is worth to you today uses the doable one (a recipe needing more skill would
        overstate it); the other shows what levelling would add.

        Never more than buying one costs (the user's decision, 2026-11-20): an ingredient listed on your realm's AH
        is worth at most its price there (`buy_now`), since a looted one only saves buying one; the craft's profit
        is on the craft's own row. Before, the ingredient got the craft's whole margin: a Rugged Hide (7s 77c, 486
        listed) was "worth" 2g 66s at 13:22 and 90s 77c an hour later (2 Cured Rugged Hides minus a 66g salt), and
        every ingredient of a recipe got the same margin. 'margin' keeps the uncapped figure, 'capped' says it was
        cut. Only items nobody lists keep the full crafted worth (with its daily limit, valuation.capped_total).

        The same second opinion as the rows (anomalies.second_opinion, the user's yes of 2026-11-20): a craft that only
        pays at today's unusual prices adds nothing to its ingredients' worth, as its row is kept out of Top picks.
        Cured Rugged Hide lost 10g 70s at typical prices while it gave the hide 2g 66s. Those recipes are listed in
        `self.no_crafted_worth` (Data health)."""
        best: dict[int, dict] = {}
        buy_now: dict[int, int | None] = {}
        self.no_crafted_worth = []
        min_spd = float(self.s.get('min_sold_per_day', 0.5))
        for r in self.gd.recipes:
            if r.profession not in PROFESSIONS or not (r.spell_id in self.su.thresholds or getattr(r, 'use_item', 0)):
                # tools too (the Salt Shaker): one use every 71 h, and Deeprock Salt costs 3s on the AH, so the profit
                # belongs to the tool's own row, not to every Deeprock Salt you hold or farm. Items used up count:
                # a Greater Eternal Essence is worth what 3 Lesser ones sell for if that is more
                continue
            unit_val, channel, sell_q = self.sell_value(r.product_id)
            if channel == 'AH' and {'hard_to_sell', 'no_sales_data'} & set(liquidity(self.price(r.product_id), min_spd)['flags']):
                # a product that (barely) never sells adds nothing to its ingredients: Delicate Arcanite Converter
                # (0 sold a day in the region) made Ironweb Spider Silk "worth 18g 11s if crafted" instead of ~30s
                continue
            revenue = unit_val * r.product_count
            costs, mats = {}, []
            ok = True
            for mid, cnt in r.reagents:
                q = self.cheapest(mid)
                if not q:
                    ok = False
                    break
                costs[mid] = q.value * cnt
                mats.append({'item_id': mid, 'name': self.name(mid), 'unit': q.value, 'count': cnt, 'source': q.source})
            if not ok:
                continue
            so = anomalies.second_opinion(
                _CraftCheck(r.product_id, {'product_count': r.product_count, 'sell_channel': channel, 'revenue': revenue,
                                           'sell_price': sell_q.value if sell_q else 0, 'mats': mats}),
                self.prices, self.cut)
            if so is not None and so['profit'] <= 0:
                self.no_crafted_worth.append({'recipe': r.name, 'profession': r.profession, 'product_id': r.product_id,
                                              'mats': [m['item_id'] for m in mats], 'today': int(revenue - sum(costs.values())),
                                              'typical': so['profit']})
                continue
            req, _ = self.required_skill(r)
            have = self.profs.get(r.profession)
            can = r.profession == gamedata.NO_PROFESSION or (have is not None and have >= req)
            # how many crafts a day the product's market takes at your share (and its cooldown allows)
            # (a product sold to a vendor has no market limit: the usual sanity cap of MAX_UNITS_PER_DAY)
            crafts = self.demand_per_day(r.product_id, channel) / max(r.product_count, 1)
            per_cooldown = cooldown_per_day(r)
            cap_by = 'market'
            if per_cooldown is not None and per_cooldown < crafts:
                crafts, cap_by = per_cooldown, 'cooldown'

            for mid, cnt in r.reagents:
                if self.vendor_price(mid):
                    continue   # vendor mats aren't "your" materials
                margin = (revenue - (sum(costs.values()) - costs[mid])) / cnt
                if mid not in buy_now:
                    buy_now[mid] = self.buy_now(mid)
                cap = buy_now[mid]
                val = min(margin, cap) if cap is not None else margin
                capped = cap is not None and margin > cap
                entry = {'value': int(val), 'margin': int(margin), 'capped': capped, 'buy_now': cap,
                         'recipe': r.name, 'product': self.name(r.product_id),
                         'profession': r.profession, 'doable': can, 'skill': req,
                         'units_per_day': round(crafts * cnt, 2), 'cap_by': cap_by}
                # several recipes can all be capped at the same price: the bigger margin decides between them
                cur = best.get(mid)
                if cur is None:
                    cur = best[mid] = dict(entry, doable_value=None, doable_recipe=None, doable_profession=None,
                                           doable_margin=None, doable_capped=False)
                elif (val, margin) > (cur['value'], cur['margin']):
                    cur.update(entry)
                if can and (cur['doable_value'] is None or (val, margin) > (cur['doable_value'], cur['doable_margin'])):
                    cur['doable_value'], cur['doable_recipe'], cur['doable_profession'] = int(val), r.name, r.profession
                    cur['doable_margin'], cur['doable_capped'] = int(margin), capped
                    # what the product's market absorbs at your share (or the cooldown allows), in units of this
                    # ingredient: crafted worth holds only for that many a day (valuation.capped_total)
                    cur['doable_units_per_day'] = round(crafts * cnt, 2)
                    cur['doable_cap_by'] = cap_by
        return best

    def gathering(self, best_use: dict[int, dict]) -> list[Opportunity]:
        out = []
        rates = {int(k): float(v) for k, v in (self.s.get('farm_rates') or {}).items()}
        made = {r.product_id for r in self.gd.recipes}
        gathered = self.gathered()
        fr = getattr(self.w, 'forever_recipes', None)
        de_mats = {m for prof in ((fr.de_profiles if fr else None) or {}).values() if prof for m, *_ in prof}
        # enchanting materials a profession never makes (essences: only split or combined): from disenchanting too,
        # also where ForeverRecipes' disenchant table is missing
        pro_made = {r.product_id for r in self.gd.recipes if r.profession != gamedata.NO_PROFESSION}
        de_mats |= {i for i, it in self.gd.items.items() if it.class_id == 7 and it.subclass_id == 12 and i not in pro_made}
        for iid, item in self.gd.items.items():
            # processed goods are crafted, not farmed: cooked food/potions, cured hides, cloth bolts. (Some crafted
            # items are also gathered, e.g. Heavy Leather is skinned too, so being craftable alone isn't enough.)
            if iid in made and (item.class_id == 0 or item.name.startswith(('Cured ', 'Bolt of '))):
                continue
            if iid in self.tool_made and not (self.q and any((self.q.items.get(iid) or {}).get(k)
                                                             for k in ('npcDrops', 'objectDrops', 'itemDrops'))):
                continue      # Refined Deeprock Salt: only the Salt Shaker makes it ("Farm" it showed 187g a day)
            is_fish = bool(FISH_WORDS.search(item.name)) and item.class_id in (0, 7, 15) and item.quality <= 2
            if not is_fish and not (item.class_id == 7 and item.subclass_id in GATHER_SOURCE):
                continue
            if iid in made and iid not in de_mats and not self.farm_source(iid, gathered):
                # made by a recipe and nothing else gives it: crafted, not farmed (review 2026-11-20: "Farm Arcanite
                # Bar" showed 341g a day as Mining, Mooncloth 53g, Arcanite Rod 84g, Blackmouth Oil as "fish"; 27
                # such rows). What disenchanting gives (dusts, essences, shards) is farmed by disenchanting.
                continue
            if not is_fish and self.sold_by_vendor(iid):
                continue          # a vendor sells it (Silken Thread): you'd buy it, not farm it (event vendors aside)
            p = self.price(iid)
            if not p:
                continue
            sell, channel, q = self.sell_value(iid)
            use = best_use.get(iid)
            demand = sold_per_day(p) * self.share
            rate = rates.get(iid)
            value, how, cap = sell, f'Sell ({channel})', None
            if use and (use.get('doable_value') or 0) > value:
                value, how = use['doable_value'], f"{use['doable_profession']}: {use['doable_recipe']}"
                if use.get('doable_capped'):
                    how += " (at what buying one costs: the craft's own profit is on its Crafting row)"
                cap = use.get('doable_units_per_day')
                if cap is not None and cap < valuation.CRAFT_DEMAND:
                    how += f' (crafted worth for up to {valuation.per_day_text(cap)}; the rest sold)'
            if value <= 0:
                continue
            # crafted worth only for as many a day as the recipe can use; the rest at the sale price (2026-11-15)
            daily = valuation.capped_total(value, cap, sell, demand)
            unit = daily / demand if demand > 0 else valuation.capped_total(value, cap, sell, 1)
            prof = 'Fishing' if is_fish else self.gather_profession(iid, item, gathered)
            source = 'Fishing' if is_fish else (prof or ('Mobs' if item.subclass_id in GATHER_PROFESSION
                                                          else GATHER_SOURCE.get(item.subclass_id, 'Gathering')))
            doable = prof is None or prof in self.profs
            out.append(Opportunity(
                kind='gather', key=f'gather:{iid}', item_id=iid, title=f'Farm {item.name}',
                profit_unit=int(unit), cost_unit=0, units_day=round(demand, 2), daily=int(daily),
                gph=int(valuation.capped_total(value, cap, sell, rate)) if rate else None, doable=doable,
                needs='' if doable else f'Learn {prof}', profession=prof, preferred=prof in self.preferred,
                flags=list(q.flags) if q else [],
                detail={'source': source, 'best_use': how, 'sell_value': sell, 'craft_use': use,
                        'sell_channel': channel if value == sell else 'craft',
                        'sold_per_day': sold_per_day(p), 'your_rate_per_hour': rate,
                        'drops_from': len((self.q.items.get(iid) or {}).get('npcDrops') or []) if self.q else 0}))
        return out

    def activity_zones(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Measured gold/hour per zone and activity, from ForeverMoneyBridge's loot log (real active time)."""
        out = []
        activity = (getattr(self.w, 'profile', None) or {}).get('activity') or {}
        label = {'fishing': 'Fish', 'skinning': 'Skin', 'herbalism': 'Gather herbs', 'mining': 'Mine', 'mobs': 'Kill mobs'}
        prof = {'fishing': 'Fishing', 'skinning': 'Skinning', 'herbalism': 'Herbalism', 'mining': 'Mining'}
        for zone, acts in activity.items():
            for act, a in (acts or {}).items():
                seconds = float(a.get('seconds') or 0)
                loots = int(a.get('loots') or 0)
                if loots <= 0:
                    continue
                total, rows = 0, []
                for iid, count in (a.get('items') or {}).items():
                    iid = int(iid)
                    val = self.fish_value(iid, best_use)
                    total += val * int(count)
                    rows.append({'item_id': iid, 'name': self.name(iid), 'count': int(count), 'value': val,
                                 'share': round(int(count) / loots, 3)})
                rows.sort(key=lambda r: -r['value'] * r['count'])
                # never a gold/hour: time logged in a zone includes questing, travel and breaks (user, 2026-11-14)
                gph = None
                flags = ['your_log']
                if loots < 30:
                    flags.append('small_sample')
                out.append(Opportunity(
                    kind='fishing_zone' if act == 'fishing' else 'farm_zone', key=f'zone:{act}:{zone}',
                    item_id=rows[0]['item_id'] if rows else 0, title=f'{label.get(act, act)} in {zone}',
                    profit_unit=int(total / loots), cost_unit=0, units_day=0, daily=0, gph=gph,
                    doable=act not in prof or prof[act] in self.profs, profession=prof.get(act),
                    preferred=prof.get(act) in self.preferred, flags=flags,
                    detail={'zone': zone, 'activity': act, 'loots': loots, 'minutes': round(seconds / 60, 1),
                            'fish': rows, 'casts': loots, 'caught': loots, 'got_away': 0, 'source': 'ForeverMoneyBridge'}))
        return out

    def skinning_spots(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Skinning spots per zone from Wowhead Forever "Skinned from" counts (see skinning.py)."""
        table = skinning.mobs(getattr(self.w, 'forever_skinning', None) or {})
        if not table:
            return []
        for m in table.values():          # item pages' rows carry ids only: names and levels from QuestieDB (Forever)
            qn = (self.q.npcs.get(m['npc']) if self.q else None) or {}
            m['name'] = m['name'] or qn.get('name') or f"mob {m['npc']}"
            if not m['max_level']:
                m['min_level'], m['max_level'] = qn.get('minLevel') or 0, qn.get('maxLevel') or 0
        level = int(self.s.get('level', 1) or 1)
        skill = self.profs.get('Skinning')
        # pace is the setting only: your logged skinning time includes questing and travel (user, 2026-11-14)
        per_hour = float(self.s.get('kills_per_hour', 60) or 60)
        value_of = lambda iid, share=1.0: self.loot_worth(iid, best_use, share, per_hour)
        # skinning items Wowhead Forever pages are not read for yet (the flag goes once all are read)
        not_read = list(((getattr(self.w, 'forever_skinning', None) or {}).get('not_read') or {}).values())
        out = []
        for sp in skinning.spots(table, value_of, lambda z: self.gd.zones.get(z, f'zone {z}'), skill, level):
            if sp['value'] <= 0:
                continue
            usable = [m for m in sp['mobs'] if m['can_skin'] and m['can_kill']]
            top = (usable or sp['mobs'])[:3]
            flags = ['wowhead_forever'] + (['skins_partial'] if not_read else []) + ['skill_classic_rule', 'assumed_kill_rate']
            if sp['skins'] < skinning.SOLID_SAMPLE:
                flags.append('small_sample')
            needs = ''
            if not sp['doable']:
                if skill is None:
                    needs = 'Learn Skinning'
                elif skill < sp['skill_needed']:
                    needs = f'Skinning {sp["skill_needed"]} (you have {skill}; Classic rule)'
                else:
                    needs = f'level {max(1, sp["min_level"] - skinning.LEVEL_REACH)}+ (you are {level})'
            best_item = max(top[0]['items'], key=lambda i: top[0]['items'][i] * value_of(i, top[0]['items'][i])) if top else 0
            mobs = [{'npc': m['npc'], 'name': m['name'], 'levels': f"{m['min_level']}-{m['max_level']}",
                     'skinned': m['skinned'], 'value': m['value'], 'skill_needed': m['skill_needed'],
                     'can_skin': m['can_skin'], 'can_kill': m['can_kill'],
                     'items': sorted(({'item_id': i, 'name': self.name(i), 'share': round(s, 3), 'value': value_of(i, s)}
                                      for i, s in m['items'].items()), key=lambda x: -x['share'] * x['value'])}
                    for m in sp['mobs'][:12]]
            out.append(Opportunity(
                kind='skin_spot', key=f'skin:{sp["zone_id"]}', item_id=best_item,
                title=f'Skin in {sp["zone"]}: ' + ', '.join(m['name'] for m in top),
                profit_unit=sp['value'], cost_unit=0, units_day=0, daily=0, gph=int(sp['value'] * per_hour),
                doable=sp['doable'], needs=needs, profession='Skinning', preferred='Skinning' in self.preferred,
                flags=flags,
                detail={'zone': sp['zone'], 'zone_id': sp['zone_id'], 'mobs': mobs, 'skins': sp['skins'],
                        'levels': f"{sp['min_level']}-{sp['max_level']}", 'skins_per_hour': round(per_hour, 1),
                        'pace_source': 'your skins-per-hour setting', 'skins_not_read': not_read,
                        'source': 'Wowhead Forever "Skinned from" counts'}))
        return out

    def mob_spots(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Mob farming, one row per mob: Wowhead Forever "Dropped by" counts from item pages read by hand (only those
        items: a floor until the mob's own page is read), plus a skin if you can skin it. Kills per hour: Settings."""
        mobs = wowhead_items.mob_drops(getattr(self.w, 'forever_pages', None) or {})
        # what a pickpocket gives (2026-12-11, the user: "it should include pickpocketing" for a rogue): one pick a
        # kill, counted when the character you play is a rogue, shown otherwise; coins: not on any page, not counted
        picks = wowhead_items.pickpocket_loot(getattr(self.w, 'forever_pages', None) or {})
        rogue = str(self.s.get('class') or '').upper() == 'ROGUE'
        # a mob's own page read: every drop it has (greys and gear too) and its Quick Facts: the coins a kill gives
        # ("Worth"), health and level (2026-11-20 reading session, docs/plans/mob-farming-review.md)
        npc_pages = (getattr(self.w, 'forever_pages', None) or {}).get('npcs') or {}
        # Everloot fills gaps where Wowhead Forever has no rate (30+ loot windows only, labelled, never Top picks)
        everloot_mod.fill_mob_gaps(mobs, getattr(self.w, 'everloot', None) or {})
        if not mobs:
            return []
        q, gd = self.q, self.gd
        skins = skinning.mobs(getattr(self.w, 'forever_skinning', None) or {})
        level = int(self.s.get('level', 1) or 1)
        skill = self.profs.get('Skinning')
        per_hour = float(self.s.get('kills_per_hour', 60) or 60)    # the setting only, never your logged time
        target = float(self.s.get('farm_target_gold') or FARM_TARGET_GOLD) * COPPER_PER_GOLD
        out = []
        for npc, m in mobs.items():
            qn = (q.npcs.get(npc) if q else None) or {}
            sk = skins.get(npc)
            skin_need = skinning.skill_needed(sk['max_level']) if sk else None
            can_skin = bool(sk) and skill is not None and skill >= skin_need
            # what one kill gives of each item (drops, and the skin if you can skin it): an hour's loot sets how many
            # of an item count at its crafted worth (loot_worth)
            per_kill = dict(m['items'])
            if can_skin:
                for i, share in sk['items'].items():
                    per_kill[i] = per_kill.get(i, 0) + share
            pick = picks.get(npc)
            # an item's pick rate counts from 50+ picks only (SOLID): a mob's own Pickpocketing tab can rest on 15
            solid = {i for i, (_, n) in (pick or {}).get('counts', {}).items() if n >= wowhead_items.SOLID}
            if pick and rogue:
                for i in solid:
                    per_kill[i] = per_kill.get(i, 0) + pick['items'][i]
            skin_items = (sk or {}).get('items') or {}
            facts = (npc_pages.get(str(npc)) or {}).get('facts') or {}
            hi = m['max_level'] or qn.get('maxLevel') or (sk or {}).get('max_level')
            # a mob above your reach: the pace once you can farm it (at the level its "needs level" note asks for)
            pace, pace_note = self.kill_pace(per_hour, max(level, (hi or 0) - skinning.LEVEL_REACH), hi,
                                             facts.get('health'), level)
            alone = pace                          # its own pace, before the spawn cap: farm areas share time by it
            # no more kills an hour than its spawn points in the zone allow (the user, 2026-12-11: "Yes, cap them")
            spawn = self.spawn_cap(npc, next((z for z in m['zones'] if z and z > 0), None) or qn.get('zoneID'))
            capped = bool(spawn and spawn['cap'] < pace)
            if capped:
                pace = spawn['cap']
                pace_note += (f"; at most {spawn['cap']:.0f} an hour here: {spawn['points']} spawn points in the zone "
                              f"(QuestieDB, Forever) x 60 / {spawn['respawn']:g} minutes to respawn ({spawn['source']}), "
                              f"standing still")
            # a busy farm: others get some of them first, and the time spent looking for the rest kills nothing
            share, busy = self.busy_share(npc)
            if share < 1:
                pace *= share
                pace_note += (f"; x {share:.2f} on a busy farm (a guess from Wowhead Forever's counts: "
                              f"{busy['per_day']:.1f} loots a spawn point a day, {busy['per_day'] / busy['typical']:.1f} "
                              f"times the typical {busy['typical']:.1f} of mobs within {BUSY_BAND} levels of it)")
            value_of = lambda i: self.loot_worth(i, best_use, per_kill.get(i) or skin_items.get(i, 0), pace)
            from_everloot = m.get('everloot_items') or set()
            # with the mob's own page read, a drop whose item page has more kills of this mob takes its rate from there
            from_item_pages = m.get('from_item_pages') or set()
            drops = sorted(({'item_id': i, 'name': self.name(i), 'per_kill': round(c, 4), 'value': value_of(i),
                             'count': m['counts'][i][0], 'looted': m['counts'][i][1],
                             'source': 'Everloot' if i in from_everloot else 'Wowhead Forever',
                             'item_page': i in from_item_pages,
                             'stacks_other_page': i in (m.get('stacks_from_other') or set())}
                            for i, c in m['items'].items()),
                           key=lambda d: -d['per_kill'] * d['value'])
            for d in drops:
                d['per_hour'] = round(d['per_kill'] * pace, 2)
                d['rare'] = d['per_kill'] * pace < RARE_PER_HOUR
            drop_value = sum(d['per_kill'] * d['value'] for d in drops)
            rare_value = sum(d['per_kill'] * d['value'] for d in drops if d['rare'])
            skin_value = sum(share * value_of(i) for i, share in skin_items.items())
            coins = int(facts.get('worth') or 0)          # 0 when the page shows none (elementals, most beasts)
            picked = []
            if pick:
                picked = sorted(({'item_id': i, 'name': self.name(i), 'per_pick': round(c, 4), 'value': value_of(i),
                                  'count': pick['counts'][i][0], 'picked': pick['counts'][i][1],
                                  'per_hour': round(c * pace, 2), 'rare': c * pace < RARE_PER_HOUR,
                                  'small': i not in solid}
                                 for i, c in pick['items'].items()), key=lambda d: (d['small'], -d['per_pick'] * d['value']))
            pick_value = sum(d['per_pick'] * d['value'] for d in picked if not d['small'])
            pick_rare = sum(d['per_pick'] * d['value'] for d in picked if d['rare'] and not d['small'])
            if rogue:
                rare_value += pick_rare
            value = drop_value + (skin_value if can_skin else 0) + coins + (pick_value if rogue else 0)
            if value <= 0:
                continue
            lo = m['min_level'] or qn.get('minLevel') or (sk or {}).get('min_level')
            zone = next((z for z in m['zones'] if z and z > 0), None) or qn.get('zoneID')
            cls = m['classification'] if m['classification'] is not None else qn.get('rank')
            name = qn.get('name') or m['name'] or f'mob {npc}'
            can_kill = bool(hi) and hi <= level + skinning.LEVEL_REACH
            flags = (['wowhead_forever'] if len(from_everloot) < len(m['items']) else []) + ['kills_from_settings']
            if from_everloot:
                flags.append('everloot')
            if not m['complete']:
                flags.append('drops_partial')
            if m['small_sample']:
                flags.append('small_sample')
            if cls in ELITE:
                flags.append('elite')
            if zone and gamedata.is_instance(gd, zone):
                flags.append('dungeon')
            if sk and not can_skin:
                flags.append('skin_extra')
            if capped:
                flags.append('spawn_capped')            # its few spawn points set the pace, not the setting
            if share < BUSY_FLAG:
                flags.append('busy_farm')               # others farm it too (a guess from Wowhead's counts)
            if picked and pick_value > 0:
                flags.append('pickpocket' if rogue else 'pickpocket_extra')
            elif picked:
                flags.append('pickpocket_small')       # picks recorded, all from too few to count
            if rare_value > value / 2:
                flags.append('rare_drops')
            hourly = not ({'elite', 'dungeon'} & set(flags))
            steady_gph = int((value - rare_value) * pace) if hourly else None
            if steady_gph and steady_gph >= target:
                flags.append('meets_target')
            needs = '' if can_kill else (f'level {max(1, hi - skinning.LEVEL_REACH)}+ (you are {level})' if hi
                                         else 'its level is unknown')
            zname = gd.zones.get(zone, f'zone {zone}') if zone else 'unknown zone'
            out.append(Opportunity(
                kind='mob_spot', key=f'mob:{npc}', item_id=drops[0]['item_id'] if drops else 0,
                title=f'Kill {name} in {zname}', profit_unit=int(value), cost_unit=0, units_day=0, daily=0,
                # elites, bosses and dungeon mobs can't be killed at the kills-per-hour pace: value per kill only
                gph=None if {'elite', 'dungeon'} & set(flags) else int(value * pace),
                doable=can_kill, needs=needs, profession=None, preferred=False, flags=flags,
                detail={'npc': npc, 'zone': zname, 'zone_id': zone, 'levels': f'{lo or "?"}-{hi or "?"}',
                        'classification': cls, 'looted': m['looted'], 'own_looted': m.get('own_looted'),
                        'drops': drops[:12],
                        'drop_value': int(drop_value), 'skin_value': int(skin_value), 'can_skin': can_skin,
                        'coins': coins, 'own_page': bool(m['complete']), 'health': facts.get('health'),
                        # gold an hour from drops you get at least once an hour (and coins, the skin), and from rarer
                        # ones (RARE_PER_HOUR): mob farming ranks by the steady part
                        'steady_value': int(value - rare_value), 'rare_value': int(rare_value),
                        'steady_gph': steady_gph, 'rare_gph': int(rare_value * pace) if hourly else None,
                        'target': int(target),
                        'rare_items': [{'item_id': d['item_id'], 'name': d['name'], 'one_in': round(d['looted'] / d['count'])
                                        if d['count'] else None, 'per_hour': d['per_hour']}
                                       for d in drops if d['rare'] and d['value'] > 0][:3],
                        'spawn_points': spawn['points'] if spawn else None, 'respawn_min': spawn['respawn'] if spawn else None,
                        'kill_cap': round(spawn['cap'], 1) if spawn else None,
                        'pickpocket': picked[:10], 'pickpocket_value': int(pick_value), 'pickpocket_counted': rogue,
                        'pickpocketed': pick['looted'] if pick else 0, 'pickpocket_own_page': bool(pick and pick['complete']),
                        'skin_needed': skin_need, 'kills_per_hour': round(pace, 1), 'kill_pace': round(alone, 2),
                        'share': round(share, 3), 'busy': busy,
                        'pace_source': pace_note, 'read': m['read'],
                        'source': 'Wowhead Forever "Dropped by" counts' + (' and "Skinned from" counts' if sk else '')
                                  + (' and "Pick pocketed from" counts' if picked and rogue else '')}))
        return out

    def spawn_cap(self, npc: int, zone: int | None) -> dict | None:
        """The most kills an hour a mob's spawn points allow, standing still: its spawn points in the zone (QuestieDB,
        Forever; the zone with the most if the row's zone has none) x 60 / its respawn minutes (WoW Classic's database,
        classicspawns.py: a labelled guide; the typical open-world respawn for a mob new in Forever). None when its
        spawn points or every respawn time are unknown. Eastern Plaguelands' 8 Blighted Horror points at 5.75 minutes:
        83 an hour. Travel between them is not counted, so it is an upper bound (the user, 2026-12-11)."""
        respawn = getattr(self.w, 'classic_respawn', None) or {}
        spawns = ((self.q.npcs.get(npc) or {}).get('spawns') if self.q else None) or {}
        if not respawn or not isinstance(spawns, dict):
            return None
        count = lambda pts: sum(1 for p in pts or [] if p and p[0] is not None and p[0] > 0)
        points = count(spawns.get(zone)) if zone in spawns else max((count(v) for v in spawns.values()), default=0)
        if not points:
            return None
        minutes, source = self.respawn_of(npc)
        if not minutes:
            return None
        return {'points': points, 'respawn': minutes, 'cap': points * 60 / minutes, 'source': source}

    def traffic(self) -> dict[int, dict]:
        """npc -> how busy it is: {'loots', 'read', 'days' (since Forever opened), 'points' (its open-world spawn
        points, QuestieDB), 'per_day' (loots a spawn point a day), 'level'}, for every mob Wowhead Forever's pages
        read so far count. Wowhead counts only the players who share their data with it, so the numbers compare mobs
        with each other; they are not how many players kill it."""
        if '_traffic' in self.__dict__:
            return self._traffic
        out: dict[int, dict] = {}
        q, gd = self.q, self.gd
        for npc, t in wowhead_items.mob_traffic(getattr(self.w, 'forever_pages', None) or {}).items():
            qn = (q.npcs.get(npc) if q else None) or {}
            spawns = qn.get('spawns') if isinstance(qn.get('spawns'), dict) else {}
            points = sum(1 for z, pts in spawns.items() if int(z) > 0 and not gamedata.is_instance(gd, int(z))
                         for p in pts or [] if p and p[0] is not None and p[0] > 0)
            try:
                days = (date.fromisoformat(t['read']) - FOREVER_OPENED).days
            except ValueError:
                continue
            if points and days > 0:
                out[npc] = {**t, 'days': days, 'points': points, 'per_day': t['loots'] / points / days,
                            'level': qn.get('maxLevel') or qn.get('minLevel')}
        self._traffic = out
        return out

    def busy_share(self, npc: int) -> tuple[float, dict | None]:
        """The share of a mob's spawns you get where others farm it too (the user's choice of 2026-12-14: "Guess from
        Wowhead"): 1 while its loots a spawn point a day are at most BUSY_SLACK times what is typical for mobs within
        BUSY_BAND levels of it (the median, mobs with 3+ spawn points; the counts aren't more precise than that: a
        launch date a day off moves an early page's rate by 14%); above that, BUSY_SLACK x typical / its own (2.5 times
        the typical traffic leaves you half), at least BUSY_FLOOR. Black Slayer, 11.5 a point a day in Blasted Lands
        against a typical 5.0: 54%. A guess: Wowhead counts only some players. Setting busy_farms off: always 1."""
        if not self.s.get('busy_farms', True):
            return 1.0, None
        tr = self.traffic()
        me = tr.get(npc)
        if not me or not me['level']:
            return 1.0, None
        bands = self.__dict__.setdefault('_busy_bands', {})
        lv = int(me['level'])
        if lv not in bands:
            vals = [x['per_day'] for x in tr.values() if x['level'] and abs(int(x['level']) - lv) <= BUSY_BAND
                    and x['points'] >= 3]
            bands[lv] = (statistics.median(vals), len(vals)) if len(vals) >= BUSY_MIN_MOBS else (None, len(vals))
        typical, n = bands[lv]
        if not typical:
            return 1.0, None
        share = min(1.0, max(BUSY_FLOOR, BUSY_SLACK * typical / me['per_day']))
        return share, {**me, 'typical': round(typical, 2), 'per_day': round(me['per_day'], 2), 'mobs': n,
                       'share': round(share, 3)}

    def respawn_of(self, npc: int) -> tuple[float | None, str]:
        """A mob's respawn minutes and where they come from: WoW Classic's database (classicspawns.py, a labelled
        guide: no Forever source has them), else the typical WoW Classic respawn for a mob new in Forever."""
        respawn = getattr(self.w, 'classic_respawn', None) or {}
        minutes = respawn.get(str(npc))
        if minutes:
            return minutes, 'WoW Classic'
        typical = classicspawns.typical(respawn) if respawn else None
        return (typical, 'the typical WoW Classic respawn: this mob is new in Forever') if typical else (None, '')

    def farm_areas(self, rows: list[Opportunity]) -> list[Opportunity]:
        """Farm areas (to-do C5, farmareas.py): the densest spots of each open-world zone where mobs with a Mob
        farming row spawn together, kills spread over them by spawn points and capped by respawn, with the chests
        (rows of their own) and herb and ore nodes in the circle listed beside, never counted. Hostile mobs there with
        no drop data are named too (not counted). Not in Top picks, the plan or what your time is worth (first
        version, 2026-12-14)."""
        q, gd = self.q, self.gd
        if not q or not gd:
            return []
        parents = getattr(q, 'parent_zones', None) or {}
        zone_of = lambda z: z if z in gd.zones else parents.get(z, z)
        world = lambda z: z > 0 and z in gd.zones and not gamedata.is_instance(gd, z)

        def points(spawns) -> dict[int, list[tuple[float, float]]]:
            out: dict[int, list] = {}
            for z, pts in (spawns.items() if isinstance(spawns, dict) else []):
                z = zone_of(int(z))
                if world(z):
                    out.setdefault(z, []).extend((p[0], p[1]) for p in pts or []
                                                 if p and p[0] is not None and p[0] > 0 and p[1] is not None)
            return out

        mob_rows = [o for o in rows if o.kind == 'mob_spot' and o.gph and not ({'elite', 'dungeon'} & set(o.flags))]
        by_zone: dict[int, list[dict]] = {}
        counted = set()
        for o in mob_rows:
            npc, d = o.detail['npc'], o.detail
            counted.add(npc)
            minutes, source = self.respawn_of(npc)
            for z, pts in points((q.npcs.get(npc) or {}).get('spawns')).items():
                if pts:
                    by_zone.setdefault(z, []).append({
                        'row': o, 'npc': npc, 'name': (q.npcs.get(npc) or {}).get('name') or f'mob {npc}', 'points': pts,
                        'pace': d.get('kill_pace') or d.get('kills_per_hour') or 60, 'respawn': minutes,
                        'share': d.get('share', 1.0), 'respawn_source': source, 'value': o.profit_unit,
                        'steady': d.get('steady_value', o.profit_unit)})
        if not by_zone:
            return []
        # beside an area: chests with a row of their own, herb and ore nodes, and hostile mobs with no drop data yet
        chests: dict[int, list] = {}
        for o in rows:
            if o.kind == 'object_spot' and o.detail.get('object'):
                for z, pts in points((q.objects.get(o.detail['object']) or {}).get('spawns')).items():
                    chests.setdefault(z, []).append((o, pts))
        gl_types = (getattr(self.w, 'gatherlite', None) or {}).get('types') or {}
        herb_names = {it.name for it in gd.items.values() if it.class_id == 7 and it.subclass_id == 9}
        node_pts: dict[int, list] = {}
        for oid, ob in (q.objects or {}).items():
            name = ob.get('name') or ''
            kind = gl_types.get(oid)
            kind = kind if kind in ('herb', 'ore') else ('ore' if ORE_NODE.search(name) else
                                                          'herb' if nodes.node_kind(name, herb_names) else None)
            if kind:
                for z, pts in points(ob.get('spawns')).items():
                    if z in by_zone:
                        node_pts.setdefault(z, []).append((name, kind, pts))
        others: dict[int, list] = {}
        for npc, n in (q.npcs or {}).items():
            if npc in counted or n.get('friendlyToFaction'):
                continue
            for z, pts in points(n.get('spawns')).items():
                if z in by_zone:
                    others.setdefault(z, []).append((npc, n, pts))
        level = int(self.s.get('level', 1) or 1)
        target = float(self.s.get('farm_target_gold') or FARM_TARGET_GOLD) * COPPER_PER_GOLD
        per_hour = float(self.s.get('kills_per_hour', 60) or 60)
        out = []
        for z, mobs in by_zone.items():
            zname = gd.zones.get(z, f'zone {z}')
            for a in farmareas.find(mobs):
                cx, cy = a['centre']
                inside = lambda pts: farmareas.count_inside(pts, (cx, cy))
                here = sorted(a['per'].items(), key=lambda kv: -kv[1]['kills'] * mobs[kv[0]]['value'])
                mob_list = []
                for i, p in here:
                    m, o = mobs[i], mobs[i]['row']
                    mob_list.append({
                        'npc': m['npc'], 'name': m['name'], 'key': o.key, 'levels': o.detail.get('levels'),
                        'doable': o.doable, 'needs': o.needs, 'points': p['points'],
                        'respawn_min': m['respawn'], 'respawn_source': m['respawn_source'],
                        'kills': round(p['kills'], 1), 'cap': round(p['cap'], 1) if p['cap'] is not None else None,
                        'capped': p['capped'], 'pace': round(m['pace'], 1), 'value': int(m['value']),
                        'share': m['share'],
                        'steady': int(m['steady']), 'gph': int(p['kills'] * m['value']),
                        'drops_partial': 'drops_partial' in o.flags})
                lo_level = min((int(str(x['levels']).split('-')[0]) for x in mob_list
                                if str(x['levels']).split('-')[0].isdigit()), default=0)
                chest_list = sorted(({'object': o.detail['object'], 'name': o.detail.get('name') or o.title,
                                      'key': o.key, 'points': inside(pts), 'value': int(o.profit_unit)}
                                     for o, pts in chests.get(z, []) if inside(pts)), key=lambda c: -c['value'])
                # nodes by kind: the distinct spots in the circle (several ores share the same spots, as QuestieDB
                # lists them: Gold, Mithril and Truesilver at the same 9), and each herb or ore that can appear there
                spots: dict[str, set] = {}
                names_at: dict[str, dict[str, int]] = {}
                r2 = farmareas.RADIUS ** 2
                for name, kind, pts in node_pts.get(z, []):
                    near = {(round(x, 1), round(y, 1)) for x, y in pts if (x - cx) ** 2 + (y - cy) ** 2 <= r2}
                    if near:
                        spots.setdefault(kind, set()).update(near)
                        these = names_at.setdefault(kind, {})
                        these[name] = these.get(name, 0) + len(near)
                node_list = [{'kind': k, 'spots': len(spots[k]),
                              'names': [{'name': n, 'points': c} for n, c in
                                        sorted(names_at[k].items(), key=lambda kv: -kv[1])][:6]}
                             for k in sorted(spots, key=lambda k: -len(spots[k]))]
                other_list = []
                for npc, n, pts in others.get(z, []):
                    k = inside(pts)
                    hi = n.get('maxLevel') or 0
                    if k and hi >= lo_level - 5:           # not the critters
                        other_list.append({'npc': npc, 'name': n.get('name') or f'mob {npc}', 'points': k,
                                           'levels': f"{n.get('minLevel') or '?'}-{hi or '?'}"})
                other_list.sort(key=lambda x: -x['points'])
                doable = all(x['doable'] for x in mob_list)
                gph, steady = int(a['gph']), int(a['steady'])
                flags = ['wowhead_forever', 'kills_from_settings', 'classic_respawn']
                for f in ('drops_partial', 'small_sample', 'everloot', 'pickpocket'):
                    if any(f in mobs[i]['row'].flags for i in a['per']):
                        flags.append(f)
                if a['busy'] < 0.95:
                    flags.append('respawn_wait')           # every mob capped: part of the hour is waiting
                if any(x['share'] < BUSY_FLAG for x in mob_list):
                    flags.append('busy_farm')              # others farm some of its mobs too (a guess)
                spawn_points = sum(x['points'] for x in mob_list)
                others_points = sum(x['points'] for x in other_list)
                if others_points >= OTHERS_SHARE * spawn_points:
                    flags.append('others_here')            # mobs with no drop data may be in the way
                if steady >= target:
                    flags.append('meets_target')
                rare: dict[int, dict] = {}                  # the rare drops behind it, for the steady column's hover
                for i in a['per']:
                    for r in mobs[i]['row'].detail.get('rare_items') or []:
                        rare.setdefault(r['item_id'], r)
                names = [x['name'] for x in mob_list]
                title = (f'Farm {zname} around {cx:.0f}, {cy:.0f}: ' + ', '.join(names[:3])
                         + (f' and {len(names) - 3} more' if len(names) > 3 else ''))
                kills = a['kills']
                out.append(Opportunity(
                    kind='farm_area', key=f'area:{z}:{cx:.0f}:{cy:.0f}',
                    item_id=mobs[here[0][0]]['row'].item_id, title=title,
                    profit_unit=int(gph / kills) if kills else 0, cost_unit=0, units_day=0, daily=0, gph=gph,
                    doable=doable, needs=next((x['needs'] for x in mob_list if not x['doable']), ''),
                    profession=None, preferred=False, flags=flags,
                    detail={'zone': zname, 'zone_id': z, 'centre': [round(cx, 1), round(cy, 1)],
                            'radius': farmareas.RADIUS, 'mobs': mob_list, 'kills_per_hour': round(kills, 1),
                            'busy': a['busy'], 'steady_gph': steady, 'rare_gph': gph - steady, 'target': int(target),
                            'rare_items': list(rare.values())[:3],
                            'spawn_points': spawn_points, 'others_points': others_points, 'chests': chest_list[:8],
                            'nodes': node_list,
                            'others': other_list[:6], 'kills_setting': per_hour, 'level': level,
                            'source': 'QuestieDB spawn points (Forever), the Mob farming rows (Wowhead Forever counts), '
                                      'respawn minutes from WoW Classic\'s database'}))
        return out

    def kill_pace(self, per_hour: float, level: int, mob_level, health=None, yours: int | None = None) -> tuple[float, str]:
        """Kills an hour of one mob: the kills-per-hour setting is for a typical normal mob of your level; a mob with
        more health takes longer, one with less dies faster (between PACE_MIN and PACE_MAX times the setting). Its
        health: its Wowhead Forever page (Quick Facts) when read, else the typical health at its level (MOB_HEALTH,
        a WoW Classic rule). level: yours, or the level a mob above your reach needs (yours: your own, for the
        note). Returns (kills an hour, how it was worked out, in plain words)."""
        ref = typical_health(level)
        hp, src = (max(health), 'its Wowhead Forever page') if health else (typical_health(mob_level), f'typical at level {int(mob_level)}, WoW Classic rule') if mob_level else (None, '')
        if not ref or not hp:
            return per_hour, 'your kills-per-hour setting (its level is unknown)'
        factor = min(PACE_MAX, max(PACE_MIN, ref / hp))
        whose = 'your level' if not yours or yours >= level else f'level {level}, the level you need for it'
        return per_hour * factor, (f'your setting ({per_hour:g} an hour for a typical mob of {whose}, {ref:,} health) x '
                                   f'{factor:.2f}: it has {hp:,} health ({src})')

    def zone_level(self, zone_id: int) -> float | None:
        """How high a zone's mobs are: the 25th percentile of its hostile mobs' levels in QuestieDB's Forever data
        (Winterspring 55, Felwood 51, Stranglethorn Vale 35, The Barrens 15); None with under 10 mobs known."""
        cache = self.__dict__.setdefault('_zone_levels', None)
        if cache is None:
            cache = {}
            for n in ((self.q.npcs.values() if self.q else []) or []):
                sp = n.get('spawns')
                lo, hi = n.get('minLevel') or 0, n.get('maxLevel') or 0
                if not isinstance(sp, dict) or n.get('friendlyToFaction') or not lo or lo > 63:
                    continue
                for z in sp:
                    cache.setdefault(int(z), []).append((lo + (hi or lo)) / 2)
            cache = {z: sorted(v)[len(v) // 4] for z, v in cache.items() if len(v) >= 10}
            self._zone_levels = cache
        return cache.get(int(zone_id))

    def node_spots(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Herbalism and mining spots: Forever node locations (QuestieDB, and GatherLite's where it knows more),
        Classic node loot (labelled). A zone whose mobs are mostly above you is not "doable now" (review 2026-11-20:
        Winterspring mining showed for a level 42).
        Which objects are nodes: GatherLite's ore and herb types, else the name (nodes.node_kind). A node comes in
        through a herb or metal QuestieDB says it gives, or through what Wowhead Forever counted from it: Chunk of
        Amber (Teldrassil, new in Forever) is in no QuestieDB drop list of Copper Ore, yet 740 of 786 gathers gave
        one (2026-12-07)."""
        q, gd = self.q, self.gd
        if not q:
            return []
        herb_names = {it.name for it in gd.items.values() if it.class_id == 7 and it.subclass_id == 9}
        gl = getattr(self.w, 'gatherlite', None) or {}
        gl_types, gl_skills = gl.get('types') or {}, gl.get('skills') or {}
        # a node GatherLite lists under another id has the same skill by name (Demonsage 657410 is its 566786's herb)
        gl_name_skill = {n: gl_skills[o] for o, n in sorted((gl.get('names') or {}).items()) if o in gl_skills}
        forever = wowhead_items.object_yields(getattr(self.w, 'forever_pages', None) or {})

        def obj_name(o: int) -> str:
            return (q.objects.get(o) or {}).get('name') or (forever.get(o) or {}).get('name') or ''

        def kind_of(o: int) -> str | None:
            return nodes.node_kind(obj_name(o), herb_names, gl_types.get(o))
        main: dict[int, int] = {}
        for iid, qi in q.items.items():
            it = gd.items.get(iid)
            if not it or it.class_id != 7 or it.subclass_id not in (7, 9):
                continue
            for o in qi.get('objectDrops') or []:
                if o not in main and kind_of(o):
                    main[o] = iid
        for o, fy in forever.items():           # nodes only Wowhead Forever's counts tie to an item
            if o not in main and fy.get('items') and kind_of(o):
                main[o] = max(fy['items'], key=lambda i: (fy['items'][i], -i))
        if not main:
            return []         # no herb or ore nodes known (and never rebuild the node cache for an empty list)
        loot = nodes.load_or_build(set(main)) or {}
        # nodes an hour (the settings only, never your logged time): an hour's loot sets how many of an item count at
        # its crafted worth (loot_worth)
        node_rate = {'herbalism': float(self.s.get('herb_nodes_per_hour', 40) or 40),
                     'mining': float(self.s.get('ore_nodes_per_hour', 40) or 40)}
        node_list = []
        gl_nodes = gl.get('nodes') or {}
        for oid, iid in main.items():
            ob = q.objects.get(oid) or {}
            name, kind = obj_name(oid) or f'object {oid}', kind_of(oid)
            skill, skill_source = nodes.node_skill_from(
                name, gl_skills.get(oid, gl_name_skill.get(gatherlite_mod.node_key(name))))
            spawns = ob.get('spawns') or {}
            zones = {int(z): len(c) for z, c in spawns.items()} if isinstance(spawns, dict) else {}
            # GatherLite's Forever map positions where they know more nodes than QuestieDB (or zones only it has)
            for z, c in (gl_nodes.get(oid) or {}).items():
                if int(z) > 0 and c > zones.get(int(z), 0):
                    zones[int(z)] = int(c)
            classic = (loot.get('nodes') or {}).get(str(oid))
            classic_items = nodes.per_node(classic, loot.get('refs') or {}) if classic else {}
            fy = forever.get(oid)
            uses = float((classic or {}).get('uses') or 1.0)
            items, src = nodes.combine(classic_items, fy, uses, iid)
            rate = node_rate.get(kind, 40.0)
            worth = {i: self.loot_worth(i, best_use, c, rate) for i, c in items.items()}
            value = sum(c * worth[i] for i, c in items.items())
            classic_value = sum(c * worth[i] for i, c in items.items() if src[i] != 'forever')
            node_list.append({'id': oid, 'name': name, 'kind': kind, 'skill': skill, 'skill_source': skill_source,
                              'zones': zones, 'classic_loot': bool(classic),
                              'items': items, 'sources': src, 'value': int(value), 'uses': uses, 'worth': worth,
                              'forever_share': round(1 - classic_value / value, 3) if value > 0 else 0.0,
                              'forever_looted': (fy or {}).get('looted', 0),
                              'forever_complete': bool((fy or {}).get('complete')),
                              # stack sizes from the item's page where the node's own page gives none (wowhead_items)
                              'stacks_other': set((fy or {}).get('stacks_from_other') or ()),
                              'small_sample': bool(fy and fy.get('small_sample'))})
        activity = (getattr(self.w, 'profile', None) or {}).get('activity')
        level = int(self.s.get('level') or 0)
        out = []
        for kind, prof, label, setting in (('herbalism', 'Herbalism', 'Gather herbs in', 'herb_nodes_per_hour'),
                                           ('mining', 'Mining', 'Mine in', 'ore_nodes_per_hour')):
            skill = self.profs.get(prof)
            per_hour = node_rate[kind]
            for sp in nodes.spots([n for n in node_list if n['kind'] == kind], lambda z: gd.zones.get(z, f'zone {z}'), skill):
                if sp['value'] <= 0:
                    continue
                top = [n for n in sp['nodes'] if n['can']][:3] or sp['nodes'][:3]
                counted = [n for n in sp['nodes'] if not n['rare']] or sp['nodes']
                # Top picks only once nothing counted here rests on Classic yields (Forever data only, user's rule)
                all_forever = all(n['forever_share'] >= 0.999 for n in counted)
                any_forever = any(n['forever_share'] > 0 for n in counted)
                flags = ['wowhead_forever' if all_forever else 'classic_yields']
                # where each node's skill comes from: the Classic table, GatherLite (nodes new in Forever), or nowhere
                skill_from = {n['skill_source'] for n in sp['nodes']}
                flags += [f for s, f in (('classic', 'skill_classic_rule'), ('gatherlite', 'skill_gatherlite'),
                                         (None, 'skill_unknown')) if s in skill_from]
                flags.append('assumed_node_rate')
                if any_forever and not all_forever:
                    flags.append('forever_yields_partial')
                if any_forever and any(n['uses'] != 1.0 for n in counted if n['forever_share'] > 0):
                    flags.append('classic_gathers')
                # a node new in Forever (no Classic table): Wowhead counts each gather, the gathers a node allows are
                # unknown (counted once), and until its own page is read only the items read so far count
                new_nodes = [n for n in counted if not n['classic_loot'] and n['forever_share'] > 0]
                if new_nodes:
                    flags.append('gathers_unknown')
                if any(not n['forever_complete'] for n in new_nodes):
                    flags.append('node_yields_partial')
                if any(n['small_sample'] for n in counted if n['forever_share'] > 0):
                    flags.append('small_sample')
                if gamedata.is_instance(gd, sp['zone_id']):
                    flags.append('dungeon')
                if any(n['rare'] for n in sp['nodes']):
                    flags.append('rare_nodes_extra')
                if skill is None:
                    flags.append('other_profession')
                if any('assumed' in n['sources'].values() for n in sp['nodes']):
                    flags.append('yield_unknown')        # in no table and no Forever count: one herb or ore assumed
                rule = 'GatherLite' if sp['skill_source'] == 'gatherlite' else 'Classic rule'
                needs = '' if sp['doable'] else (f'Learn {prof}' if skill is None else
                                                 f'{prof} {sp["skill_needed"]} (you have {skill}; {rule})')
                zl = self.zone_level(sp['zone_id'])
                doable = sp['doable']
                if zl and level and zl > level + skinning.LEVEL_REACH:
                    flags.append('zone_above_you')          # the same reach as mob spots: up to 3 levels above you
                    if doable:
                        doable, needs = False, f'Level {int(zl) - skinning.LEVEL_REACH}+ (most mobs here are level {int(zl)}+; you are {level})'
                best_item = max(top[0]['items'], key=lambda i: top[0]['items'][i] * top[0]['worth'][i]) if top else 0
                out.append(Opportunity(
                    kind='herb_spot' if kind == 'herbalism' else 'mine_spot', key=f'{kind}:{sp["zone_id"]}',
                    item_id=best_item, title=f'{label} {sp["zone"]}: ' + ', '.join(n['name'] for n in top),
                    profit_unit=sp['value'], cost_unit=0, units_day=0, daily=0, gph=int(sp['value'] * per_hour),
                    doable=doable, needs=needs, profession=prof, preferred=prof in self.preferred, flags=flags,
                    detail={'zone': sp['zone'], 'zone_id': sp['zone_id'], 'node_count': sp['node_count'],
                            'zone_level': int(zl) if zl else None,
                            'nodes_per_hour': round(per_hour, 1),
                            'pace_source': 'your nodes-per-hour setting',
                            'nodes': [{'id': n['id'], 'name': n['name'], 'count': n['count'], 'skill': n['skill'],
                                       'skill_source': n['skill_source'], 'can': n['can'], 'rare': n['rare'], 'value': n['value'],
                                       'classic_loot': n['classic_loot'], 'forever_share': n['forever_share'],
                                       'forever_looted': n['forever_looted'], 'forever_complete': n['forever_complete'],
                                       'gathers_per_node': n['uses'],
                                       'items': sorted(({'item_id': i, 'name': self.name(i), 'per_node': round(c, 2),
                                                         'value': n['worth'][i], 'source': n['sources'].get(i, 'classic'),
                                                         'stacks_other_page': i in n['stacks_other']}
                                                        for i, c in n['items'].items()),
                                                       key=lambda x: -x['per_node'] * x['value'])[:6]}
                                      for n in sp['nodes'][:10]],
                            'source': 'node locations: QuestieDB (Forever); items per node: '
                                      + ('Wowhead Forever pages read by hand' if all_forever else
                                         'Wowhead Forever pages where read, the rest WoW Classic loot tables'
                                         if any_forever else 'WoW Classic loot tables')}))
        return out

    def object_spots(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Objects you open in the world that are not herb or ore nodes or fishing pools (checklist B9): one row per
        object. What one opening gives: Wowhead Forever counts read by hand (wowhead_items.opened_objects: the item
        pages' "Contained in" rows, or the object's own page). Where: QuestieDB's Forever spawns (not GatherLite's
        positions: it files several kinds of chest or clam, each with its own loot, under one id). An object at fixed
        spots (a Shellfish Trap, a Giant Clam) gets gold an hour at the openings-an-hour setting, never your logged
        time; a chest (random spots, a few at a time) or a dungeon object gets its value per opening only, and its loot
        is counted as one opening's against the market limit."""
        pages = getattr(self.w, 'forever_pages', None) or {}
        found = wowhead_items.opened_objects(pages)
        if not found:
            return []
        q, gd = self.q, self.gd
        herb_names = {it.name for it in gd.items.values() if it.class_id == 7 and it.subclass_id == 9}
        gl_types = (getattr(self.w, 'gatherlite', None) or {}).get('types') or {}
        pools = set(getattr(getattr(self.w, 'classic_fishing', None), 'pools', None) or {})
        per_hour = float(self.s.get('objects_per_hour') or OBJECTS_PER_HOUR)
        level = int(self.s.get('level') or 0)
        parents = getattr(q, 'parent_zones', None) or {}
        zone_of = lambda z: z if z in gd.zones else parents.get(z, z)    # Dire Maul North 10022 -> Dire Maul
        out = []
        for oid, y in found.items():
            ob = (q.objects.get(oid) if q else None) or {}
            name = ob.get('name') or y['name'] or f'object {oid}'
            if (nodes.node_kind(name, herb_names) or ORE_NODE.search(name) or gl_types.get(oid) in ('herb', 'ore', 'fishing')
                    or oid in pools or POOL_NAME.search(name)):
                continue                       # a node (Herbalism, Mining rows) or a fishing pool (Fishing rows)
            spawns = ob.get('spawns') if isinstance(ob.get('spawns'), dict) else {}
            zones: dict[int, int] = {}
            for z, c in spawns.items():
                z = zone_of(int(z))
                if z > 0:
                    zones[z] = zones.get(z, 0) + len(c)
            for z in y.get('zones') or []:     # zones Wowhead's rows name where QuestieDB has no spawn
                if z and z > 0:
                    zones.setdefault(zone_of(int(z)), 0)
            if not zones and ob.get('zoneID'):
                zones[zone_of(int(ob['zoneID']))] = 0
            # an id the game doesn't know is never open world (QuestieDB's ids for dungeon wings, mapped above)
            in_world = {z: c for z, c in zones.items() if z in gd.zones and not gamedata.is_instance(gd, z)}
            dungeon = bool(zones) and not in_world
            chest = bool(CHEST_NAME.search(name))
            hourly = not dungeon and not chest
            pace = per_hour if hourly else 1.0     # a chest or a dungeon object: one opening's loot
            worth = {i: self.loot_worth(i, best_use, c, pace) for i, c in y['items'].items()}
            value = sum(c * worth[i] for i, c in y['items'].items())
            if value <= 0:
                continue
            where = sorted(in_world or zones, key=lambda z: (-(in_world or zones)[z], gd.zones.get(z, '')))
            zname = gd.zones.get(where[0], f'zone {where[0]}') if where else 'unknown zone'
            more = len(where) - 1
            flags = ['wowhead_forever']
            if not y['complete']:
                flags.append('contents_partial')
            if y['small_sample']:
                flags.append('small_sample')
            if dungeon:
                flags.append('dungeon')
            elif chest:
                flags.append('random_spawns')
            else:
                flags.append('assumed_object_rate')
            zl = self.zone_level(where[0]) if where else None
            doable, needs = True, ''
            if zl and level and zl > level + skinning.LEVEL_REACH:
                flags.append('zone_above_you')
                doable, needs = False, f'Level {int(zl) - skinning.LEVEL_REACH}+ (most mobs here are level {int(zl)}+; you are {level})'
            contents = sorted(({'item_id': i, 'name': self.name(i), 'per_open': round(c, 4), 'value': worth[i],
                                'count': y['counts'][i][0], 'opened': y['counts'][i][1],
                                'item_page': i in (y.get('from_item_pages') or set()),
                                'stacks_other_page': i in (y.get('stacks_from_other') or set())}
                               for i, c in y['items'].items()), key=lambda d: -d['per_open'] * d['value'])
            if hourly:
                for d in contents:
                    d['per_hour'] = round(d['per_open'] * pace, 2)
            out.append(Opportunity(
                kind='object_spot', key=f'object:{oid}', item_id=contents[0]['item_id'],
                title=f'Open {name} in {zname}' + (f' (and {more} more zone{"s" if more > 1 else ""})' if more > 0 else ''),
                profit_unit=int(value), cost_unit=0, units_day=0, daily=0,
                gph=int(value * pace) if hourly else None, doable=doable, needs=needs, profession=None,
                preferred=False, flags=flags,
                detail={'object': oid, 'name': name, 'zone': zname, 'zone_id': where[0] if where else None,
                        'zones': [{'zone_id': z, 'zone': gd.zones.get(z, f'zone {z}'), 'spawns': zones[z],
                                   'dungeon': z not in in_world} for z in sorted(zones, key=lambda z: -zones[z])],
                        'zone_level': int(zl) if zl else None, 'opened': y['looted'], 'own_page': bool(y['complete']),
                        'contents': contents[:12], 'what': 'dungeon' if dungeon else 'chest' if chest else 'fixed',
                        'opens_per_hour': round(per_hour, 1) if hourly else None,
                        'pace_source': 'your openings-an-hour setting' if hourly else None, 'read': y['read'],
                        'source': 'Wowhead Forever "Contained in" counts' + (" and the object's own page" if y['complete'] else '')}))
        return out

    def valuer(self, best_use: dict[int, dict] | None = None) -> valuation.Valuer:
        """Item values through every channel (AH, vendor, crafting, opening it), built once per run."""
        if self._valuer is None or (best_use is not None and self._valuer.best_use is not best_use):
            self._valuer = valuation.Valuer(self, best_use if best_use is not None else {}, box_contents(self.w))
        return self._valuer

    def fishing_bonus(self) -> tuple[int, str]:
        """Fishing skill added by your pole, lure and fishing gear: a number set in Settings, else worked out from what
        the character you play has in bags, bank and equipped (Syndicator; user's request 2026-11-14)."""
        fixed = self.s.get('fishing_skill_bonus')
        if fixed not in (None, ''):
            return int(fixed), 'your setting'
        syn = getattr(self.w, 'syndicator', None) or {}
        key = plan.character_key(syn, self.character())
        if not key:
            return 0, 'no bags read (needs Syndicator)'
        have = set((getattr(self.w, 'inventory', None) or {}).get(key) or {}) | set(syn[key].get('equipped') or {})
        bonus, parts = fishing.skill_bonus(have, self.gd.items)
        return bonus, ('from your things: ' + ', '.join(parts) + ' (values from Forever tooltips)') if parts else             'nothing in your bags, bank or gear raises Fishing'

    def fishing_lure(self) -> dict | None:
        """The best lure the character you play has (bags, bank), what it adds and what it costs an hour (lures used
        an hour x the cheapest price, vendor or AH). None when the bonus is typed in Settings or you have no lure."""
        if self.s.get('fishing_skill_bonus') not in (None, ''):
            return None
        syn = getattr(self.w, 'syndicator', None) or {}
        key = plan.character_key(syn, self.character())
        if not key:
            return None
        have = set((getattr(self.w, 'inventory', None) or {}).get(key) or {}) | set(syn[key].get('equipped') or {})
        best = fishing.best_lure(have, self.gd.items)
        if not best:
            return None
        iid, bonus = best
        minutes = fishing.LURE_MINUTES.get(iid, 10)
        q = self.cheapest(iid)
        each = q.value if q else 0
        return {'item_id': iid, 'name': self.name(iid), 'bonus': bonus, 'minutes': minutes, 'per_hour': 60 / minutes,
                'each': each, 'cost_per_hour': int(round(each * 60 / minutes)),
                'price_source': q.source if q else 'no known price'}

    def fish_value(self, iid: int, best_use: dict[int, dict]) -> int:
        """What one looted item is worth: the best of selling, crafting and opening it (see valuation.py)."""
        return self.valuer(best_use).worth(iid)

    def loot_worth(self, iid: int, best_use: dict[int, dict], per_loot: float, per_hour: float) -> int:
        """An item's average worth in an hour's loot: it comes per_loot times per loot (catch, kill, skin, node) at
        per_hour loots an hour. Crafted worth counts only for as many as its recipe can use a day (an hour of
        farming a day); the rest at the sale price (the user's decision, 2026-11-15: valuation.capped_total)."""
        return int(round(self.valuer(best_use).unit_worth(iid, per_loot * per_hour), 6))     # 399.9999 is 400

    def fishing_spots(self, best_use: dict[int, dict]) -> list[Opportunity]:
        """Fishing, zone by zone, Forever data first.

        Every zone with Forever data (your catches, Wowhead Forever counts) gets one row from that data. While
        the Forever sample is small it's blended with the zone's Classic table that matches it. Every other
        Classic table becomes a "Classic table: ..." row, marked unconfirmed for Forever.
        """
        cf = getattr(self.w, 'classic_fishing', None)
        obs = fishing.observations(self.w.angler, (getattr(self.w, 'profile', None) or {}).get('activity'))
        fishing.add_wowhead(obs, getattr(self.w, 'forever_fishing', None))
        # effective skill = your Fishing skill + what your pole, gear and lure add: the got-away roll uses it
        bonus, bonus_from = self.fishing_bonus()
        skill = int(self.profs.get('Fishing') or 0) + bonus
        # the lure is a choice per spot (used only where it pays: see _fishing_row), so it starts out of the skill
        self._lure = self.fishing_lure()
        if self._lure:
            skill -= self._lure['bonus']
        seasons = fishing.forever_seasons(cf, getattr(self.w, 'forever_fishing', None)) if cf else {}
        self._seasons_confirmed = bool(seasons)       # recent Forever catches say which seasons are on
        spots = fishing.build_spots(cf, self.gd, seasons=seasons) if cf else {}
        # fish whose season is over (by Forever catches, else the Classic calendar) don't count in Forever data
        out_of_season = set()
        if cf:
            for eid, items in fishing.seasonal_items(cf).items():
                active = seasons.get(eid) if eid in seasons else cf.event_status(eid)[0]
                if active is False:
                    out_of_season |= items
        pools = fishing.pool_items(cf) if cf else {}
        zone_by_name: dict[str, int] = {}
        for zid, rows in spots.items():
            zone_by_name.setdefault(rows[0].zone, zid)
        table_items = {i for rows in spots.values() for s in rows for i in s.shares}
        pool_only = set(pools) - table_items
        use_own = bool(self.s.get('own_logs_for_rates', False))
        with_pools = bool(self.s.get('fishing_pools', False))

        def counts(o) -> dict:
            """Forever catches used for drop rates: Wowhead Forever, plus your own logs only if you opted in.
            Pool-only loot (trunks, Stranglekelp, Rumsey Rum) is set aside unless you count pools: pools have to
            be found first, so open water is the honest default. Each pool-only item ~ one pool catch."""
            items = dict(o.items) if use_own else {}
            for i, c in o.wh_items.items():
                items[i] = items.get(i, 0) + c
            n_all = (o.caught if use_own else 0) + o.wh_fished
            for i in out_of_season & set(items):         # caught last season: not catchable now
                n_all -= items.pop(i)
            pool = {i: c for i, c in items.items() if i in pool_only}
            if with_pools:
                return {'n': n_all, 'items': items, 'n_all': n_all, 'items_all': items, 'pool': pool}
            n = max(0, n_all - sum(pool.values()))
            return {'n': n, 'items': {i: c for i, c in items.items() if i not in pool}, 'n_all': n_all,
                    'items_all': items, 'pool': pool}

        fc = {name: counts(o) for name, o in obs.items()}

        def match(zid, o):
            """The zone's Classic table explaining at least half of the Forever catches (pool-only loot such as
            trunks doesn't count either way), among the tables your skill can fish."""
            relevant = {i: c for i, c in fc[o.zone]['items'].items() if i not in pool_only}
            total = sum(relevant.values())

            def explained(s):
                return sum(c for i, c in relevant.items() if i in s.shares and not s.shares[i]['quest'])

            cands = [s for s in spots.get(zid, []) if s.coverage >= 0.5 and (s.skill is None or s.skill <= skill)]
            best = max(cands, key=lambda s: (explained(s), not s.names), default=None)
            return best if best and total and explained(best) / total >= fishing.MATCH_MIN else None

        matched = {name: match(zone_by_name.get(name), o) for name, o in obs.items() if fc[name]['n']}

        def zone_skill_of(name):
            zid = zone_by_name.get(name)
            return (matched.get(name) or spots[zid][0]).skill if zid is not None else None

        model = fishing.catch_model(obs, zone_skill_of, float(self.s.get('casts_per_hour', 240)))
        def val(iid, per_hour=0.0):
            """An item's worth in an hour's catches (per_hour of it): crafted worth only for as many as its recipe
            can use a day (loot_worth)."""
            return self.loot_worth(iid, best_use, per_hour, 1.0)

        out = []
        for name, o in obs.items():
            if fc[name]['n']:
                zid = zone_by_name.get(name)
                out.append(self._fishing_row(name, zid, matched.get(name), o, model, skill, val, spots.get(zid, []),
                                             pools, zone_skill_of(name), fc[name], use_own, with_pools))
        for zid, zone_spots in spots.items():
            name = zone_spots[0].zone
            for spot in zone_spots:
                if spot is not matched.get(name):
                    out.append(self._fishing_row(name, zid, spot, None, model, skill, val, zone_spots, pools, spot.skill,
                                                 None, use_own, with_pools))
        return out

    def _fishing_row(self, zone, zid, spot, o, model, skill, val, zone_spots, pools, zone_skill, fc=None,
                     use_own=False, with_pools=False) -> Opportunity:
        """One row. o = Forever data for the zone (a Forever row), or None (a Classic-only row for spot)."""
        forever = o is not None
        n = fc['n'] if forever else 0
        w = (1.0 if spot is None else n / (n + fishing.PRIOR_CATCHES)) if forever else 0.0
        classic = {i: s['share'] for i, s in (spot.shares.items() if spot else ())}
        quest = {i for i, s in (spot.shares.items() if spot else ()) if s['quest']}
        items = fc['items'] if forever else {}
        observed = {i: c / n for i, c in items.items()} if n else {}
        rows, value, classic_value, observed_value, seasonal_value = [], 0.0, 0.0, 0.0, 0.0
        keep, keep_src = model.keep(zone, zone_skill, skill, use_zone=forever)
        cph0 = model.catches_per_hour(keep)       # catches an hour without a lure: how many of each item an hour gives
        for iid in set(classic) | set(observed):
            share = w * observed.get(iid, 0.0) + (1 - w) * classic.get(iid, 0.0)
            v = 0 if iid in quest else val(iid, share * cph0)
            value += share * v
            classic_value += classic.get(iid, 0.0) * v
            observed_value += observed.get(iid, 0.0) * v
            info = spot.shares.get(iid, {}) if spot else {}
            if info.get('seasonal'):
                seasonal_value += share * v
            rows.append({'item_id': iid, 'name': self.name(iid), 'value': v, 'share': round(share, 4),
                         'classic_share': round(classic[iid], 4) if iid in classic else None,
                         'observed_share': round(observed[iid], 4) if iid in observed else None,
                         'count': o.items.get(iid, 0) if forever and use_own else 0,
                         'wowhead_count': o.wh_items.get(iid, 0) if forever else 0, 'quest': iid in quest,
                         'seasonal': info.get('seasonal'), 'in_season': info.get('in_season'),
                         'pools': pools.get(iid, []) if iid not in classic else [],
                         'how': self.valuer().value(iid).how, 'value_flags': list(self.valuer().value(iid).flags)})
        rows.sort(key=lambda r: -(r['share'] * r['value']))
        unknown_containers = [r for r in rows if 'contents_unknown' in r['value_flags'] and r['share'] >= 0.005]

        lure, lure_info, lure_cost = getattr(self, '_lure', None), None, 0
        if lure:
            keep_l, src_l = model.keep(zone, zone_skill, skill + lure['bonus'], use_zone=forever)
            no_lure, with_lure = model.catches_per_hour(keep), model.catches_per_hour(keep_l)
            used = fishing.lure_pays(value, no_lure, with_lure, lure['cost_per_hour'])
            lure_info = {**lure, 'used': used, 'gph_without': int(value * no_lure),
                         'gph_with': int(value * with_lure - lure['cost_per_hour'])}
            if used:
                keep, keep_src, lure_cost = keep_l, src_l, lure['cost_per_hour']
                skill += lure['bonus']
        cph, pace = model.catches_per_hour(keep), model.pace_source
        doable = keep > 0
        classic_items = {i for s in zone_spots for i in s.shares}
        new_fish = [{'item_id': i, 'name': self.name(i), 'count': c, 'share': round(c / n, 4)}
                    for i, c in items.items() if zid is not None and c >= fishing.NEW_FISH_MIN
                    and c / n >= fishing.NEW_FISH_SHARE and i not in classic_items and i not in pools]
        new_fish.sort(key=lambda f: -f['count'])
        missing = [{'item_id': i, 'name': self.name(i), 'classic_share': round(s['share'], 3)}
                   for i, s in (spot.shares.items() if forever and spot and n >= fishing.MISSING_N else ())
                   if s['share'] >= fishing.MISSING_SHARE and not s['quest'] and not items.get(i)]
        top = rows[0]['item_id'] if rows else 0
        confirmed_by = []
        if forever and use_own and o.caught >= 10:
            confirmed_by.append('your catches')
        # pool loot: what the Forever data says it adds per catch, kept out of the headline unless counted
        pool_rows, pool_value, value_with_pools = [], 0.0, None
        if forever and fc['pool'] and fc['n_all']:
            per = lambda i, c: val(i, c / fc['n_all'] * cph)      # its worth at an hour's catches of it
            for i, c in sorted(fc['pool'].items(), key=lambda kv: -kv[1] * per(*kv)):
                pool_rows.append({'item_id': i, 'name': self.name(i), 'count': c, 'share': round(c / fc['n_all'], 4),
                                  'value': per(i, c)})
                pool_value += c / fc['n_all'] * per(i, c)
            open_part = sum(c / fc['n_all'] * per(i, c) for i, c in fc['items_all'].items() if i not in fc['pool'])
            value_with_pools = int(open_part + pool_value)
        if forever and o.wh_fished >= fishing.WOWHEAD_CONFIRM:
            confirmed_by.append('Wowhead Forever')

        flags = []
        if not forever:
            flags.append('classic_unconfirmed')
        elif zid is None:
            flags.append('forever_only')
        if forever and o.wh_fished:
            flags.append('wowhead_forever')
        if forever and fc['pool'] and not with_pools:
            flags.append('pools_extra')
        if forever and o.wh_checked:
            try:
                age_days = (time.time() - time.mktime(time.strptime(o.wh_checked, '%Y-%m-%d'))) / 86400
            except ValueError:
                age_days = 0
            if age_days > fishing.SNAPSHOT_MAX_DAYS:
                flags.append('old_snapshot')
        if spot and spot.coverage < fishing.INCOMPLETE and w < 0.5:
            flags.append('classic_incomplete')
        if forever and 0 < n < fishing.PRIOR_CATCHES:
            flags.append('small_sample')
        if value and seasonal_value / value >= 0.1:
            # in season by recent Forever catches: the value is right for now, no discount (only a note that it drops
            # when the season ends); by the Classic calendar only: a 10% "how sure" discount (Tanaris ranked under
            # Feralas for that while earning more, 2026-11-15)
            flags.append('seasonal_confirmed' if getattr(self, '_seasons_confirmed', False) else 'seasonal')
        if new_fish or missing:
            flags.append('forever_change')
        if zone_skill is not None and keep < 1:
            flags.append('classic_getaway')
        if lure_info and lure_info['used']:
            flags.append('lure_cost')
        flags.append('assumed_rate')
        if spot and spot.dungeon:
            flags.append('dungeon')
        if unknown_containers:
            flags.append('contents_unknown')

        several = len(zone_spots) > 1
        if forever:
            title, key = f'Fish in {zone}', (f'fish:zone:{zid}' if zid is not None else f'fish:log:{zone}')
        else:
            title, key = f'Classic table: {spot.label(several)}', f'fish:{zid}:{spot.areas[0]}'
        return Opportunity(
            kind='fishing_spot', key=key, item_id=top, title=title, profit_unit=int(value), cost_unit=0,
            units_day=0, daily=0, gph=round(value * cph - lure_cost) if doable else None, doable=doable,
            needs='' if doable else f'Fishing {zone_skill} (Classic zone skill)', profession='Fishing', preferred=True,
            flags=flags,
            detail={'zone': zone, 'zone_id': zid, 'forever': forever,
                    'classic_spot': spot.label(several) if spot else None,
                    'subzones': spot.names if spot else [], 'areas': spot.areas if spot else [],
                    'zone_skill': zone_skill, 'your_skill': skill,
                    'skill_bonus': self.fishing_bonus()[0] - (lure['bonus'] if lure and not lure_info['used'] else 0),
                    'skill_bonus_from': self.fishing_bonus()[1], 'lure': lure_info,
                    'keep': round(keep, 3), 'keep_source': keep_src,
                    'landed_share': model.landed_share, 'casts_per_hour': round(model.casts_per_hour),
                    'catches_per_hour': round(cph), 'pace_source': pace,
                    'coverage': round(spot.coverage, 3) if spot else None,
                    'weight': round(w, 3), 'value_per_catch': int(value),
                    'classic_value': int(classic_value) if spot else None,
                    'observed_value': int(observed_value) if n else None,
                    'gph_if_skilled': int(value * model.catches_per_hour(1.0)),
                    'fish': rows[:40], 'casts': o.casts if forever else 0, 'caught': o.caught if forever else 0,
                    'got_away': o.escaped if forever else 0, 'forever_catches': n,
                    'wowhead_fished': o.wh_fished if forever else 0, 'wowhead_checked': o.wh_checked if forever else '',
                    'wowhead_url': o.wh_url if forever else '',
                    'own_logs_used': use_own, 'pools_counted': with_pools,
                    'pool_loot': pool_rows[:8], 'pool_share': round(sum(fc['pool'].values()) / fc['n_all'], 4)
                    if forever and fc['n_all'] else 0,
                    'value_with_pools': value_with_pools,
                    'gph_with_pools': round(value_with_pools * cph - lure_cost) if value_with_pools and doable else None,
                    'sources': (o.sources if forever else []) + (['Classic (cMaNGOS classic-db)'] if spot else []),
                    'new_in_forever': new_fish, 'classic_missing': missing, 'confirmed_by': confirmed_by,
                    'dungeon': bool(spot and spot.dungeon)})

    # ---------- undervaluation watch ----------
    WATCH_ORDER = {'contents_unknown': 0, 'contents_own': 1, 'no_value': 2, 'open_it': 3, 'ah_price_doubtful': 4}

    def undervaluation_watch(self) -> list[dict]:
        """Items you loot, carry or catch whose value may be wrong: openable with unknown contents, no way to turn
        them into gold, or an AH price with no sales behind it; plus items worth more opened than sold."""
        v = self.valuer()
        seen: dict[int, set] = {}

        def add(iid, where):
            seen.setdefault(int(iid), set()).add(where)

        for acts in ((getattr(self.w, 'profile', None) or {}).get('activity') or {}).values():
            for act, a in (acts or {}).items():
                for iid in (a or {}).get('items') or {}:
                    add(iid, f'your {act} loot')
        for z in ((getattr(self.w, 'angler', None) or {}).get('zones') or {}).values():
            for iid in (z.get('fish') if isinstance(z, dict) and isinstance(z.get('fish'), dict) else {}):
                add(iid, 'your catches')
        for z in (getattr(self.w, 'forever_fishing', None) or {}).values():
            for iid in z.get('items') or {}:
                add(iid, 'fishing (Wowhead Forever)')
        for inv in (getattr(self.w, 'inventory', None) or {}).values():
            for iid in inv:
                add(iid, 'your bags')
        out = []
        for iid, where in seen.items():
            val = v.value(iid)
            issue = next((f for f in self.WATCH_ORDER if f in val.flags), None)
            it = self.gd.items.get(iid)
            if issue == 'no_value' and it and (it.class_id == 12 or it.bonding == 1 or val.quests):
                continue      # quest items and soulbound items with no vendor price really are worth 0 in gold
                              # (a quest's reward, paid once, is in the item's details: checklist B4)
            if issue:
                out.append({'item_id': iid, 'name': self.name(iid), 'issue': issue, 'value': val.value, 'how': val.how,
                            'channels': val.channels, 'where': sorted(where), 'contents_source': val.contents_source})
        out.sort(key=lambda u: (self.WATCH_ORDER[u['issue']], -u['value']))
        return out

    def effort(self, o: Opportunity) -> dict | None:
        """Estimated minutes of play a day for a daily routine (craft or vendor flip), and what that time earns."""
        if o.kind not in ('craft', 'vendor_flip') or o.units_day <= 0:
            return None
        units = o.units_day
        item = self.gd.items.get(o.item_id)
        stack = item.stack if item else 1
        liq = o.detail.get('liquidity') or {}
        relist = pricing.listings_per_sale(liq.get('sale_rate'))   # listings per sale, counting the ones that expire
        to_vendor = o.detail.get('sell_channel') == 'vendor'
        sold = units * (o.detail.get('product_count') or 1) if o.kind == 'craft' else units
        posts = 0.0 if to_vendor else math.ceil(sold / (POST_STACK if stack > 1 else 1)) * relist
        seconds = posts * POST_SECONDS + (5 if to_vendor else 0)
        if o.kind == 'craft':
            mats = o.detail.get('mats') or []
            seconds += units * CRAFT_SECONDS + BUY_SECONDS * sum(1 for m in mats if m.get('source') != 'vendor')
            if any(m.get('source') == 'vendor' for m in mats):
                seconds += VENDOR_TRIP_SECONDS
        else:
            seconds += VENDOR_TRIP_SECONDS
        minutes = round(seconds / 60, 1)
        # while you do it: the day's profit over the minutes it takes (the plan shows the same figure)
        return {'minutes': minutes, 'per_hour': int(o.daily / (minutes / 60)) if minutes else None,
                'time_value': self.time_value, 'cost': int(minutes / 60 * self.time_value),
                'posts': round(posts, 1)}

    def rank(self, o: Opportunity, later: bool = False) -> tuple[float, dict]:
        """Ranking score and its parts (shown in the row's details).

        later=True ranks by what a pick earns once you have the gold and skill (the "unlock" sections).
        """
        conf = confidence(o.flags)
        if o.kind in ('mob_spot', 'farm_area') and o.gph is not None and o.detail.get('steady_gph') is not None:
            # the steady part: drops you get at least once an hour (RARE_PER_HOUR); a rare epic doesn't carry a farm
            base, basis = o.detail['steady_gph'], 'steady gold per hour (drops you get at least once an hour)'
        elif o.kind in HOURLY_KINDS:
            base, basis = (o.gph or 0), 'gold per hour'
        elif o.kind in ONE_OFF_KINDS:
            base, basis = o.profit_unit, 'profit on the purchase'
        else:
            potential = max(o.daily, o.detail.get('daily_if_affordable', o.daily))
            if later:
                base, basis = potential, 'profit per day once you have the gold'
            else:
                base = o.daily + UNAFFORDABLE_SHARE * (potential - o.daily)
                basis = 'profit per day' + (' (+ 10% of what more gold would add)' if potential > o.daily else '')
                ef = o.detail.get('effort')
                if ef:
                    base -= ef['cost']           # your time isn't free: minus what it's worth
                    basis += f", minus {ef['minutes']:g} min of your time"
            # a recipe TSM shows you don't know yet: its price spread over the first days (checklist B3, the user's
            # decision of 2026-12-10), so a 30g pattern that earns 3g 90s a day doesn't top the first week
            lp = o.detail.get('learn_payback') or {}
            if lp.get('known') is False and lp.get('cost'):
                base -= lp['cost'] / self.learn_days
                basis += f", minus the recipe's price over its first {self.learn_days:g} days"
        item = self.gd.items.get(o.item_id)
        salvage = vendor_sell(item) * (o.detail.get('product_count') or 1)
        downside = max(0, o.cost_unit - salvage) if o.kind not in HOURLY_KINDS else 0
        risk = 1 / (1 + RISK_WEIGHT * downside / max(o.profit_unit, 1)) if downside else 1.0
        doable = 1.0 if (o.doable or later) else (
            OTHER_PROFESSION_FACTOR if 'other_profession' in o.flags else SKILL_GAP_FACTOR)
        problems = sorted(set(o.flags) & PROBLEM_FLAGS)
        problem = PROBLEM_FACTOR if problems else 1.0
        pref = PREFERRED_BONUS if o.preferred else 1.0
        score = max(0.0, base) * conf * risk * doable * problem * pref
        return score, {'basis': basis, 'base': int(base), 'confidence': conf, 'risk': round(risk, 3),
                       'downside': downside, 'doable': doable, 'problems': problems, 'preferred': pref,
                       'score': round(score, 1)}

    # ---------- everything ----------
    def run(self) -> dict:
        best_use = self.best_uses()
        # your loot log per zone (no gold/hour); fishing logs feed the fishing spots below
        logged = [o for o in self.activity_zones(best_use) if o.kind != 'fishing_zone']
        # no snipe rows (AH -> vendor, cheap relists): one-off listings in hour-old data (the user, 2026-11-15)
        mob_rows, object_rows = self.mob_spots(best_use), self.object_spots(best_use)
        all_opps = (self.crafts() + self.vendor_flips()
                    + self.gathering(best_use) + logged + self.fishing_spots(best_use)
                    + self.skinning_spots(best_use) + self.node_spots(best_use) + mob_rows + object_rows
                    + self.farm_areas(mob_rows + object_rows))
        min_spd = float(self.s.get('min_sold_per_day', 0.5))
        self.profit_views(all_opps)
        for o in all_opps:
            # anything you'd sell on the AH: does it actually sell? (hard to sell: never suggested)
            if (o.kind in ('craft', 'vendor_flip', 'gather', 'realm_dip')
                    and o.detail.get('sell_channel') not in ('vendor', 'craft')):
                liq = liquidity(self.price(o.item_id), min_spd)
                o.detail['liquidity'] = liq
                o.flags.extend(f for f in liq['flags'] if f not in o.flags)
        # what an hour of your time is worth: half the best farming spot backed by Forever data (rates from Wowhead
        # Forever counts at the paces in Settings; never your own logged time). A setting can fix it. Mob farming with
        # only some drops counted (no coins or gray items yet) is a floor, so it never sets what your time is worth;
        # nor does an object with only some of its contents counted, or a node new in Forever with only some yields.
        best = max((o.gph or 0 for o in all_opps if self._hourly_ok(o)
                    and not {'drops_partial', 'contents_partial', 'node_yields_partial'} & set(o.flags)), default=0)
        fixed = float(self.s.get('time_value_gold') or 0) * COPPER_PER_GOLD
        self.time_value = int(fixed or (best * TIME_VALUE_SHARE if best else DEFAULT_TIME_VALUE))
        self.time_value_source = 'your setting' if fixed else ('half the best Forever farming spot' if best else 'default')
        for o in all_opps:
            ef = self.effort(o)
            if ef:
                o.detail['effort'] = ef
                if o.daily > 0 and o.daily <= ef['cost'] and 'not_worth_time' not in o.flags:
                    o.flags.append('not_worth_time')
        # every priced item's value (the farm meter's prices), then the price checks: a second opinion at typical
        # prices flags rows that rest on unusual prices, and no value may be above what buying one costs (anomalies.py)
        values = self.item_values(self.valuer(best_use))
        checks = anomalies.run(self, all_opps, best_use)
        for o in all_opps:
            o.detail['confidence'] = confidence(o.flags)
            o.score, o.detail['rank'] = self.rank(o)
            # what each would make if it sold at the region's average sale price, not the lowest listing
            liq = o.detail.get('liquidity')
            sale = pricing.usual_sale(self.price(o.item_id))          # freak sale averages left out
            if liq and sale and o.kind in ('craft', 'vendor_flip') and o.detail.get('sell_channel') != 'vendor':
                per = o.detail.get('product_count') or 1
                o.detail['profit_at_avg_sale'] = int((int(sale * (1 - self.cut)) - self.lost_deposits(o.item_id)) * per
                                                     - o.cost_unit)
                o.detail['roi_at_avg_sale'] = roi(o.detail['profit_at_avg_sale'], o.cost_unit)
            self.add_upside(o)
        self.apply_done(all_opps)
        top = self.top_picks(all_opps)
        return {'opportunities': all_opps, 'best_use': best_use, 'top': top,
                'plan': plan.build(all_opps, top, self.my_holdings(self.valuer(best_use)), self.time_value,
                                   self.share, self.cut, int(self.gold), self.s.get('done_today') or {}),
                'time_value': self.time_value, 'time_value_source': self.time_value_source, 'anomalies': checks,
                'item_values': values, 'undervalued': self.undervaluation_watch(),
                'deposits': self.deposit_summary()}

    def character(self) -> str:
        """The character the app plans for: the one picked in the header (setting 'character'), else the last played."""
        return self.s.get('character') or (getattr(self.w, 'profile', None) or {}).get('active') or ''

    def sold_by_vendor(self, iid: int) -> bool:
        """A vendor you can use any day sells it (a Darkmoon Faire or other event vendor doesn't count)."""
        vp = self.vendor_price(iid)
        return bool(vp) and any(not v.get('event') for v in (vp[1] or [{}]))

    def gather_rates(self, opps: list) -> dict[int, dict]:
        """item -> the best Forever-backed spot that gives it: units an hour and the spot (skinning, mob, herb and ore
        rows, objects you open, at the Settings paces; never your own logged time). For "with your own materials"."""
        best: dict[int, dict] = {}

        def put(iid, per_hour, o):
            if per_hour > 0 and per_hour > best.get(iid, {}).get('per_hour', 0):
                best[iid] = {'per_hour': per_hour, 'spot': o.title, 'key': o.key}
        for o in opps:
            if not o.gph or {'classic_yields', 'classic_unconfirmed', 'small_sample', 'elite', 'dungeon'} & set(o.flags):
                continue
            d = o.detail
            if o.kind == 'mob_spot':
                for x in d.get('drops') or []:
                    put(x['item_id'], x['per_kill'] * d.get('kills_per_hour', 60), o)
            elif o.kind == 'skin_spot':
                ph = d.get('skins_per_hour', 60)
                usable = [m for m in d.get('mobs') or [] if m.get('can_skin') and m.get('can_kill')] or d.get('mobs') or []
                for m in usable[:1]:
                    for x in m.get('items') or []:
                        put(x['item_id'], x['share'] * ph, o)
            elif o.kind == 'object_spot':
                for x in d.get('contents') or []:
                    put(x['item_id'], x['per_open'] * (d.get('opens_per_hour') or 0), o)
            elif o.kind in ('herb_spot', 'mine_spot'):
                ph = d.get('nodes_per_hour', 40)
                for n in (d.get('nodes') or [])[:1]:
                    for x in n.get('items') or []:
                        if x.get('source') == 'forever':
                            put(x['item_id'], x['per_node'] * ph, o)
        return best

    def profit_views(self, opps: list) -> None:
        """Two more views of each craft (the user's request, 2026-11-15), in its details:
        good_day: one sale today at your realm's price even if it sells less than once a day (labelled optimistic);
        own: with the materials you could gather yourself counted at what they'd sell for (never as free), what
        crafting adds over selling them raw, and the farming time from the best Forever-backed spot for each."""
        rates = self.gather_rates(opps)
        for o in opps:
            if o.kind != 'craft':
                continue
            d = o.detail
            d['good_day'] = int(o.profit_unit * max(o.units_day or 0, 1))
            revenue, own, bought, hours, own_names, unknown = d.get('revenue', 0), 0, 0, 0.0, [], []
            for m in d.get('mats') or []:
                it = self.gd.items.get(m['item_id'])
                crafted_only = it and (it.name.startswith(('Cured ', 'Bolt of '))     # made, not gathered
                                       or m['item_id'] in self.tool_made)
                gatherable = (it and not crafted_only and not self.sold_by_vendor(m['item_id'])
                              and (it.class_id == 7 and it.subclass_id in GATHER_SOURCE or m['item_id'] in rates))
                if gatherable:
                    sold = self.sell_value(m['item_id'])[0]
                    own += sold * m['count']
                    own_names.append(m['name'])
                    r = rates.get(m['item_id'])
                    if r:
                        hours += m['count'] / r['per_hour']
                    else:
                        unknown.append(m['name'])
                else:
                    bought += m['unit'] * m['count']
            if own_names:
                farmed = revenue - bought            # gold per craft if you farm the gatherable materials
                d['own'] = {'materials': own_names, 'mats_value': int(own), 'adds': int(revenue - bought - own),
                            'per_craft': int(farmed), 'hours': round(hours, 2) if not unknown else None,
                            'gph': int(farmed / hours) if hours and not unknown else None, 'no_rate': unknown}

    def apply_done(self, opps: list) -> None:
        """What you ticked as done today (done.py): all of it -> flag 'done_today' (out of Top picks and the plan, the
        next best moves up); part of it -> the row keeps what's left for today."""
        ticks = self.s.get('done_today') or {}
        for o in opps:
            t = ticks.get(o.key)
            if not t:
                continue
            o.detail['done_today'] = t
            if t['done'] >= t['of']:
                o.flags.append('done_today')
            elif o.units_day:
                o.units_day = round(max(0.0, o.units_day - t['done']), 2)
                o.daily = int(o.profit_unit * o.units_day)

    def add_upside(self, o: Opportunity) -> None:
        """Priced at the lower of the lowest listing and the usual sale price: what the row would make if it sold at
        the current lowest listing instead ("up to" in the tables). Crafts and vendor flips sold on the AH only."""
        if self.sale_basis not in ('lower', 'realm') or o.kind not in ('craft', 'vendor_flip') \
                or o.detail.get('sell_channel', 'AH') != 'AH':
            return
        p = self.price(o.item_id)
        if self.sale_basis == 'realm':
            # realm prices: the "may sell for less" line, at the region's usual sale price
            lo, used = ah_sell(p, 'lower'), ah_sell(p, 'realm')
            if lo and used and lo.value < used.value:
                per = o.detail.get('product_count') or 1
                each = o.profit_unit - int((proceeds(used, self.cut) - proceeds(lo, self.cut)) * per)
                o.detail['at_usual'] = {'profit_unit': each, 'daily': int(each * o.units_day), 'price': lo.value,
                                        'price_used': used.value, 'roi': roi(each, o.cost_unit)}
            return
        hi, used = ah_sell(p, 'min_buyout'), ah_sell(p, 'lower')
        if not hi or not used or hi.value <= used.value:
            return
        per = o.detail.get('product_count') or 1
        each = o.profit_unit + int((proceeds(hi, self.cut) - proceeds(used, self.cut)) * per)
        if each <= o.profit_unit:
            return
        o.detail['upside'] = {'profit_unit': each, 'daily': int(each * o.units_day), 'price': hi.value,
                              'price_used': used.value, 'source': hi.source, 'roi': roi(each, o.cost_unit)}

    def my_holdings(self, valuer: valuation.Valuer, now: float | None = None) -> dict:
        """What the character you play holds (bags, bank, mailbox, auctions that ended), each valued: plan.py's input.

        From Syndicator, which saves on /reload or logout. An auction past its end time either sold or came back to
        the mailbox; it counts as mail unless Syndicator already recorded that mail.
        """
        syn = getattr(self.w, 'syndicator', None) or {}
        key = plan.character_key(syn, self.character())
        if not key:
            return {'found': False, 'items': [], 'ended_auctions': 0}
        c = syn[key]
        now = time.time() if now is None else now
        counts = dict((getattr(self.w, 'inventory', None) or {}).get(key) or {})
        mail = dict(c.get('mail') or {})
        ended: dict[int, int] = {}
        for a in c.get('auctions') or []:
            if a.get('expires') and a['expires'] < now:
                ended[a['item']] = ended.get(a['item'], 0) + a.get('count', 1)
        for iid, n in ended.items():
            mail[iid] = max(mail.get(iid, 0), n)
        min_spd = float(self.s.get('min_sold_per_day', 0.5))
        reagents = {m for r in self.gd.recipes for m, _ in r.reagents}
        items = []
        for iid in set(counts) | set(mail):
            it = self.gd.items.get(iid)
            if not it:
                continue
            v = valuer.value(iid)
            _, _, q = self.sell_value(iid)
            liq = liquidity(self.price(iid), min_spd)
            flags = list(v.flags) + (list(q.flags) if q and v.channel == 'AH' else [])
            n = counts.get(iid, 0) + mail.get(iid, 0)
            each = int(valuer.worth_for(iid, n) / n) if n else v.value    # a capped craft: the average over the stack
            items.append({'item_id': iid, 'name': it.name, 'quality': it.quality, 'class_id': it.class_id, 'subclass_id': it.subclass_id,
                          'stack': it.stack, 'count': counts.get(iid, 0) + mail.get(iid, 0),
                          'in_mail': mail.get(iid, 0), 'value': each, 'channel': v.channel, 'flags': flags,
                          'confidence': confidence(flags), 'sold_per_day': liq['sold_per_day'],
                          'sale_rate': liq['sale_rate'], 'liquidity_flags': liq['flags'], 'locked': it.locked,
                          'reagent': iid in reagents,
                          'contents': [x['name'] for x in v.contents[:3]]})
        return {'found': True, 'items': items, 'ended_auctions': sum(1 for a in c.get('auctions') or []
                                                                     if a.get('expires') and a['expires'] < now)}

    @staticmethod
    def _one_per_cooldown(ranked: list[Opportunity]) -> list[Opportunity]:
        """Keep only the best pick of each shared cooldown: doing one transmute blocks the others."""
        seen, out = set(), []
        for o in ranked:
            g = o.detail.get('cooldown_group')
            if g:
                if g in seen:
                    continue
                seen.add(g)
            out.append(o)
        return out

    @staticmethod
    def _varied(ranked: list[Opportunity], n: int, per_kind: int) -> list[str]:
        """The best n keys, at most per_kind of each kind (so one activity can't fill a section)."""
        seen: dict[str, int] = {}
        out = []
        for o in ranked:
            if seen.get(o.kind, 0) < per_kind:
                seen[o.kind] = seen.get(o.kind, 0) + 1
                out.append(o.key)
            if len(out) == n:
                break
        return out

    @staticmethod
    def _hourly_ok(o: Opportunity) -> bool:
        """A farming row good enough for Top picks: a gold/hour backed by Forever data, something you can do now. Not
        farm areas yet (their first version, 2026-12-14: a Gathering view only)."""
        return bool(o.gph and o.doable and o.kind != 'farm_area'
                    and not ({'classic_unconfirmed', 'classic_yields'} & set(o.flags))
                    and (o.kind != 'fishing_spot' or (o.detail.get('confirmed_by') and 'small_sample' not in o.flags))
                    and (o.kind != 'skin_spot' or 'small_sample' not in o.flags)
                    and (o.kind != 'mob_spot' or not ({'small_sample', 'elite', 'dungeon', 'everloot'} & set(o.flags)))
                    and (o.kind != 'object_spot' or not ({'small_sample', 'dungeon'} & set(o.flags))))

    def first_days_each(self, o: Opportunity) -> float:
        """Profit on one sale over the first days (learn_payback_days): a recipe TSM shows you don't know yet pays its
        price out of the sales of those days (at least one). The "occasional big flips" rank by it (checklist B3)."""
        lp = o.detail.get('learn_payback') or {}
        if lp.get('known') is False and lp.get('cost'):
            return o.profit_unit - lp['cost'] / max(1.0, (o.units_day or 0) * self.learn_days)
        return float(o.profit_unit)

    def top_picks(self, opps: list[Opportunity], n: int = 15) -> dict:
        bonus = float(self.s.get('switch_bonus', 1.5))
        bad = {'price_check_fails', 'not_worth_time', 'hard_to_sell', 'slow_seller', 'no_sales_data', 'cant_afford', 'unverified_recipe', 'above_region', 'black_market',
               'event_vendor', 'classic_disenchant', 'tsm_disenchant', 'disenchant_small_sample',
               'slow_payback'}            # a recipe whose price its first days' sales don't pay back (checklist B3)
        if self.sale_basis == 'realm':
            bad.add('listed_far_above_sales')     # realm prices: a listing 3x+ above what sells is not a pick
        bad.add('done_today')                     # done for today: the next best takes its place

        def clean(o, allow_unaffordable=False):
            return not (set(o.flags) & (bad - {'cant_afford'} if allow_unaffordable else bad))

        for o in opps:
            o.detail['confidence'] = confidence(o.flags)
            if not o.detail.get('rank'):
                o.score, o.detail['rank'] = self.rank(o)
        # "Unlock by levelling" and "switch professions" are about later: what you can afford today doesn't hide them
        later = [o for o in opps if o.kind in ('craft', 'vendor_flip') and clean(o, allow_unaffordable=True)]
        daily = [o for o in later if clean(o)]
        own = [o for o in daily if o.doable]
        best_own = max((o.daily for o in own), default=0)
        stretch = [o for o in later if not o.doable and 'other_profession' in o.flags
                   and o.detail.get('daily_if_affordable', o.daily) >= bonus * best_own]
        # data from another WoW version can't reach top picks until Forever data confirms it
        # (a fishing spot needs confirming Forever data and 30+ Forever catches: a few lucky trunks in a
        # small sample can make a zone look 3x better than it is)
        hourly = [o for o in opps if self._hourly_ok(o)]
        # ranked by Engine.rank: profit x how sure we are x risk x can-do-now x problems x preference
        key = lambda o: o.score
        # sections about later rank by what a pick earns once you have the gold and skill for it
        later_key = lambda o: self.rank(o, later=True)[0]
        return {
            # daily routines: about one sale a day or more (Pattern: Devilsaur Gauntlets, 0.26 a day, topped this)
            'now': [o.key for o in self._one_per_cooldown(sorted((o for o in own if o.units_day >= DAILY_ROUTINE),
                                                                 key=key, reverse=True))[:n]],
            # occasional big flips: slower sellers, ranked by what one sale earns x how sure we are
            'slow': [o.key for o in self._one_per_cooldown(sorted((o for o in own if 0 < o.units_day < DAILY_ROUTINE),
                                                                  key=lambda o: self.first_days_each(o) * o.detail['confidence'] * o.detail['rank']['risk'],
                                                                  reverse=True))[:8]],
            'level_up': [o.key for o in self._one_per_cooldown(sorted(
                (o for o in later if not o.doable and 'other_profession' not in o.flags), key=later_key, reverse=True))[:n]],
            'switch': [o.key for o in self._one_per_cooldown(sorted(stretch, key=later_key, reverse=True))[:5]],
            'hourly': self._varied(sorted(hourly, key=key, reverse=True), n, per_kind=5),
        }
