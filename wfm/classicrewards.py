"""WoW Classic's coins inside boxes and quest rewards (cMaNGOS classic-db 1.12): shown beside an item's value, never
counted (the user, 2026-12-11, checklist B4).

Wowhead Forever lists no coins inside a box, and quest rewards are not on the pages the app reads, so these come from
the WoW Classic database the app already downloads for its fishing tables: labelled "WoW Classic" wherever shown.
- coins: a box's coins (item_template minMoneyLoot / maxMoneyLoot): the Heavy Junkbox 3-6s, the fishing trunks 1-2s.
  Only 19 boxes have any.
- quests: what a quest pays (RewOrReqMoney when it pays, RewMoneyMaxLevel paid on top at the level cap, reward items,
  a choice of items), the items it asks for (ReqItemId / ReqItemCount) and the item that starts it (startquest).
  A quest pays once per character (unless it repeats: SpecialFlags 1), so a reward is never a value per kill or per
  item looted; the item's details show it. Only quests Forever's own quest list (QuestieDB) has are shown.

Cached in data/classicdb/rewards.json (built from the dump once, a few seconds).
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from . import classicdb
from .paths import DATA

CACHE = DATA / 'classicdb' / 'rewards.json'
VERSION = 1
REPEATABLE = 1          # quest_template SpecialFlags: the quest can be done again


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def build_from_lines(lines) -> dict:
    """{'coins': {item: [min, max] copper}, 'quests': {quest: {...}}, 'needs': {item: [quest, ...]},
    'starts': {item: quest}} from a dump's lines (CREATE TABLE gives the columns; INSERT rows come in that order)."""
    cols: dict[str, list[str]] = {}
    current = None
    coins, starts, quests, needs = {}, {}, {}, {}
    for line in lines:
        if line.startswith('CREATE TABLE `'):
            current = line.split('`')[1]
            cols[current] = []
            continue
        if current is not None:
            s = line.strip()
            if s.startswith('`'):
                cols[current].append(s.split('`')[1])
                continue
            if s.startswith(')'):
                current = None
                continue
        if not line.startswith('INSERT'):
            continue
        m = classicdb._INSERT.match(line)
        if not m or m.group(1) not in ('item_template', 'quest_template'):
            continue
        t = m.group(1)
        names = cols.get(t) or []
        for row in classicdb.parse_tuples(line, m.end()):
            r = dict(zip(names, row))
            if t == 'item_template':
                iid = _int(r.get('entry'))
                lo, hi = _int(r.get('minMoneyLoot')), _int(r.get('maxMoneyLoot'))
                if hi > 0:
                    coins[str(iid)] = [lo, hi]
                if _int(r.get('startquest')):
                    starts[str(iid)] = _int(r.get('startquest'))
            else:
                qid = _int(r.get('entry'))
                money = _int(r.get('RewOrReqMoney'))
                q = {'title': str(r.get('Title') or ''), 'level': _int(r.get('QuestLevel')),
                     'money': max(0, money), 'max_level_money': _int(r.get('RewMoneyMaxLevel')),
                     'items': [[_int(r.get(f'RewItemId{i}')), max(1, _int(r.get(f'RewItemCount{i}')))]
                               for i in range(1, 5) if _int(r.get(f'RewItemId{i}'))],
                     'choice': [[_int(r.get(f'RewChoiceItemId{i}')), max(1, _int(r.get(f'RewChoiceItemCount{i}')))]
                                for i in range(1, 7) if _int(r.get(f'RewChoiceItemId{i}'))],
                     'repeatable': bool(_int(r.get('SpecialFlags')) & REPEATABLE), 'needs': {}}
                for i in range(1, 5):
                    item = _int(r.get(f'ReqItemId{i}'))
                    if item:
                        q['needs'][str(item)] = max(1, _int(r.get(f'ReqItemCount{i}')))
                        needs.setdefault(str(item), []).append(qid)
                quests[str(qid)] = q
    wanted = {str(q) for qs in needs.values() for q in qs} | {str(q) for q in starts.values()}
    return {'coins': coins, 'quests': {k: v for k, v in quests.items() if k in wanted}, 'needs': needs,
            'starts': starts}


def build(dump: Path) -> dict:
    opener = gzip.open if str(dump).endswith('.gz') else open
    with opener(dump, 'rt', encoding='utf-8', errors='replace') as fh:
        return build_from_lines(fh)


def load_or_build(log=print) -> dict:
    """The cached table, rebuilt from the downloaded dump when missing or older than this code; {} without a dump."""
    dump = classicdb.latest_dump()
    if CACHE.exists():
        try:
            d = json.loads(CACHE.read_text(encoding='utf-8'))
            if d.get('version') == VERSION and (not dump or d.get('dump') == dump.name):
                return d['data']
        except (OSError, ValueError, KeyError):
            pass
    if not dump:
        return {}
    log(f'Reading WoW Classic box coins and quest rewards from {dump.name} (shown, never counted)')
    data = build(dump)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix('.part')
    tmp.write_text(json.dumps({'version': VERSION, 'dump': dump.name, 'data': data}), encoding='utf-8')
    tmp.replace(CACHE)
    return data


def coins(data: dict, iid: int) -> tuple[int, int] | None:
    """A box's coins in WoW Classic, (min, max) copper, or None."""
    c = ((data or {}).get('coins') or {}).get(str(iid))
    return (int(c[0]), int(c[1])) if c else None


def quests_for(data: dict, iid: int, forever_quests: dict | None, forever_starts: int | None = None) -> list[dict]:
    """The quests an item is for: ones that ask for it and the one it starts (Forever's QuestieDB first, then WoW
    Classic's), only quests Forever's quest list has, each with WoW Classic's rewards and how many of the item it asks
    for. [{'quest', 'name', 'needs', 'starts', 'money', 'max_level_money', 'items', 'choice', 'repeatable'}]."""
    data = data or {}
    known = forever_quests or {}
    ids = list(data.get('needs', {}).get(str(iid)) or [])
    start = forever_starts or (data.get('starts') or {}).get(str(iid))
    if start and start not in ids:
        ids.append(start)
    out = []
    for qid in ids:
        q = (data.get('quests') or {}).get(str(qid))
        fq = known.get(int(qid))
        if not q or fq is None:
            continue
        out.append({'quest': int(qid), 'name': (fq or {}).get('name') or q['title'],
                    'needs': int((q.get('needs') or {}).get(str(iid), 0)), 'starts': qid == start,
                    'money': q['money'], 'max_level_money': q['max_level_money'], 'items': q['items'],
                    'choice': q['choice'], 'repeatable': q['repeatable']})
    return out
