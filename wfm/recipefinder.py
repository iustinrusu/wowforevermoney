"""Recipe finder (strategy item 6): every recipe you have to learn, where it comes from, what it costs, what it earns.

One row per recipe of the crafting professions that doesn't come with the profession:
- the ways to learn it: a trainer (ForeverRecipes' fee), vendors (price, limited stock, or another currency), the
  recipe item on the auction house (TSM), drops (Wowhead Forever's counts where the recipe item's page has been read,
  Forever fact; else ForeverRecipes' recorded chances, partly WoW Classic reference data), chests and containers,
  quests (ForeverRecipes, QuestieDB). A drop from WORLD_MOBS or more kinds of mob, each under WORLD_CHANCE, is a
  world drop;
- the cheapest way with gold now, and the AH price against a vendor's where both exist (a vendor flip row when the
  app found one);
- what it earns: the app's best craft row for it (profit a day, and when learning it pays back), a row without a
  problem (the engine's PROBLEM_FLAGS, or a disenchant value that is only an estimate) before one with, as in Top
  picks: a craft-and-disenchant row needing an enchanter, for a product that barely sells, is not the recipe's worth;
- whether to get it ahead of the next phase: its product is on the next phase's list (WoW Classic history, the phase
  tracker) or its sales are rising in Forever (peak and fade).
"""
from __future__ import annotations

from .engine import PROBLEM_FLAGS, PROFESSIONS

CRAFTING = ('Alchemy', 'Blacksmithing', 'Cooking', 'Enchanting', 'Engineering', 'First Aid', 'Leatherworking',
            'Poisons', 'Tailoring')
WORLD_MOBS = 10          # kinds of mob that drop it
WORLD_CHANCE = 0.005     # each under 0.5% of kills
GOLD_WAYS = ('trainer', 'vendor', 'ah')
ESTIMATES = {'classic_disenchant', 'tsm_disenchant'}      # a disenchant value from an estimate table, never a Top pick
SHOWN_FLAGS = ('hard_to_sell', 'slow_seller', 'no_sales_data', 'slow_payback', 'price_check_fails', 'classic_disenchant',
               'tsm_disenchant')


def clean(o) -> bool:
    """A craft row without a problem: what the recipe can be counted on to earn."""
    return not (set(o.flags) & (PROBLEM_FLAGS | ESTIMATES | {'price_check_fails'}))


def forever_drops(pages: dict, item_ids: list[int], npc_name, zone_name) -> dict | None:
    """Wowhead Forever's "Dropped by" counts for a recipe's items (pages read by hand): the mobs by chance, how many
    kinds of mob, and whether it is a world drop. None when no page of them has been read."""
    rows, read = [], None
    for iid in item_ids:
        page = ((pages or {}).get('items') or {}).get(str(iid))
        if not page:
            continue
        read = max(read or '', page.get('read') or '')
        for r in ((page.get('tabs') or {}).get('dropped-by') or {}).get('rows') or []:
            if r.get('outof', 0) > 0:
                rows.append({'npc': r['id'], 'name': npc_name(r['id']), 'chance': r['count'] / r['outof'],
                             'count': r['count'], 'kills': r['outof'],
                             'zone': zone_name((r.get('location') or [None])[0]), 'item': iid})
    if read is None:
        return None
    rows.sort(key=lambda r: (-r['chance'], -r['kills']))
    world = len(rows) >= WORLD_MOBS and all(r['chance'] < WORLD_CHANCE for r in rows)
    return {'mobs': rows[:5], 'mob_count': len(rows), 'world': world, 'read': read}


def ways(src: dict, wh: dict | None) -> list[dict]:
    """The ways to learn a recipe, each {'kind', 'cost' (copper, None = not for gold), ...}, cheapest gold ways first."""
    out = []
    if src.get('trainer_count') or src.get('fee') is not None:
        out.append({'kind': 'trainer', 'cost': src.get('fee'), 'skill': src.get('fee_skill'),
                    'trainers': src.get('trainers') or [], 'count': src.get('trainer_count') or 0})
    for v in src.get('sold_by') or []:
        if v.get('copper') is not None or not v.get('cost_text'):     # gold, or a vendor whose price isn't recorded
            out.append({'kind': 'vendor', 'cost': v.get('copper'), 'limited': bool(v.get('limited')), 'npc': v['npc'],
                        'name': v['name'], 'zone': v.get('zone') or '', 'item': v.get('item')})
        else:                                                           # Merchant's Favor, tokens, items
            out.append({'kind': 'currency', 'cost': None, 'text': v['cost_text'], 'npc': v['npc'], 'name': v['name'],
                        'zone': v.get('zone') or '', 'item': v.get('item')})
    for i in src.get('items') or []:
        if i.get('ah'):
            out.append({'kind': 'ah', 'cost': i['ah']['cost'], 'source': i['ah']['source'], 'item': i['item_id'],
                        'name': i['name']})
    if wh and wh['mob_count']:
        out.append({'kind': 'world_drop' if wh['world'] else 'drop', 'cost': None, 'forever': True,
                    'mobs': wh['mobs'], 'mob_count': wh['mob_count'], 'read': wh['read']})
    elif src.get('dropped_by'):
        out.append({'kind': 'drop', 'cost': None, 'forever': False,
                    'mobs': [{'npc': d['npc'], 'name': d['name'], 'zone': d.get('zone') or '',
                              'chance': d['chance'] / 100 if d.get('chance') is not None else None}
                             for d in src['dropped_by'][:5]], 'mob_count': len(src['dropped_by'])})
    if src.get('other_drops'):
        out.append({'kind': 'container', 'cost': None, 'names': [o['name'] for o in src['other_drops'][:4]],
                    'count': len(src['other_drops'])})
    for q in src.get('quests') or []:
        out.append({'kind': 'quest', 'cost': None, 'name': q['name'], 'level': q.get('level'),
                    'start': q.get('start'), 'zone': q.get('zone')})
    out.sort(key=lambda w: (w['cost'] is None, w['cost'] or 0))
    return out


def ahead_reason(product: int, phase: dict | None, next_items: dict[int, str]) -> str:
    """Why to get a recipe before the next phase, or ''."""
    why = []
    if product in next_items:
        why.append(f'in WoW Classic its product sold most with {next_items[product]}, the next phase (Classic history)')
    if phase and phase.get('phase') == 'rising':
        why.append(f"its product's sales are rising in Forever ({phase['now_sold']:,.0f} a day in the region)")
    return '; '.join(why)


def build(eng, opportunities: list, phases: dict, next_items: dict[int, str], pages: dict,
          include_unverified: bool = False) -> list[dict]:
    """Every recipe of the crafting professions you have to learn, with its ways, cost and worth."""
    best: dict[int, object] = {}
    rank = lambda o: (clean(o), o.doable, o.daily)
    for o in opportunities:
        sp = o.detail.get('recipe_spell') if o.kind == 'craft' else None
        if sp and (sp not in best or rank(o) > rank(best[sp])):
            best[sp] = o
    flips = {o.item_id: o for o in opportunities if o.kind == 'vendor_flip'}
    known, listed = eng.known_recipes()
    fr = getattr(eng.w, 'forever_recipes', None)
    npcs = (eng.q.npcs if eng.q else {}) or {}
    npc_name = lambda n: (npcs.get(n) or {}).get('name') or ((fr.npcs.get(n) or ('',))[0] if fr else '') or f'NPC {n}'
    zone_name = lambda z: eng.gd.zones.get(z, '') if z else ''
    rows = []
    for r in eng.gd.recipes:
        if r.profession not in CRAFTING or r.profession not in PROFESSIONS or not r.reagents:
            continue
        if getattr(r, 'tool_id', 0) or getattr(r, 'use_item', 0):
            continue                         # an item you use or a tool you hold: nothing to learn
        if fr and r.spell_id in fr.automatic:
            continue                         # learned with the profession
        verified = r.spell_id in eng.su.thresholds
        if not verified and not include_unverified:
            continue
        src = eng.recipe_sources(r)
        items = [i['item_id'] for i in src['items']]
        wh = forever_drops(pages, items, npc_name, zone_name)
        w = ways(src, wh)
        gold = [x for x in w if x['kind'] in GOLD_WAYS and x['cost'] is not None]
        cheapest = min(gold, key=lambda x: x['cost']) if gold else None
        vend = min((x['cost'] for x in w if x['kind'] == 'vendor'), default=None)
        ah = min((x['cost'] for x in w if x['kind'] == 'ah'), default=None)
        flip = next((flips[i] for i in items if i in flips), None)
        o = best.get(r.spell_id)
        pb = (o.detail.get('learn_payback') or {}) if o else {}
        ph = phases.get(r.product_id)
        product = eng.gd.items.get(r.product_id)
        rows.append({
            'spell': r.spell_id, 'recipe': r.name, 'item_id': r.product_id, 'name': eng.name(r.product_id),
            'quality': product.quality if product else 1, 'profession': r.profession,
            'skill': eng.required_skill(r)[0], 'skill_exact': eng.required_skill(r)[1],
            'level': (getattr(eng.su, 'level_required', None) or {}).get(r.spell_id) or None,
            'known': True if r.spell_id in known else (False if r.profession in listed else None),
            'recipe_items': [{'item_id': i['item_id'], 'name': i['name']} for i in src['items']],
            'tradeable': src.get('tradeable'), 'unverified': not verified, 'ways': w,
            'cheapest': {'kind': cheapest['kind'], 'cost': cheapest['cost']} if cheapest else None,
            'how': cheapest['kind'] if cheapest else (w[0]['kind'] if w else 'unknown'),
            'ah_vs_vendor': ah / vend if ah and vend else None,
            'flip': {'key': flip.key, 'daily': flip.daily, 'profit_unit': flip.profit_unit} if flip else None,
            'craft': {'key': o.key, 'title': o.title, 'daily': o.daily, 'profit_unit': o.profit_unit,
                      'doable': o.doable, 'needs': o.needs, 'clean': clean(o), 'crafts': pb.get('crafts'),
                      'pays_back_days': pb.get('pays_back_days'),
                      'flags': [f for f in o.flags if f in SHOWN_FLAGS]} if o else None,
            'phase': ph, 'ahead': ahead_reason(r.product_id, ph, next_items) if (gold or w) else ''})
    return rows


HOW = {'gold': lambda r: r['how'] in GOLD_WAYS, 'drop': lambda r: any(w['kind'] in ('drop', 'world_drop', 'container')
                                                                      for w in r['ways']),
       'quest': lambda r: any(w['kind'] == 'quest' for w in r['ways']),
       'currency': lambda r: any(w['kind'] == 'currency' for w in r['ways']), 'all': lambda r: True}
SORTS = {
    'worth': lambda r: (r['craft'] is None, not (r['craft'] or {}).get('clean'), -((r['craft'] or {}).get('daily') or 0),
                        (r['cheapest'] or {}).get('cost') or 0),
    'cheap': lambda r: (r['cheapest'] is None, (r['cheapest'] or {}).get('cost') or 0),
    'payback': lambda r: (((r['craft'] or {}).get('pays_back_days') is None), (r['craft'] or {}).get('pays_back_days') or 0),
    'skill': lambda r: (r['skill'] is None, r['skill'] or 0),
}


def page(rows: list[dict], profession: str = 'all', learn: str = 'unknown', how: str = 'all', ahead: bool = False,
         sort: str = 'worth', offset: int = 0, limit: int = 50) -> dict:
    """One page of the finder: a profession (or 'all'), recipes you don't know ('unknown': TSM doesn't list them, or
    no list) or 'all', how you'd get them, only ones worth getting ahead of the next phase; sorted."""
    keep = [r for r in rows if (profession == 'all' or r['profession'] == profession)
            and (learn != 'unknown' or r['known'] is not True) and HOW.get(how, HOW['all'])(r)
            and (not ahead or r['ahead'])]
    keep.sort(key=SORTS.get(sort, SORTS['worth']))
    for n, r in enumerate(keep):
        r['rank'] = n + 1
    return {'rows': keep[offset:offset + limit], 'total': len(keep), 'all': len(rows),
            'ahead': sum(1 for r in rows if r['ahead'] and (profession == 'all' or r['profession'] == profession)),
            'professions': sorted({r['profession'] for r in rows})}
