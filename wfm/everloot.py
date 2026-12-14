"""Everloot (everloot.app): WoW: Forever drop rates from players' uploads, a second source to check ours against.

Data from Everloot (https://everloot.app), CC BY-SA 4.0. Saved as data/everloot/drops_*.json, the pages of its
public API `/api/rollups/drops` (download approved by the user, 2026-11-15; data/ is never committed): by hand on
2026-11-15, since 2026-12-14 with `python -m wfm.everloot --update` (fetch below; the user's own key from Settings). In a rate, `kills` counts loot windows of that mob or object (not kills) and `drops` the windows that
had the item, so rate = drops / kills, the same measure as a Wowhead row's count / outof.

Each rate is compared with the Wowhead Forever counts read by hand for the same mob or object and item (Data health),
and the two are said to disagree only when both samples are big enough for the gap to mean something. Since
2026-11-15 (the user's checklist C8) a rate from 30+ loot windows fills a gap where Wowhead has none (fill_mob_gaps),
labelled, never in Top picks.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .paths import DATA

DIR = DATA / 'everloot'
CREDIT = 'Data from Everloot (https://everloot.app), CC BY-SA 4.0.'
MIN_LOOTS = 30        # each side needs this many loots for a comparison to count
GAP_Z = 3.0           # a gap at least this many standard errors wide ...
GAP_RATIO = 1.5       # ... with one rate at least 1.5 times the other: the two sources disagree
# Wowhead tabs that hold a mob's or object's loot for an item, in the order a comparison prefers them
NPC_TABS = ('dropped-by', 'pick-pocketed-from', 'skinned-from')
OBJECT_TABS = ('contained-in-object', 'mined-from-object', 'gathered-from-object')


def files(dirpath: Path | None = None) -> list[Path]:
    return sorted((dirpath or DIR).glob('drops_*.json'))


REFRESH_HOURS = 24        # the app refreshes Everloot's drop rates at most once a day (App.refresh_everloot)


def age_hours(dirpath: Path | None = None, now: float | None = None) -> float | None:
    """Hours since the newest drop-rate file was saved; None when there is none."""
    import time
    fs = files(dirpath)
    if not fs:
        return None
    return ((now if now is not None else time.time()) - max(f.stat().st_mtime for f in fs)) / 3600


API = 'https://everloot.app/api/rollups/drops'
USER_AGENT = 'WoWForeverMoney/0.1 (personal gold tool)'     # the generic one (CLAUDE.md, privacy)
PAGE_WITH_KEY, PAGE_WITHOUT = 5000, 500                    # rows a page Everloot allows (its /docs/api/keys)


class FetchStopped(Exception):
    """The refresh stopped before the last page (a limit, an error): the files from before are kept."""


def fetch(key: str = '', dirpath: Path | None = None, opener=None, log=print) -> dict:
    """Refresh Everloot's drop rates (2026-12-14, the user: "I'll get a key first"): every page of /api/rollups/drops,
    following each page's `next`, saved as drops_1.json, drops_2.json, ... in a new folder that replaces the old
    files only once the last page is in, so a refresh that stops halfway (a 429 from the rate limit, a network error)
    keeps what was there. With the user's own key (Settings, everloot_key; sent as "Authorization: Bearer", never
    logged): 5,000 rows a page, 2,000 requests an hour (without one 500 rows and 30 requests an hour; Everloot's
    terms ask for a key to copy its data in bulk, so the app's refreshes always use one).
    Returns {'pages', 'rates', 'total', 'as_of'}. opener: urllib.request.urlopen, replaceable in tests."""
    import shutil
    import urllib.error
    import urllib.request
    opener = opener or urllib.request.urlopen
    dirpath = dirpath or DIR
    tmp = dirpath.parent / (dirpath.name + '.new')
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    url = f"{API}?limit={PAGE_WITH_KEY if key else PAGE_WITHOUT}&offset=0"
    pages, rates, total, as_of = 0, 0, 0, ''
    try:
        while url:
            if not url.startswith(API + '?'):
                raise FetchStopped(f'page {pages + 1}: its next link leaves Everloot\'s drop rates ({url[:80]})')
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json',
                                                       **({'Authorization': f'Bearer {key}'} if key else {})})
            try:
                with opener(req, timeout=60) as r:
                    body = r.read()
            except urllib.error.HTTPError as e:
                wait = e.headers.get('Retry-After') if e.headers else None
                raise FetchStopped(f'page {pages + 1}: Everloot answered {e.code}'
                                   + (f', try again in {wait} s' if wait else '')
                                   + (' (the rate limit: a key raises it)' if e.code == 429 and not key else '')) from None
            except OSError as e:
                raise FetchStopped(f'page {pages + 1}: {e}') from None
            try:
                d = json.loads(body.decode('utf-8'))
            except ValueError:
                raise FetchStopped(f'page {pages + 1}: not JSON') from None
            if not isinstance(d, dict) or not isinstance(d.get('rates'), list):
                raise FetchStopped(f'page {pages + 1}: no rates in the answer')
            pages += 1
            (tmp / f'drops_{pages}.json').write_bytes(body)
            rates += len(d['rates'])
            total = max(total, _int(d.get('totalRates', d.get('total'))) or 0)   # rates only: not the measured zeros
            as_of = max(as_of, str(d.get('dataAsOf') or ''))
            log(f'Everloot: page {pages}, {rates:,} of {total:,} rates')
            url = d.get('next') if d['rates'] else None
            if pages > 1000:
                raise FetchStopped('more than 1,000 pages: stopped')
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    dirpath.mkdir(parents=True, exist_ok=True)
    for f in files(dirpath):                     # every page is in: the new set replaces the old one
        f.unlink()
    for f in sorted(tmp.glob('drops_*.json')):
        f.replace(dirpath / f.name)
    shutil.rmtree(tmp, ignore_errors=True)
    return {'pages': pages, 'rates': rates, 'total': total, 'as_of': as_of[:10]}


def _int(v) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def load(dirpath: Path | None = None) -> dict:
    """{'rates': {(kind, source id, item id): {looted, count, reporters, name}}, 'as_of', 'total', 'files', 'bad'}.

    kind is 'npc' or 'object'. A row missing a field or with odd numbers is skipped (counted in 'bad')."""
    rates, as_of, total, bad, used = {}, '', 0, 0, []
    for f in files(dirpath):
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not isinstance(d.get('rates'), list):
            continue
        used.append(f.name)
        as_of = max(as_of, str(d.get('dataAsOf') or ''))
        total = max(total, _int(d.get('total')) or 0)
        for r in d['rates']:
            if not isinstance(r, dict):
                bad += 1
                continue
            kind = 'npc' if 'sourceNpcId' in r else 'object' if 'sourceObjectId' in r else None
            src = _int(r.get('sourceNpcId' if kind == 'npc' else 'sourceObjectId')) if kind else None
            item, looted, count = _int(r.get('itemId')), _int(r.get('kills')), _int(r.get('drops'))
            if not kind or not src or not item or not looted or count is None or count > looted:
                bad += 1
                continue
            rates[(kind, src, item)] = {'looted': looted, 'count': count, 'reporters': _int(r.get('reporters')) or 0,
                                        'name': str(r.get('sourceName') or '')[:80]}
    return {'rates': rates, 'as_of': as_of[:10], 'total': total, 'files': used, 'bad': bad}


def wowhead_counts(pages: dict) -> dict[tuple, dict]:
    """(kind, source id, item id) -> {count, outof, tab, read} from the Wowhead Forever pages read by hand: item pages'
    mob and object tabs, and mobs' and objects' own pages. Where two tabs give the same pair, the preferred tab wins
    (dropped-by before skinned-from: Everloot does not say which kind of loot a window was)."""
    out: dict[tuple, dict] = {}

    def put(key, r, tab, read, rank):
        cur = out.get(key)
        if cur is None or rank < cur['rank']:
            out[key] = {'count': int(r['count']), 'outof': int(r['outof']), 'tab': tab, 'read': read, 'rank': rank}

    for iid, page in ((pages or {}).get('items') or {}).items():
        for tid, tab in (page.get('tabs') or {}).items():
            kind = tab.get('kind')
            order = NPC_TABS if kind == 'npc' else OBJECT_TABS if kind == 'object' else ()
            if tid not in order:
                continue
            for r in tab.get('rows') or []:
                if r.get('outof'):
                    put((kind, int(r['id']), int(iid)), r, tid, page.get('read', ''), order.index(tid))
    for section, kind in (('npcs', 'npc'), ('objects', 'object')):
        for sid, page in ((pages or {}).get(section) or {}).items():
            for tid, tab in (page.get('tabs') or {}).items():
                if tab.get('kind') != 'item':
                    continue
                for r in tab.get('rows') or []:
                    if r.get('outof'):
                        put((kind, int(sid), int(r['id'])), r, f'{section[:-1]} page: {tid}', page.get('read', ''), -1)
    return out


def z_score(c1: int, n1: int, c2: int, n2: int) -> float:
    """How many standard errors apart two rates are (two-proportion test, pooled)."""
    if not n1 or not n2:
        return 0.0
    p = (c1 + c2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return abs(c1 / n1 - c2 / n2) / se if se > 0 else 0.0


def judge(ev: dict, wh: dict) -> str:
    """'small' (a side has under MIN_LOOTS loots), 'gap' (far apart and clearly so) or 'agree'."""
    if ev['looted'] < MIN_LOOTS or wh['outof'] < MIN_LOOTS:
        return 'small'
    a, b = ev['count'] / ev['looted'], wh['count'] / wh['outof']
    hi, lo = max(a, b), min(a, b)
    far = lo == 0 or hi / lo >= GAP_RATIO
    return 'gap' if far and z_score(ev['count'], ev['looted'], wh['count'], wh['outof']) >= GAP_Z else 'agree'


def compare(ev: dict, pages: dict) -> dict:
    """Every pair (mob or object, item) in both sources, judged; plus counts for the Data health entry."""
    wh = wowhead_counts(pages)
    pairs = []
    for key, e in (ev.get('rates') or {}).items():
        w = wh.get(key)
        if not w:
            continue
        pairs.append({'kind': key[0], 'source': key[1], 'item': key[2], 'everloot': e, 'wowhead': w,
                      'everloot_rate': e['count'] / e['looted'], 'wowhead_rate': w['count'] / w['outof'],
                      'z': round(z_score(e['count'], e['looted'], w['count'], w['outof']), 1),
                      'verdict': judge(e, w)})
    pairs.sort(key=lambda p: (p['verdict'] != 'gap', -p['z']))
    n = {v: sum(1 for p in pairs if p['verdict'] == v) for v in ('agree', 'gap', 'small')}
    return {'pairs': pairs, 'counts': n, 'everloot_rates': len(ev.get('rates') or {}), 'wowhead_pairs': len(wh),
            'as_of': ev.get('as_of', ''), 'files': ev.get('files') or []}


FILL_MIN = 30       # an Everloot rate fills a gap only from this many loot windows (smaller samples lean high)


def fill_mob_gaps(mobs: dict, ev: dict, min_loots: int = FILL_MIN) -> set[int]:
    """Add Everloot's mob drop rates where the Wowhead Forever pages read have none for that mob and item (the user's
    decision of 2026-11-15, checklist C8). Only rates from min_loots+ loot windows; one item per drop (Everloot gives no
    stack sizes). Each mob keeps the items it got this way in 'everloot_items'. Returns the mobs touched.

    A mob only Everloot knows gets an entry of its own (levels and zone come from QuestieDB in the engine)."""
    touched = set()
    for (kind, npc, item), e in (ev.get('rates') or {}).items():
        if kind != 'npc' or e['looted'] < min_loots or not e['count']:
            continue
        m = mobs.get(npc)
        if m is None:
            m = mobs[npc] = {'id': npc, 'name': e.get('name') or '', 'min_level': None, 'max_level': None, 'zones': [],
                             'classification': None, 'looted': 0, 'items': {}, 'counts': {}, 'read': '',
                             'complete': False, 'small_sample': True}
        if item in m['items']:
            continue                      # Wowhead Forever has it: Wowhead wins
        m['items'][item] = e['count'] / e['looted']
        m['counts'][item] = (e['count'], e['looted'])
        m.setdefault('everloot_items', set()).add(item)
        m['looted'] = max(m['looted'], e['looted']) if not m.get('read') else m['looted']
        if not m.get('read'):
            m['small_sample'] = m['looted'] < 50
        touched.add(npc)
    return touched


def describe(p: dict, name) -> str:
    """One pair in a sentence. name(kind, id) -> a mob's, object's or item's name."""
    src = name(p['kind'], p['source'])
    return (f"{name('item', p['item'])} from {src}: Wowhead Forever {p['wowhead_rate']:.1%} of {p['wowhead']['outof']:,} "
            f"loots ({p['wowhead']['tab']}), Everloot {p['everloot_rate']:.1%} of {p['everloot']['looted']:,} loot "
            f"windows ({p['everloot']['reporters']} players)"
            + (f": {p['z']} standard errors apart" if p['verdict'] == 'gap' else ''))


def main(argv=None) -> None:
    """python -m wfm.everloot --update: refresh Everloot's drop rates with the key in Settings (or without one)."""
    import argparse
    ap = argparse.ArgumentParser(description="Refresh Everloot's WoW: Forever drop rates into data/everloot/.")
    ap.add_argument('--update', action='store_true', help='download every page of /api/rollups/drops again')
    a = ap.parse_args(argv)
    if not a.update:
        ap.print_help()
        return
    from .settings import Settings
    key = str(Settings().snapshot().get('everloot_key') or '').strip()
    if not key:
        print("No Everloot key in Settings. Everloot's terms ask for a free key to copy its data in bulk: make one on "
              "everloot.app (sign in, then API keys) and paste it into Settings, \"Everloot key\".")
        raise SystemExit(1)
    print('With your Everloot key from Settings.')
    try:
        r = fetch(key)
    except FetchStopped as e:
        print(f'Stopped: {e}. The files from before are kept.')
        raise SystemExit(1)
    print(f"Saved {r['pages']} page(s), {r['rates']:,} rates (Everloot counts {r['total']:,}), data as of {r['as_of']}, "
          f"in {DIR}. {CREDIT}")


if __name__ == '__main__':
    main()
