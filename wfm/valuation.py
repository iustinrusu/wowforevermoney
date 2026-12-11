"""What an item is worth to you: the best of every way to turn it into gold, at current prices.

Ways to turn an item into gold ("channels"):
- sell it on the AH (after the cut; a stray high listing with no sales behind it counts at the sale price),
- sell it to a vendor,
- use it in a recipe (the best craft it goes into),
- open it (trunks, clams, crates, lockboxes): the expected value of its contents, each valued the same way.
Disenchanting is shown beside them, never chosen as the best way: it takes an enchanter with the skill, and its
results come from TSM's disenchant table first (an estimate; the user's choice, 2026-12-07), else from the item's
Wowhead Forever Disenchanting counts (ForeverRecipes' WoW Classic table only when TSM's is missing), so it informs,
it doesn't decide (flag `disenchant_more` when it may be worth more).

Why this exists: items whose worth comes from opening them have no AH price (they're often soulbound) and a
tiny vendor price, so judging by AH/vendor/crafting alone made a Mithril Bound Trunk "worth 2c" while it
holds Mageweave, Runecloth and leather. The client's own item flags say which items can be opened, so an
openable item without known contents is flagged (its value is only a floor) instead of silently undervalued.

Contents data is Forever only, Wowhead Forever first (the user, 2026-12-11, checklist B4): per item, the Wowhead
Forever count with the most openings behind it (the box's own page, items' "Contained in" rows, the containers file);
your own openings (ForeverMoneyBridge) only for items no Wowhead Forever count has, labelled as a small sample, and not
at all once the box's own page is read. Shown beside the value, never counted: the coins inside a box and the quests an
item is for (WoW Classic's figures, classicrewards.py: Wowhead lists neither), and the Lockpicking skill a lock needs
(the game's Lock table). Values follow current prices, so they move with every TSM update.

Crafted worth holds only for as many units a day as the recipe can use (the user's decision, 2026-11-15): its
cooldown and what the product's market takes at your share. Every unit beyond that is worth the next best channel
(usually its sale price). Thorium Bar: 21g 65s through Transmute: Arcanite, for 1 every 2 days; the rest at 17s.
So a quantity is valued with `worth_for` (a bag of 20, an hour's loot), never as one unit's worth x the count.

No value is above what buying one costs (the user's decision, 2026-11-20): one you hold or loot only saves buying one.
Crafted worth is capped where it is worked out (Engine.best_uses); this module also holds every other way (opening
it, a channel added later) at the buy price as a safety net, and records each time it had to in `Valuer.breaches`:
Data health shows them as an error, since some part of the app broke the rule. A vendor's price is the exception:
a vendor pays it whatever the AH lists.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import classicrewards, gamedata
from .pricing import fmt_money, usual_sale

INF = float('inf')
OPEN_DEPTH = 2              # a container inside a container is valued; deeper than that isn't
WORTH_OPENING = 1.2         # flag "open it" when opening beats selling by 20%+
CRAFT_DEMAND = 50           # flag a crafting value when its product's market absorbs fewer units/day than this


@dataclass
class Value:
    value: int
    channel: str                         # AH | vendor | craft | open | none
    how: str
    flags: tuple = ()
    channels: dict = field(default_factory=dict)    # every channel that applies -> copper
    contents: list = field(default_factory=list)    # for 'open': top contents [{item_id, per_open, value}]
    contents_source: str = ''
    if_skilled: dict | None = None      # a recipe you can't make yet that would be worth more
    crafted: int = 0                     # craft channel: what one unit is worth crafted (before the daily cap)
    craft_cap: float | None = None       # craft channel: units a day the recipe can use at that worth
    beyond: int = 0                      # craft channel: what each unit beyond the cap is worth (next best channel)
    cap_by: str = ''                     # 'cooldown' or 'market': what sets the cap
    disenchant: dict | None = None       # Engine.disenchant (Forever counts, else an estimate table): shown, never chosen
    coins: tuple | None = None           # a box's coins, (min, max) copper, WoW Classic: shown, never counted
    lock_skill: int | None = None        # the Lockpicking skill its lock needs (the game's Lock table)
    quests: list = field(default_factory=list)   # quests it is for, WoW Classic rewards (once): shown, never counted


def capped_total(crafted: float, cap: float | None, beyond: float, qty: float) -> float:
    """qty units in a day: crafted worth for up to `cap` of them, `beyond` for the rest (cap None = no limit)."""
    if qty <= 0:
        return 0.0
    if cap is None:
        return crafted * qty
    made = min(qty, max(cap, 0.0))
    return crafted * made + beyond * (qty - made)


def per_day_text(n: float) -> str:
    """0.5 -> '1 every 2 days', 3.4 -> '3.4 a day'."""
    if n <= 0:
        return 'none a day'
    if n < 1:
        return f'1 every {1 / n:.0f} days' if 1 / n < 10 else f'1 every {1 / n:.0f} days (rarely)'
    return f'{n:.0f} a day' if n >= 10 else f'{n:.1f} a day'.replace('.0 a day', ' a day')


def merge_contents(wowhead: dict | None, own: dict | None, pages: dict | None = None) -> dict[int, dict]:
    """box id -> {'per_open': {item: average quantity an opening}, 'counts': {item: (times, openings)}, 'from': {item:
    'wowhead' | 'own'}, 'opened': the biggest sample behind it, 'complete': its whole contents read on Wowhead Forever,
    'own_items': items from your openings, 'own_opened': your openings, 'sources': [...]}

    Wowhead Forever first (the user, 2026-12-11): per item, the Wowhead Forever count with the most openings behind it.
    wowhead: the containers file (a box's Contains tab, read 2026-11-13: complete)
             {"21228": {"opened": 608, "items": [[id, times, min, max], ...], "checked": ...}}
    pages:   wowhead_items.box_contents: items' "Contained in" rows (only the items read) or the box's own page
    own:     ForeverMoneyBridge {21228: {"opened": 3, "items": {id: quantity}}}: only for items no Wowhead Forever count
             has, and not once the box's whole contents are read (a small sample: the Heavy Junkbox's 9s rested on 3)
    """
    out: dict[int, dict] = {}

    def box(iid):
        return out.setdefault(int(iid), {'per_open': {}, 'counts': {}, 'from': {}, 'opened': 0, 'complete': False,
                                         'own_items': set(), 'own_opened': 0, 'sources': []})

    def put(o, cid, per_open, times, opened):
        old = o['counts'].get(cid)
        if old is None or opened > old[1]:
            o['per_open'][cid], o['counts'][cid], o['from'][cid] = per_open, (times, opened), 'wowhead'
        o['opened'] = max(o['opened'], opened)

    for iid, c in (wowhead or {}).items():
        opened = int(c.get('opened') or 0)
        if not opened:
            continue
        o = box(iid)
        o['complete'] = True
        for row in c.get('items') or []:
            cid, times, lo, hi = int(row[0]), int(row[1]), int(row[2]), int(row[3])
            put(o, cid, times * (lo + hi) / 2 / opened, times, opened)
        o['sources'].append(f'Wowhead Forever ({opened:,} opened, {c.get("checked", "?")})')
    for iid, s in (pages or {}).items():
        o = box(iid)
        for cid, per_open in (s.get('items') or {}).items():
            times, opened = s['counts'][cid]
            put(o, int(cid), per_open, times, opened)
        if s.get('complete'):
            o['complete'] = True
            o['sources'].append(f"Wowhead Forever: its own page ({s.get('own_looted') or s['looted']:,} opened, "
                                f"read {s.get('read') or '?'})")
        else:
            n = len(s.get('items') or {})
            o['sources'].append(f"Wowhead Forever: {n} item page{'s' if n != 1 else ''} that list it "
                                f"(read {s.get('read') or '?'})")
    for iid, c in (own or {}).items():
        opened = int((c or {}).get('opened') or 0)
        if not opened:
            continue
        o = box(iid)
        o['own_opened'] = opened
        if o['complete']:
            continue                  # its whole contents are read on Wowhead Forever: your openings aren't used
        for cid, q in ((c or {}).get('items') or {}).items():
            cid = int(cid)
            if cid not in o['counts']:
                o['per_open'][cid], o['counts'][cid], o['from'][cid] = int(q) / opened, (int(q), opened), 'own'
                o['own_items'].add(cid)
        if not o['counts'] or o['own_items']:
            o['opened'] = max(o['opened'], opened)
            o['sources'].append(f"your {opened} opening{'s' if opened != 1 else ''} (a small sample)")
    return out


class Valuer:
    def __init__(self, engine, best_use: dict[int, dict], contents: dict[int, dict]):
        self.e = engine
        self.best_use = best_use or {}
        self.contents = contents or {}
        self._cache: dict[tuple, Value] = {}
        self.breaches: dict[int, dict] = {}      # item -> the value above the buy price that was held (Data health)

    def value(self, iid: int, _depth: int = 0) -> Value:
        key = (iid, _depth)
        if key not in self._cache:
            self._cache[key] = self._value(iid, _depth)
        return self._cache[key]

    def worth(self, iid: int) -> int:
        """One unit's worth (a single unit of a capped craft counts at crafted worth only for its share of a day)."""
        return self.value(iid).value

    def worth_for(self, iid: int, qty: float) -> int:
        """What qty units are worth in a day: crafted worth only for as many as the recipe can use a day."""
        v = self.value(iid)
        if v.channel != 'craft':
            return int(v.value * qty)
        return int(capped_total(v.crafted, v.craft_cap, v.beyond, qty))

    def lanes(self, iid: int) -> list[tuple[float, float, str]]:
        """The ways to turn an item into gold, best first, each with how many a day it takes: (worth each, units a
        day, channel). Crafting: as many as the recipe can use; the AH: your share of the region's daily sales; a
        vendor or opening it: any number. Never above the item's value (the buy-price rule)."""
        v = self.value(iid)
        top = float(v.value) if 'held_at_buy_price' in v.flags else INF      # the safety net held it there
        out = []
        if v.channel == 'craft' and v.crafted:
            out.append((float(min(v.crafted, top)), INF if v.craft_cap is None else float(v.craft_cap), 'craft'))
        for ch, worth in v.channels.items():
            if ch == 'craft' or worth <= 0:
                continue
            cap = float(self.e.demand_per_day(iid, 'AH')) if ch == 'AH' and hasattr(self.e, 'demand_per_day') else INF
            out.append((float(min(worth, top)), cap, ch))
        return sorted(out, key=lambda x: -x[0])

    def unit_worth(self, iid: int, qty: float) -> float:
        """Average worth of one unit when you farm qty of them a day (an hour's loot: qty = per loot x loots an hour).

        The market limit (the user, 2026-11-20, mob farming review): the units go to the best way first, each only
        as far as it takes them in a day (`lanes`), the rest to the next: an hour of Tanaris air elementals gives
        about 48 Breaths of Wind while your share of the region's sales is about 10 a day, so the other 38 count at
        what a vendor pays. Before, all counted at the AH price; crafted worth was already limited (2026-11-15)."""
        lanes = self.lanes(iid)
        if not lanes:
            return 0.0
        if qty <= 1e-9:
            return next((w for w, cap, _ in lanes if cap > 0), 0.0)
        if qty <= lanes[0][1]:
            return lanes[0][0]                  # all of it fits the best way (exactly, no rounding on the way)
        left, total = float(qty), 0.0
        for worth, cap, _ in lanes:
            take = min(left, cap)
            total += take * worth
            left -= take
            if left <= 1e-9:
                break
        return total / qty

    def _value(self, iid: int, depth: int) -> Value:
        e = self.e
        item = e.gd.items.get(iid)
        channels, flags = {}, []
        sell, channel, q = e.sell_value(iid)
        if channel == 'AH' and q and {'no_sales_data', 'above_region', 'listed_far_above_sales'} & set(q.flags):
            # a lone listing far above the region (or no recorded sale at all) isn't a price you'd get: value
            # contents and catches at the actual sale price, or not on the AH at all if it never sold
            flags.append('ah_price_doubtful')
            sale = usual_sale(e.price(iid))
            lost = e.lost_deposits(iid) if hasattr(e, 'lost_deposits') else 0     # unsold listings' deposits (B3)
            sell = max(0, min(sell, int(sale * (1 - e.cut)) - lost)) if sale else 0
        vendor = 0 if not item or 'sell_price' in getattr(item, 'untrusted', ()) else item.sell_price
        tradeable = gamedata.can_auction(item)      # not when it binds when picked up or is a bound quest item
        if channel == 'AH' and sell > 0 and tradeable:
            channels['AH'] = sell
        if vendor:
            channels['vendor'] = vendor
        use = self.best_use.get(iid)
        if_skilled = None
        if use and use['value'] > max([0, use.get('doable_value') or 0] + list(channels.values())) and not use.get('doable'):
            if_skilled = {'value': int(use['value']), 'recipe': use['recipe'], 'profession': use['profession'],
                          'skill': use.get('skill')}
            flags.append('more_with_skill')
        contents, source, coins, lock_skill = [], '', None, None
        if item and item.openable:
            c = self.contents.get(iid)
            if c and depth < OPEN_DEPTH:
                total = 0.0
                for cid, per_open in c['per_open'].items():
                    v = self.value(cid, depth + 1).value
                    total += per_open * v
                    times, opened = c['counts'][cid]
                    contents.append({'item_id': cid, 'name': e.name(cid), 'per_open': round(per_open, 3), 'value': v,
                                     'source': 'your openings' if c['from'][cid] == 'own' else 'Wowhead Forever',
                                     'opened': opened})
                contents.sort(key=lambda r: -r['per_open'] * r['value'])
                channels['open'] = int(total)
                source = ' + '.join(c['sources'])
                if not c['complete'] and 'wowhead' in c['from'].values():
                    flags.append('contents_partial')    # items' pages only: what isn't read yet is missing (a floor)
                if c['own_items']:
                    flags.append('contents_own')        # some items from your own few openings
            elif not c:
                flags.append('contents_unknown')
            coins = classicrewards.coins(getattr(e.w, 'classic_rewards', None), iid) if hasattr(e, 'w') else None
            if item.locked:
                flags.append('locked')
                lock_skill = (getattr(e.gd, 'lock_skill', None) or {}).get(item.lock_id)
        quests = self.quests(iid) if depth == 0 else []     # reward items are valued at depth 2: no loops
        crafted, cap, beyond, cap_by = 0, None, 0, ''
        if use and (use.get('doable_value') or 0) > 0:     # only recipes you can make now
            crafted, beyond = int(use['doable_value']), max([0] + list(channels.values()))
            cap = use.get('doable_units_per_day')
            cap_by = use.get('doable_cap_by') or 'market'
            # one unit: crafted worth for the share of it the recipe can use a day, the rest at the next best channel
            channels['craft'] = int(capped_total(crafted, cap, beyond, 1))
        de = e.disenchant(iid) if item and item.class_id in (2, 4) and item.quality >= 2 and hasattr(e, 'disenchant') else None
        if de and de['value'] > max([0] + list(channels.values())):
            flags.append('disenchant_more')
        if not channels:
            return Value(0, 'none', 'no known way to turn it into gold', tuple(flags + ['no_value']), {},
                         if_skilled=if_skilled, disenchant=de, coins=coins, lock_skill=lock_skill, quests=quests)
        best = max(channels, key=lambda k: channels[k])
        if best == 'open' and channels['open'] >= WORTH_OPENING * max(channels.get('AH', 0), vendor, 1):
            flags.append('open_it')
        if best == 'craft' and use and (use.get('doable_units_per_day') or 0) < CRAFT_DEMAND:
            flags.append('craft_limited_demand')    # beyond that many a day, it's worth its sale price
        how = {'AH': 'sell on the AH', 'vendor': 'sell to a vendor', 'open': 'open it',
               'craft': f"{use['doable_profession']}: {use['doable_recipe']}" if use else 'craft'}[best]
        if best == 'craft' and use and use.get('doable_capped'):
            # Engine.best_uses: never more than buying one costs; the craft's profit is on the craft's own row
            flags.append('crafted_at_buy_price')
            how += (f" (counted at what buying one costs on the AH, {fmt_money(use.get('buy_now') or crafted)}: one "
                    "you have only saves buying one; the craft's own profit is on its Crafting row)")
        if best == 'craft' and cap is not None and cap < CRAFT_DEMAND:
            why = "the recipe's cooldown" if cap_by == 'cooldown' else 'what its market takes at your share'
            how += (f' (worth {fmt_money(crafted)} crafted, for up to {per_day_text(cap)}: {why}; the rest at '
                    f'{fmt_money(beyond)} each)')
        if best != 'craft':
            crafted, cap, beyond, cap_by = 0, None, 0, ''
        value = channels[best]
        buy = e.buy_now(iid) if hasattr(e, 'buy_now') else None
        if buy is not None and best != 'vendor' and value > buy:
            # the safety net: never above what buying one costs (a vendor's price aside, that is paid whatever)
            held = max(buy, channels.get('vendor', 0))
            self.breaches[iid] = {'item_id': iid, 'name': e.name(iid), 'channel': best, 'value': value, 'buy': buy,
                                  'held': held, 'how': how}
            value, crafted = held, min(crafted, held)
            flags.append('held_at_buy_price')
            how += f' (held at what buying one costs, {fmt_money(buy)})'
        return Value(value, best, how, tuple(flags), channels, contents[:12], source, if_skilled,
                     crafted, cap, beyond, cap_by, de, coins, lock_skill, quests)

    def quests(self, iid: int) -> list[dict]:
        """The quests an item is for (classicrewards.quests_for: only ones Forever's quest list has), each reward item
        at what it is worth: shown in the item's details, never counted (a quest pays once per character)."""
        e = self.e
        w = getattr(e, 'w', None)
        data = getattr(w, 'classic_rewards', None)
        if not data:
            return []
        q = getattr(w, 'questie', None)
        start = ((q.items.get(iid) or {}).get('startQuest') if q else None) or None
        out = classicrewards.quests_for(data, iid, q.quests if q else {}, start)
        for x in out:
            x['items'] = [{'item_id': i, 'name': e.name(i), 'count': n, 'value': self.value(i, OPEN_DEPTH).value * n}
                          for i, n in x['items']]
            x['choice'] = [{'item_id': i, 'name': e.name(i), 'count': n, 'value': self.value(i, OPEN_DEPTH).value * n}
                           for i, n in x['choice']]
        return out
