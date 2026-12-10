"""Server phase tracker (strategy item 4): where the server is, and what to get ready for.

Where the server is comes from Forever data only:
- each raid's own drops (Molten Core's Fiery Core and Lava Core, Blackwing Lair's Elementium Ore, ...): when any of
  them sells at least RAID_SOLD a day in the region (TSM), guilds are running that raid. On 10 Dec 2026 none did
  (Molten Core's are not even in TSM's data; Scale of Onyxia had 29 listed on the realm and none sold);
- the share of the region's gold traded a day that goes to goods of item level ENDGAME_LEVEL and up (each item a
  week's median of sold a day, times its sale price): MANY_AT_60 or more means many players at 60. It was 39% in the
  week of 13 Nov and 57% in the week to 10 Dec, when level-60 consumables and materials were surging;
- the Runecloth share of cloth sold (the Investments gauge), shown beside it.
The stages follow WoW Classic's order: levelling, many players at 60, then the raids (Molten Core and Onyxia,
Blackwing Lair, Zul'Gurub, Ahn'Qiraj, Naxxramas). What rose before each in Classic is hand-curated
(data/investments.json, "server_phases") and labelled Classic history: speculation, never Forever fact. Forever's
own raid schedule is not known to the app. Each item listed shows its Forever data beside it: sales now and then, its
peak-and-fade phase (demand.py), price, and the app's way in.
"""
from __future__ import annotations

import json
import time

from . import demand
from .investments import check_names
from .paths import DATA
from .pricing import usual_sale

ENDGAME_LEVEL = 55
MANY_AT_60 = 0.5
RAID_SOLD = 1.0
STATE_FILE = DATA / 'progression_state.json'
LEVELLING = {'key': 'levelling', 'name': 'Levelling',
             'classic': 'Most players are still levelling: goods for the levels they are at sell most, and each '
                        "level band's goods rise and fade as the crowd moves up."}


def load(curated: dict, items: dict) -> tuple[list[dict], list[dict]]:
    """The curated phases with every item and drop checked against the item database; the mismatches apart."""
    out, dropped = [], []
    for ph in (curated.get('server_phases') or {}).get('phases', []):
        kept_items, bad_items = check_names(ph.get('items', []), items)
        kept_drops, bad_drops = check_names(ph.get('drops', []), items)
        out.append({**ph, 'items': kept_items, 'drops': kept_drops})
        dropped += bad_items + bad_drops
    return out, dropped


def endgame_share(days_of: dict, items: dict, today: int, span: tuple[int, int]) -> dict | None:
    """The share of the region's gold traded a day (a week's median of sold a day x its sale price, every item) that
    goes to goods of item level ENDGAME_LEVEL and up, over one week of history."""
    gold = end = 0.0
    weeks = []
    for iid, days in days_of.items():
        it = items.get(iid)
        s = demand.side(days, today, span) if it else None
        if not s or not s['price']:
            continue
        g = s['sold'] * s['price']
        gold += g
        if it.item_level >= ENDGAME_LEVEL:
            end += g
        weeks.append((s['from'], s['to']))
    if not gold:
        return None
    return {'share': end / gold, 'gold': int(gold), 'endgame_gold': int(end),
            'from': min(w[0] for w in weeks), 'to': max(w[1] for w in weeks)}


def raid_status(phase: dict, prices: dict) -> dict:
    drops = []
    for d in phase.get('drops', []):
        p = prices.get(d['id']) or {}
        drops.append({'item_id': d['id'], 'name': d['name'], 'sold_per_day': float(p.get('regionSoldPerDay') or 0),
                      'listed': int(p.get('numAuctions') or 0), 'in_tsm': bool(p)})
    return {'drops': drops, 'run': any(d['sold_per_day'] >= RAID_SOLD for d in drops)}


def estimate(phases: list[dict], prices: dict, days_of: dict, items: dict, ctx: dict | None) -> dict:
    """Where the server is: the stage, the next one, and why (each reason a plain sentence with its numbers)."""
    now = then = None
    if ctx:
        now = endgame_share(days_of, items, ctx['today'], demand.WEEK)
        then = endgame_share(days_of, items, ctx['today'], ctx['then']) if ctx['then'] else None
    raids = [{'key': p['key'], 'name': p['name'], **raid_status(p, prices)} for p in phases if p.get('drops')]
    run = [r for r in raids if r['run']]
    if run:
        stage = run[-1]['key']
    elif now and now['share'] >= MANY_AT_60:
        stage = 'first_60s'
    else:
        stage = 'levelling'
    order = [LEVELLING] + phases
    keys = [p['key'] for p in order]
    i = keys.index(stage) if stage in keys else 0
    nxt = order[i + 1] if i + 1 < len(order) else None
    why = []
    if run:
        traded = ['{} ({})'.format(r['name'], ', '.join(f"{d['name']} {d['sold_per_day']:.0f} a day" for d in r['drops']
                                                         if d['sold_per_day'] >= RAID_SOLD)) for r in run]
        why.append('Raid drops trade on the auction house: ' + '; '.join(traded) + '. Guilds are running '
                   + ('it.' if len(run) == 1 else 'them.'))
    not_run = [r for r in raids if not r['run']]
    if not_run:
        why.append('No drop of ' + _join([r['name'] for r in not_run]) + f' sells {RAID_SOLD:.0f} or more a day in '
                   'the region, so guilds are not running ' + ('it' if len(not_run) == 1 else 'them') + ' yet.')
    if now:
        was = (f", up from {then['share']:.0%} in the week to {demand.day_text(then['to'])}" if then and
               now['share'] > then['share'] + 0.005 else f", down from {then['share']:.0%}" if then and
               now['share'] < then['share'] - 0.005 else '')
        why.append(f"Goods of item level {ENDGAME_LEVEL} and up take {now['share']:.0%} of the gold the region trades "
                   f"a day{was}; {MANY_AT_60:.0%} or more counts as many players at 60.")
    return {'stage': stage, 'stage_name': order[i]['name'], 'next': nxt['key'] if nxt else None,
            'next_name': nxt['name'] if nxt else None, 'endgame_now': now, 'endgame_then': then, 'raids': raids,
            'why': why, 'order': [{'key': p['key'], 'name': p['name'], 'classic': p.get('classic', '')} for p in order]}


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' or ' + names[-1]


def item_rows(phase: dict | None, items: dict, prices: dict, days_of: dict, ctx: dict | None,
              markets_rows: dict) -> list[dict]:
    """A phase's curated items with their Forever data: sold a day now and 3-4 weeks ago, peak-and-fade phase,
    price, how it is obtained and the app's way in."""
    out = []
    for e in (phase or {}).get('items', []):
        iid = e['id']
        it = items.get(iid)
        p = prices.get(iid) or {}
        days = days_of.get(iid, {})
        c = demand.compare(days, ctx)
        ph = demand.phase(days, ctx, c)
        m = markets_rows.get(iid) or {}
        out.append({'item_id': iid, 'name': it.name if it else e['name'], 'quality': it.quality if it else 1,
                    'note': e.get('note', ''), 'sold_per_day': float(p.get('regionSoldPerDay') or 0),
                    'price': usual_sale(p) or None, 'listed': int(p.get('numAuctions') or 0), 'demand': c,
                    'phase': ph if ph and ph['phase'] else None, 'sources': m.get('sources', []),
                    'ways': m.get('ways', []), 'yours': bool(m.get('yours'))})
    return out


def build(curated: dict, items: dict, prices: dict, days_of: dict, ctx: dict | None, markets_rows: dict) -> dict:
    """Everything the Investments tab's phase tracker shows."""
    phases, dropped = load(curated, items)
    est = estimate(phases, prices, days_of, items, ctx)
    by = {p['key']: p for p in phases}
    return {**est, 'now_items': item_rows(by.get(est['stage']), items, prices, days_of, ctx, markets_rows),
            'next_items': item_rows(by.get(est['next']), items, prices, days_of, ctx, markets_rows),
            'now_classic': (by.get(est['stage']) or LEVELLING).get('classic', ''),
            'next_classic': (by.get(est['next']) or {}).get('classic', ''), 'dropped': dropped,
            'settings': {'endgame_level': ENDGAME_LEVEL, 'many_at_60': MANY_AT_60, 'raid_sold': RAID_SOLD}}


def events(prev_stage: str | None, est: dict, next_ids: set, prev_phases: dict | None, phases_now: dict, names,
           now: int) -> list[dict]:
    """Alerts: the server moved to another stage (from the last stage the app saw, kept across restarts), and an item
    the next phase used in Classic just started rising (from the last price update's phases)."""
    out = []
    if prev_stage and prev_stage != est['stage']:
        out.append({'ts': now, 'type': 'server_phase', 'key': f"phase:{est['stage']}", 'item_id': None,
                    'text': f"Server phase: now {est['stage_name']}. " + ' '.join(est['why'][:1]), 'important': True})
    if prev_phases is not None and est.get('next_name'):
        for iid in sorted(next_ids):
            ph = phases_now.get(iid)
            if ph and ph['phase'] == 'rising' and prev_phases.get(iid) != 'rising':
                out.append({'ts': now, 'type': 'prepare', 'key': f'prepare:{iid}', 'item_id': iid,
                            'text': f"{names(iid)}: sales started rising ({ph['now_sold']:,.0f} a day in the region). "
                                    f"In WoW Classic it sold most with {est['next_name']}, the next phase: get ready.",
                            'important': False})
    return out


def load_state(path=None) -> dict:
    try:
        return json.loads((path or STATE_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_state(stage: str, path=None):
    path = path or STATE_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'stage': stage, 'ts': int(time.time())}), encoding='utf-8')
    except OSError:
        pass
