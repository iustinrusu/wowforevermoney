"""Demand trends (strategy item 9): which items sell more, or less, than a few weeks ago.

Read from TSM's region numbers in this app's price history (Forever data): how many sell a day in the region, and the
region's average sale price. Region numbers are the same for every realm, so the starter history counts too.

How it is read (checked on the real history, 2026-12-10):
- TSM's region "sold a day" changes once a day (every busy item's value changes at one snapshot each morning) and
  swings about a quarter from one day to the next, even for items that sell over 1,000 a day. One day says little,
  so each side of a comparison is the median over a week of days, and needs at least MIN_DAYS of them.
- The whole region sells more as the server fills up and more players run TSM: the typical item sold 39% more in the
  first week of December than in mid-November. So an item's change is set against the typical item's (the median
  change of every item that sells at least MIN_SOLD a day) over the same weeks. Selling more = growing at least
  RISE times as fast as the typical item; selling less = at most 1/RISE as fast.
- The weeks compared: the last 7 days of history against the week 3-4 weeks earlier (2-3 weeks when the history is
  shorter), plus the last 7 days against the 7 before, which shows whether a rise is still going or has turned.
- The region's average sale price beside it gives the likely reason: more sold at a higher price is more demand;
  more sold at a lower price is more supply. TSM's sale price is a long average, so it moves slowly.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timezone

DAY = 86400
WEEK = (0, 7)                    # days back: (newest, oldest), the newest end excluded
PREV = (7, 14)
THEN = ((21, 28), (14, 21))      # the earlier week: 3-4 weeks back, else 2-3
MIN_DAYS = 2                     # days with data a week needs
MIN_SOLD = 5                     # sold a day in the busier week; below it TSM's counts are too small to call
MIN_TYPICAL = 20                 # items needed to say how the typical item changed
RISE = 1.5
FALL = 1 / RISE
PRICE_MOVE = 0.10                # the sale price moved: 10% or more

READINGS = {
    ('up', 'up'): ('more_demand', 'Selling more, at a higher price: more people want it.'),
    ('up', 'down'): ('more_supply', 'Selling more, but cheaper: more of it is offered (more sellers, or cheaper to '
                                    'make or farm).'),
    ('up', 'steady'): ('more_demand_met', 'Selling more at about the same price: more people want it, and sellers '
                                          'keep up.'),
    ('down', 'up'): ('less_supply', 'Selling less, at a higher price: less of it is offered (it got scarcer).'),
    ('down', 'down'): ('less_demand', 'Selling less, at a lower price: fewer people want it.'),
    ('down', 'steady'): ('less', 'Selling less at about the same price.'),
}


def per_day(series: list[dict]) -> dict[int, tuple]:
    """{day: (sold a day, region sale price or None)} from price history snapshots and daily candles (days since
    1970, UTC). TSM's value changes once a day: the day's last one is kept."""
    out: dict[int, tuple] = {}
    for s in sorted(series, key=lambda s: s['ts']):
        if s.get('sold_per_day') is not None:
            out[s['ts'] // DAY] = (float(s['sold_per_day']), s.get('region_sale') or None)
    return out


def side(days: dict[int, tuple], today: int, span: tuple[int, int]) -> dict | None:
    """One week of a comparison: the median sold a day and sale price over the days in it, or None with too few."""
    newest, oldest = span
    got = sorted((d, v) for d, v in days.items() if today - oldest < d <= today - newest)
    if len(got) < MIN_DAYS:
        return None
    prices = [v[1] for _, v in got if v[1]]
    return {'sold': statistics.median(v[0] for _, v in got), 'price': statistics.median(prices) if prices else None,
            'from': got[0][0], 'to': got[-1][0], 'days': len(got)}


def latest_day(days_of: dict[int, dict]) -> int | None:
    return max((d for days in days_of.values() for d in days), default=None)


def choose_then(days_of: dict[int, dict], today: int) -> tuple[int, int] | None:
    """The earlier week, the same for every item (so the typical item's change applies to all): the first of THEN
    with MIN_DAYS days of history."""
    have = {d for days in days_of.values() for d in days}
    for newest, oldest in THEN:
        if sum(1 for d in have if today - oldest < d <= today - newest) >= MIN_DAYS:
            return newest, oldest
    return None


def typical(days_of: dict[int, dict], today: int, span: tuple[int, int] | None) -> dict:
    """How the typical item's sold a day changed from `span` to the last week: the median ratio over every item that
    sells at least MIN_SOLD a day in one of them. factor 1.0 (no market-wide change assumed) with too few items."""
    ratios = []
    for days in days_of.values():
        a, b = side(days, today, WEEK), side(days, today, span) if span else None
        if a and b and b['sold'] > 0 and max(a['sold'], b['sold']) >= MIN_SOLD:
            ratios.append(a['sold'] / b['sold'])
    known = len(ratios) >= MIN_TYPICAL
    return {'factor': statistics.median(ratios) if known else 1.0, 'items': len(ratios), 'known': known}


def context(days_of: dict[int, dict], today: int | None = None) -> dict | None:
    """What every item's comparison shares: the last day of history, the weeks compared, the typical item's change."""
    today = today if today is not None else latest_day(days_of)
    if today is None:
        return None
    then = choose_then(days_of, today)
    return {'today': today, 'then': then, 'typical_then': typical(days_of, today, then),
            'typical_prev': typical(days_of, today, PREV)}


def _trend(now: dict, before: dict | None, factor: float) -> dict | None:
    if not before or max(now['sold'], before['sold']) < MIN_SOLD:
        return None
    if before['sold'] <= 0:          # sold none that week, at least MIN_SOLD a day now
        return {'change': None, 'rel': None, 'trend': 'up', 'from_nothing': True}
    change = now['sold'] / before['sold']
    rel = change / factor
    return {'change': change - 1, 'rel': rel, 'trend': 'up' if rel >= RISE else ('down' if rel <= FALL else 'steady'),
            'from_nothing': False}


def compare(days: dict[int, tuple], ctx: dict | None) -> dict | None:
    """One item: the last week against the earlier week (`then`) and the week before (`prev`), each with its change,
    its change against the typical item's, and up / down / steady; the price change and the likely reason."""
    if not ctx:
        return None
    today = ctx['today']
    now = side(days, today, WEEK)
    if not now:
        return None
    then = side(days, today, ctx['then']) if ctx['then'] else None
    prev = side(days, today, PREV)
    out = {'now': now, 'then': then, 'prev': prev,
           'vs_then': _trend(now, then, ctx['typical_then']['factor']),
           'vs_prev': _trend(now, prev, ctx['typical_prev']['factor'])}
    pc = None
    if then and then['price'] and now['price']:
        pc = now['price'] / then['price'] - 1
    out['price_change'] = pc
    t = out['vs_then']
    if t and t['trend'] != 'steady':
        move = 'steady' if pc is None or abs(pc) < PRICE_MOVE else ('up' if pc > 0 else 'down')
        out['reading'], out['reading_text'] = READINGS[(t['trend'], move)]
    else:
        out['reading'], out['reading_text'] = ('steady', 'About in step with the typical item.') if t else (None, '')
    return out


def extra_gold(c: dict, factor: float) -> int:
    """Gold a day the item's market gained (or lost) beyond the typical item's change: price now x (sold a day now -
    sold a day then x the typical item's change). Ranks the lists, so a cheap item's big percentage can't top them."""
    price = c['now']['price'] or (c['then'] or {}).get('price') or 0
    then = c['then']['sold'] if c['then'] else 0
    return int(price * (c['now']['sold'] - then * factor))


def signal(c: dict | None, ctx: dict | None) -> dict:
    """The Market tab's "Demand trend" signal for one item: +1 selling more, -1 selling less, 0 in step."""
    name = 'Demand trend'
    t = (c or {}).get('vs_then')
    if not t:
        return {'name': name, 'score': None,
                'reading': 'not enough history yet: it needs a week of region sales now and one 2-4 weeks earlier, '
                           f'with at least {MIN_SOLD} sold a day in one of them'}
    typ = ctx['typical_then']
    now = f"{_sold(c['now']['sold'])} ({week_text(c['now'])})"
    if t['from_nothing']:
        what = f"sold a day in the region, the median of each week: none ({week_text(c['then'])}) → {now}"
    else:
        what = (f"sold a day in the region, the median of each week: {_sold(c['then']['sold'])} "
                f"({week_text(c['then'])}) → {now}, {t['change']:+.0%}; the typical item {typ['factor'] - 1:+.0%}")
    return {'name': name, 'score': {'up': 1, 'down': -1}.get(t['trend'], 0), 'reading': what}


def _sold(v: float) -> str:
    return f'{v:.1f}' if v < 10 else f'{v:,.0f}'


def day_text(day: int) -> str:
    d = datetime.fromtimestamp(day * DAY, timezone.utc)
    return f'{d.day} {d:%b}'


def week_text(w: dict) -> str:
    return day_text(w['from']) if w['from'] == w['to'] else f"{day_text(w['from'])}-{day_text(w['to'])}"


def build(days_of: dict[int, dict], ctx: dict | None, items: dict, markets_rows: dict) -> list[dict]:
    """Every item with a comparison against the earlier week, with what the app knows about getting it.
    markets_rows: item -> its Biggest markets row (category, how it is obtained, your way in)."""
    if not ctx or not ctx['then']:
        return []
    factor = ctx['typical_then']['factor']
    out = []
    for iid, days in days_of.items():
        c = compare(days, ctx)
        if not c or not c['vs_then']:
            continue
        it = items.get(iid)
        m = markets_rows.get(iid) or {}
        out.append({'item_id': iid, 'name': it.name if it else str(iid), 'quality': it.quality if it else 1,
                    'category': it.category if it else '', **c, 'trend': c['vs_then']['trend'],
                    'extra': extra_gold(c, factor), 'ways': m.get('ways', []), 'yours': bool(m.get('yours')),
                    'sources': m.get('sources', [])})
    return out


FILTERS = {'all': lambda r: True, 'yours': lambda r: r['yours'], 'way': lambda r: bool(r['ways'])}


def page(rows: list[dict], direction: str = 'up', filt: str = 'all', offset: int = 0, limit: int = 25) -> dict:
    """Selling more (most gold a day gained first) or selling less (most lost first), filtered, one page."""
    up = direction != 'down'
    chosen = [r for r in rows if r['trend'] == ('up' if up else 'down') and FILTERS.get(filt, FILTERS['all'])(r)]
    chosen.sort(key=lambda r: -r['extra'] if up else r['extra'])
    for n, r in enumerate(chosen):
        r['rank'] = n + 1
    return {'rows': chosen[offset:offset + limit], 'total': len(chosen), 'up': sum(1 for r in rows if r['trend'] == 'up'),
            'down': sum(1 for r in rows if r['trend'] == 'down'),
            'steady': sum(1 for r in rows if r['trend'] == 'steady'), 'compared': len(rows)}
