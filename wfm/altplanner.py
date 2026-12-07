"""Alt planner (strategy item 7): which primary professions another character should take to add to what your
characters already make, and the gold a week that adds.

Your characters on one faction can mail each other, and they sell into one market: the app's market share (Settings)
is yours, not each character's. So what a profession adds depends on who already has it:
  - new crafts: a crafting profession none of your characters has. Its three best crafts that sell at full skill, the
    Professions tab's numbers ("At full skill"), a day x 7.
  - a second cooldown: a crafting profession one of them has. Its ordinary crafts add nothing (the market they sell
    into is already yours), but a cooldown belongs to the character: a craft with a cooldown of a day or more
    (Transmute: Arcanite, Mooncloth, the Salt Shaker) can be made again on the second character, as far as the market
    takes more. A shorter cooldown (an hour) is paced by your own time, not the cooldown: a second character adds nothing.
  - gathering: a gathering profession none of them has. The best spot backed by Forever data (the Gathering tab's gold an
    hour) x the hours a week you farm on that character, at most 7: the gold an hour assumes about an hour a day, and the
    market only takes so much. A spot that rests on WoW Classic yields is shown, labelled, and never counted.
    A gathering profession one of them has already adds nothing new: farm it there.
Two gathering professions on one character count once, the better one: you farm one route at a time.
The cost: the levelling planner's net cost from the character's skill (1 for a new alt) to the skill the counted crafts
need (its cumulative cost on the path to 300), with what the character (or your characters at full skill) gathers counted
at what it sells for, and no disenchanting (an estimate table for most items); plus the tools those crafts need where they have a
price. Gathering professions level as you gather: no gold.
"""
from __future__ import annotations

from itertools import combinations

from . import advisor
from .pricing import fmt_money

PRIMARY = advisor.PRIMARY
GATHERING = tuple(advisor.GATHERING)
DAILY_COOLDOWN_HOURS = 20          # a cooldown of about a day or more: a second character makes it again
MAX_HOURS = 7.0                    # farming hours a week counted per character (about an hour a day)
# rows the planner never counts: a WoW Classic table, TSM's disenchant estimate, or Forever disenchant counts from a
# small sample (2026-12-07)
CLASSIC_ROWS = {'classic_disenchant', 'tsm_disenchant', 'classic_unconfirmed', 'classic_yields', 'disenchant_small_sample'}
TOP_PAIRS = 8
TOP_SLOT = 3


def usable(opps: list) -> list:
    """Rows the planner may count: never one resting on a WoW Classic table (craft and disenchant, Classic yields)."""
    return [o for o in opps if not (CLASSIC_ROWS & set(o.flags)) or o.kind in ('herb_spot', 'mine_spot', 'skin_spot')]


def gold(copper: float) -> str:
    """Money in a sentence: gold and silver from 1g up (as the page's tables), else silver and copper."""
    c = int(round(copper))
    return f"{'-' if c < 0 else ''}{abs(c) // 10000}g {abs(c) // 100 % 100}s" if abs(c) >= 10000 else fmt_money(c)


def _craft_ref(o, daily: int, extra: dict | None = None, paced: bool = False) -> dict:
    """A craft as the page shows it; every_hours only where the cooldown sets the pace (not the market)."""
    d = o.detail or {}
    out = {'title': o.title, 'key': o.key, 'item_id': getattr(o, 'item_id', None), 'daily': int(daily),
           'every_hours': d.get('cooldown_hours') if d.get('cooldown_hours') and (paced or d.get('cooldown_limits'))
           else None,
           'skill': int(d.get('skill_required') or 0)}
    out.update(extra or {})
    return out


def _tools(rows: list) -> list[dict]:
    """The tools the crafts need in the bags (a Philosopher's Stone, the Salt Shaker), once each."""
    seen, out = set(), []
    for o in rows:
        d = o.detail or {}
        found = [dict(t) for t in d.get('tools') or []]
        if d.get('tool'):
            found.append({'name': d['tool']['name'], 'item_id': d['tool']['item_id'], 'cost': d['tool'].get('cost')})
        for t in found:
            k = t.get('item_id') or t.get('name')
            if k not in seen:
                seen.add(k)
                out.append({'name': t.get('name'), 'item_id': t.get('item_id'), 'cost': t.get('cost')})
    return out


def new_crafts(prof: str, opps: list, by_key: dict) -> dict:
    """A crafting profession none of your characters has: the Professions tab's three best crafts at full skill."""
    c = advisor.crafting(prof, opps)
    rows = [by_key[x['key']] for x in c['full'] if x['key'] in by_key]
    crafts = [_craft_ref(o, x['daily']) for x, o in zip(c['full'], rows)]
    return {'daily': int(c['full_daily']), 'crafts': crafts, 'rows': rows,
            'skill': max((x['skill'] for x in crafts), default=0), 'tools': _tools(rows)}


def second_cooldowns(prof: str, opps: list) -> dict:
    """What a second character with a profession you already have adds: its crafts with a cooldown of a day or more,
    as far as the market takes more than the first character makes. The first is taken to use each cooldown on its best
    craft (one per shared cooldown, as on the Professions tab)."""
    rows = [o for o in opps if o.kind == 'craft' and o.profession == prof and (o.detail or {}).get('cooldown_hours')
            and not (advisor.BAD - {'cant_afford'}) & set(o.flags)]
    group = lambda o: o.detail.get('cooldown_group') or o.key
    first: dict = {}
    for o in sorted(rows, key=lambda o: -(o.detail.get('daily_if_affordable', o.daily) or 0)):
        first.setdefault(group(o), o)
    best: dict = {}
    for o in rows:
        d = o.detail
        hours = float(d['cooldown_hours'])
        if hours < DAILY_COOLDOWN_HOURS or o.profit_unit <= 0:
            continue
        pace = 24.0 / hours                                  # crafts a day the cooldown allows one character
        market = float(d.get('market_crafts_day', pace))     # crafts a day the market takes at your share
        taken = min(pace, market) if first.get(group(o)) is o else 0.0
        extra = min(pace, max(0.0, market - taken))
        daily = int(extra * o.profit_unit)
        if daily > 0 and daily > best.get(group(o), (0, None))[0]:
            best[group(o)] = (daily, o, extra)
    picks = sorted(best.values(), key=lambda x: -x[0])
    crafts = [_craft_ref(o, daily, {'crafts_day': round(extra, 2), 'again': first.get(group(o)) is o}, paced=True)
              for daily, o, extra in picks]
    rows = [o for _, o, _ in picks]
    return {'daily': sum(x['daily'] for x in crafts), 'crafts': crafts, 'rows': rows,
            'skill': max((x['skill'] for x in crafts), default=0), 'tools': _tools(rows)}


class Planner:
    """Works out each profession's part for a character, given who else on your account has it.

    chars: [{'name', 'level', 'professions': {primary: skill}, 'caps': {primary: max}, 'me': bool}]
    levelling(prof, skill, gathers, caps, known) -> the levelling planner's result from that skill to 300 (cached by the
    caller); tool_cost(item_id) -> copper or None; gathered: item -> the gathering professions that give it (Forever data,
    mob materials left out); known: character name -> recipe spells it knows (TSM)."""

    def __init__(self, chars: list[dict], opps: list, hours: float, levelling, tool_cost=None,
                 gathered: dict | None = None, known: dict | None = None):
        self.chars = chars
        self.opps = usable(opps)
        self.by_key = {o.key: o for o in self.opps}
        self.hours = max(0.0, min(float(hours), MAX_HOURS))
        self.levelling = levelling
        self.tool_cost = tool_cost or (lambda iid: None)
        self.gathered = gathered or {}
        self.known = known or {}
        self._new, self._second, self._gather = {}, {}, {}
        # gathering your characters have at full skill: they can mail what they gather to any of them
        self.mailed = {p for c in chars for p, s in c['professions'].items() if p in GATHERING and s >= 300}

    # ---------- what a profession is worth ----------
    def new(self, prof):
        if prof not in self._new:
            self._new[prof] = new_crafts(prof, self.opps, self.by_key)
        return self._new[prof]

    def second(self, prof):
        if prof not in self._second:
            self._second[prof] = second_cooldowns(prof, self.opps)
        return self._second[prof]

    def spot(self, prof):
        if prof not in self._gather:
            self._gather[prof] = advisor.gathering(prof, self.opps, False)
        return self._gather[prof]

    def holders(self, prof: str, exclude: str | None = None) -> list[dict]:
        """Your characters with a profession, the one that counts first: the highest skill, you before an alt."""
        out = [{'name': c['name'], 'skill': c['professions'][prof], 'me': c.get('me', False)}
               for c in self.chars if prof in c['professions'] and c['name'] != exclude]
        return sorted(out, key=lambda h: (-h['skill'], not h['me'], h['name']))

    def _cost(self, prof: str, skill: int, need: int, gathers: set, caps: dict, known: set) -> dict:
        """The levelling planner's cost from a skill to the skill needed (its cumulative cost on the path to 300)."""
        if prof == 'Enchanting':
            return {'planned': False, 'total': None, 'note': 'Enchantments make no item, so there is no levelling path '
                                                             'for Enchanting'}
        if need <= skill:
            return {'planned': True, 'total': 0, 'reached': skill, 'stuck_at': None, 'to_find': 0}
        lev = self.levelling(prof, max(1, skill), frozenset(gathers), tuple(sorted((caps or {}).items())),
                             frozenset(known or ()))
        at = next((st['cumulative'] for st in lev.get('steps') or [] if st['to'] >= need), None)
        return {'planned': True, 'total': at, 'reached': lev.get('reached'), 'stuck_at': lev.get('stuck_at'),
                'to_find': len(lev.get('to_find') or []), 'own': lev.get('own_materials') or []}

    def part(self, prof: str, char: dict, others: list[dict], gathers: set, mine: bool = False) -> dict:
        """One profession on one character: what it adds to your account a week, and what getting there costs.
        others: your other characters with it that count before this one; mine: the character has it already."""
        skill = int(char['professions'].get(prof) or 1)
        holder = others[0] if others else None
        p = {'profession': prof, 'kind': 'gathering' if prof in GATHERING else 'crafting', 'skill': skill,
             'holder': holder, 'weekly': 0, 'cost': 0, 'tools': [], 'crafts': [], 'spot': None}
        if prof in GATHERING:
            g = self.spot(prof)
            if holder:
                p.update(role='elsewhere', note=f"{holder['name']} already has {prof} ({holder['skill']}): farm it "
                                                f"there; a second gatherer adds nothing new")
            elif g['full']:
                p.update(role='gather', spot=g['full'], gph=g['full']['gph'],
                         weekly=int(g['full']['gph'] * self.hours))
                p['note'] = f"its best spot backed by Forever data, x {self.hours:g} hours of farming a week"
                cf = g['classic_full']
                if cf and cf['gph'] > g['full']['gph']:
                    # Forever data may so far back only a low spot (2026-12-07: Mining's amber in Teldrassil, 1g 15s an
                    # hour, against 58g by Classic yields in Mount Hyjal): shown, labelled, never counted
                    p.update(classic_spot=cf, classic_weekly=int(cf['gph'] * self.hours))
                    p['note'] += '; a spot by WoW Classic yields earns more (shown, never counted)'
            elif g['classic_full']:
                p.update(role='classic', spot=g['classic_full'], gph=g['classic_full']['gph'],
                         classic_weekly=int(g['classic_full']['gph'] * self.hours))
                p['note'] = 'only WoW Classic yields so far: not confirmed for Forever, so not counted'
            else:
                p.update(role='nothing', note='no gathering spot with enough data yet')
            p['levelling'] = {'planned': True, 'total': 0, 'gathering': True}
            return p
        v = self.second(prof) if holder else self.new(prof)
        p.update(role='second' if holder else 'new', daily=v['daily'], weekly=int(v['daily'] * 7),
                 crafts=v['crafts'], skill_needed=v['skill'])
        if holder:
            p['note'] = (f"{holder['name']} already has {prof} ({holder['skill']}"
                         + (', level it there first' if holder['skill'] < 300 else '') + "): its crafts sell into "
                         "the same market, so a second one adds only "
                         + ('its cooldowns of a day or more' if v['crafts'] else 'its cooldowns of a day or more, and '
                                                                                'none of those pays now'))
        elif not v['crafts']:
            p['note'] = 'none of its crafts sells at a profit now'
        else:
            p['note'] = ('the first of your characters with it: its three best crafts at full skill' if mine else
                         'none of your characters has it: its three best crafts at full skill')
        if not v['crafts']:
            p['levelling'] = {'planned': True, 'total': 0}
            return p
        known = self.known.get(char['name'], set())
        p['levelling'] = self._cost(prof, skill, v['skill'], gathers, char.get('caps') or {}, known)
        p['tools'] = [dict(t, cost=t.get('cost') if t.get('cost') is not None else self.tool_cost(t.get('item_id')))
                      for t in v['tools'] if not char.get('me') or not self._owned(t)]
        p['cost'] = int((p['levelling'].get('total') or 0) + sum(t['cost'] or 0 for t in p['tools']))
        return p

    def _owned(self, tool: dict) -> bool:
        """A tool the character you play has (only known for that character: the bags of the others aren't read)."""
        rows = [o for o in self.opps if o.kind == 'craft']
        for o in rows:
            d = o.detail or {}
            if d.get('tool') and d['tool'].get('item_id') == tool.get('item_id') and d['tool'].get('owned'):
                return True
            if any(t.get('item_id') == tool.get('item_id') and t.get('have') for t in d.get('tools') or []):
                return True
        return False

    def gathers_for(self, profs) -> set:
        return {p for p in profs if p in GATHERING} | self.mailed

    # ---------- a set of professions on one character ----------
    def option(self, char: dict, profs: list[str]) -> dict:
        gathers = self.gathers_for(list(profs) + list(char['professions']))
        parts = [self.part(p, char, self.holders(p, exclude=char['name']), gathers) for p in profs]
        farmed = [x for x in parts if x['role'] == 'gather']
        if len(farmed) > 1:                       # one route at a time: the better one counts
            keep = max(farmed, key=lambda x: x['weekly'])
            for x in farmed:
                if x is not keep:
                    x['counted_weekly'], x['weekly'] = x['weekly'], 0
                    x['note'] += '; not added: you farm one route at a time, so the better gathering counts'
        weekly = sum(x['weekly'] for x in parts)
        cost = sum(x['cost'] for x in parts)
        out = {'professions': list(profs), 'parts': parts, 'weekly': weekly, 'cost': cost,
               'payback_weeks': round(cost / weekly, 1) if weekly > 0 and cost > 0 else (0 if weekly > 0 else None),
               'feeds': self.feeds(char, profs, parts)}
        out['summary'] = summary(out)
        return out

    def feeds(self, char: dict, profs, parts) -> list[dict]:
        """Which crafts what this character gathers goes into: the crafts its own crafting profession counts and the
        best crafts of your characters' crafting professions (they can mail each other). Said, not added: a material
        you gather counts at what it sells for in the gold an hour, and the craft at its profit after buying it, so the
        two add up without counting it twice."""
        mine = {p for p in list(profs) + list(char['professions']) if p in GATHERING}
        if not mine:
            return []
        rows: list = []
        for x in parts:
            rows += [self.by_key[c['key']] for c in x['crafts'] if c['key'] in self.by_key]
        for prof in PRIMARY:                     # your characters' crafting professions, this one's too
            if prof not in GATHERING and (self.holders(prof) or prof in char['professions']):
                rows += self.new(prof)['rows']
        out, seen = [], set()
        for o in rows:
            if o.key in seen:
                continue
            seen.add(o.key)
            for m in (o.detail or {}).get('mats') or []:
                by = self.gathered.get(m['item_id'], set()) & mine
                if by:
                    held = (o.detail or {}).get('limited_by_mat') == m['name']
                    out.append({'gathering': sorted(by)[0], 'profession': o.profession, 'craft': o.title,
                                'key': o.key, 'material': m['name'], 'item_id': m['item_id'], 'held_back': held})
        return out[:6]

    # ---------- the views ----------
    def characters(self) -> list[dict]:
        rows = []
        for c in self.chars:
            profs = [p for p in PRIMARY if p in c['professions']]
            gathers = self.gathers_for(profs)
            parts = []
            for p in profs:
                order = self.holders(p)
                ahead = order[:next(i for i, h in enumerate(order) if h['name'] == c['name'])]
                parts.append(self.part(p, c, ahead, gathers, mine=True))
            free = 2 - len(profs)
            row = {'name': c['name'], 'level': c.get('level'), 'me': c.get('me', False), 'parts': parts,
                   'free': free, 'weekly': sum(x['weekly'] for x in parts),
                   'cost': sum(x['cost'] for x in parts)}
            if free == 1:
                row['suggest'] = ranked([self.option(c, [q]) for q in PRIMARY if q not in c['professions']])[:TOP_SLOT]
            elif free >= 2:
                row['suggest'] = ranked([self.option(c, list(pair)) for pair in combinations(PRIMARY, 2)])[:TOP_SLOT]
            rows.append(row)
        return rows

    def new_alt(self) -> list[dict]:
        alt = {'name': '', 'level': None, 'professions': {}, 'caps': {}, 'me': False}
        return ranked([self.option(alt, list(pair)) for pair in combinations(PRIMARY, 2)])[:TOP_PAIRS]


def ranked(options: list[dict]) -> list[dict]:
    """Most gold a week first; then the cheaper one. An option where a profession adds nothing (Tailoring with a second
    Skinning you'd never farm) is left out while there are options where each one adds something: it only repeats the
    better profession's line."""
    order = sorted(options, key=lambda o: (-o['weekly'], o['cost'], o['professions']))
    every = [o for o in order if o['parts'] and all(x['weekly'] > 0 for x in o['parts'])]
    return every or [o for o in order if o['weekly'] > 0] or order


ROLE_TEXT = {'new': 'its crafts', 'second': 'a second cooldown', 'gather': 'gathering', 'elsewhere': 'already gathered',
             'classic': 'Classic yields only', 'nothing': 'no data'}


def summary(o: dict) -> str:
    """One plain sentence: what the professions add a week, and from what."""
    bits = []
    for x in o['parts']:
        if x['weekly'] > 0:
            what = {'new': 'new crafts', 'second': 'a second cooldown', 'gather': 'gathering'}[x['role']]
            bits.append(f"{x['profession']} {gold(x['weekly'])} ({what})")
    if not bits:
        return 'Adds nothing your characters cannot already make or gather, at today\'s prices.'
    s = f"Adds about {gold(o['weekly'])} a week: " + ', '.join(bits) + '.'
    if o['cost'] > 0:
        weeks = o['payback_weeks']
        s += f" Getting there costs about {gold(o['cost'])}, back in " + (
            'under a week.' if weeks < 1 else f"about {weeks:g} weeks.")
    elif any(x['kind'] == 'crafting' and x['weekly'] > 0 for x in o['parts']) and o['cost'] < 0:
        s += f" Levelling earns about {gold(-o['cost'])} on the way."
    return s


def roster(profile_chars: dict, me: str, my_profs: dict | None = None) -> list[dict]:
    """Your characters on the faction of the one the app plans for (they can mail each other), with their primary
    professions. The one you play takes its professions from the effective settings (your manual entries count)."""
    faction = (profile_chars.get(me) or {}).get('faction')
    out = []
    for n, c in profile_chars.items():
        if faction and c.get('faction') and c.get('faction') != faction:
            continue
        profs = {p: int(v.get('rank') or 0) for p, v in (c.get('professions') or {}).items() if p in PRIMARY}
        caps = {p: int(v.get('max') or 0) for p, v in (c.get('professions') or {}).items()
                if p in PRIMARY and v.get('max')}
        if n == me and my_profs is not None:
            profs = {p: int(s) for p, s in my_profs.items() if p in PRIMARY}
        out.append({'name': n, 'level': c.get('level'), 'professions': profs, 'caps': caps, 'me': n == me})
    if me and not any(c['me'] for c in out):
        out.append({'name': me, 'level': None, 'professions': {p: int(s) for p, s in (my_profs or {}).items()
                                                                 if p in PRIMARY}, 'caps': {}, 'me': True})
    return sorted(out, key=lambda c: (not c['me'], -int(c.get('level') or 0), c['name']))


def build(chars: list[dict], opps: list, hours: float, levelling, tool_cost=None, gathered=None, known=None) -> dict:
    pl = Planner(chars, opps, hours, levelling, tool_cost, gathered, known)
    have = {p: pl.holders(p)[0] for p in PRIMARY if pl.holders(p)}
    # gathering whose best spot rests on WoW Classic yields: none backed by Forever data, or only a lower one
    classic = [{'profession': p, **pl.spot(p)['classic_full'],
                'forever': ({k: pl.spot(p)['full'][k] for k in ('title', 'gph')} if pl.spot(p)['full'] else None)}
               for p in GATHERING if pl.spot(p)['classic_full']
               and (not pl.spot(p)['full'] or pl.spot(p)['classic_full']['gph'] > pl.spot(p)['full']['gph'])]
    return {'characters': pl.characters(), 'new_alt': pl.new_alt(), 'hours': pl.hours, 'max_hours': MAX_HOURS,
            'classic_spots': classic,
            'covered': [{'profession': p, **h} for p, h in have.items()],
            'missing': [p for p in PRIMARY if p not in have],
            'daily_cooldown_hours': DAILY_COOLDOWN_HOURS}
