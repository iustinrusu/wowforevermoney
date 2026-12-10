"""What a Wowhead reading session changed: the engine run with the pages file from before the import and with the
current one, on the same prices and the same code (one World, only the pages swapped), so a TSM sync between two
runs can't mix in. Prints coverage before -> after, the mob row counts, and the rows that changed most; with --detail,
what those rows rest on (drops, counts, value each).

    copy data/wowhead_forever_items.json somewhere first, import, then:
    python tools/compare_pages.py <the copy> [--top 45] [--detail mob:11882 object:176582 ...]

Never writes data/ (the shared pack is not unlocked from here). Used first for reading session 14 (2026-12-10).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wfm import audit, coverage, datapack as datapack_mod, skinning as skinning_mod, wowhead_items  # noqa: E402
from wfm.app import App  # noqa: E402
from wfm.engine import Engine  # noqa: E402
from wfm.paths import GamePaths, find_wow_dir  # noqa: E402
from wfm.settings import Settings  # noqa: E402
from wfm.world import World  # noqa: E402


def money(c) -> str:
    if c is None:
        return '-'
    sign, c = ('-' if c < 0 else ''), abs(int(c))
    return sign + (f'{c // 10000}g {c % 10000 // 100:02d}s' if c >= 10000 else f'{c // 100}s {c % 100:02d}c')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('before', type=Path, help='the pages file as it was before the import')
    ap.add_argument('--top', type=int, default=45)
    ap.add_argument('--detail', nargs='*', default=[], help='row keys to show in full (default: the top 10 mob rows)')
    a = ap.parse_args()

    datapack_mod.unpack = lambda *x, **k: 'skipped (compare_pages)'      # never write data/ from here
    app = App.__new__(App)
    app.settings = Settings()
    app.world = w = World(GamePaths(find_wow_dir(app.settings.snapshot().get('wow_dir'))), app.settings, lambda m: None)
    w.load_all()
    settings, _ = app.effective_settings()

    def run(path):
        w.forever_pages = wowhead_items.load(path)
        w.forever_skinning = wowhead_items.merge_skinning(skinning_mod.load(), w.forever_pages)
        w.version += 1
        return {o.key: o for o in Engine(w, settings).run()['opportunities']}, audit.material_coverage(w)

    prices = dict(w.prices or {})
    old, cov_old = run(a.before)
    new, cov_new = run(wowhead_items.SNAPSHOT)
    if dict(w.prices or {}) != prices:
        raise SystemExit('the prices changed between the two runs: run it again')

    print(f"Traded materials with Forever data for every way: {cov_old['materials_covered']} -> "
          f"{cov_new['materials_covered']} of {cov_new['materials']}; looted items {cov_old['covered']} -> "
          f"{cov_new['covered']} of {cov_new['total']}")
    for k in sorted(set(cov_old['by_kind']) | set(cov_new['by_kind'])):
        (a0, _), (b0, b1) = cov_old['by_kind'].get(k) or (0, 0), cov_new['by_kind'].get(k) or (0, 0)
        print(f"  {coverage.KIND_TEXT.get(k, k)}: {a0} -> {b0} of {b1}")
    print(f"Pages read with no Forever data yet for some way: {len(cov_old['read_no_data'])} -> "
          f"{len(cov_new['read_no_data'])}")
    for r in cov_new['read_no_data']:
        if r not in cov_old['read_no_data']:
            print('  new:', coverage.describe(r))

    mobs = lambda rows: [o for o in rows.values() if o.kind == 'mob_spot']
    print(f'Mob rows {len(mobs(old))} -> {len(mobs(new))}; with a gold an hour '
          f'{sum(1 for o in mobs(old) if o.gph)} -> {sum(1 for o in mobs(new) if o.gph)}')

    def figures(o):
        if not o:
            return None, None, None
        return (o.gph if o.gph is not None else o.daily), o.detail.get('steady_gph'), o.profit_unit

    changed = []
    for k in set(old) | set(new):
        fa, fb = figures(old.get(k)), figures(new.get(k))
        if fa != fb:
            size = abs((fb[0] or 0) - (fa[0] or 0)) + abs((fb[1] or 0) - (fa[1] or 0))
            changed.append((size, k, fa, fb))
    changed.sort(key=lambda t: -t[0])
    kinds = {}
    for _, k, _, _ in changed:
        kind = (new.get(k) or old.get(k)).kind
        kinds[kind] = kinds.get(kind, 0) + 1
    print(f'Rows changed: {len(changed)} of {len(new)} ({", ".join(f"{n} {k}" for k, n in sorted(kinds.items()))})')
    for _, k, fa, fb in changed[:a.top]:
        o = new.get(k) or old.get(k)
        print(f'{k:22s} {o.title[:60]:60s} an hour (or a day) {money(fa[0])} -> {money(fb[0])}; steady '
              f'{money(fa[1])} -> {money(fb[1])}; each {money(fa[2])} -> {money(fb[2])}  [{", ".join(o.flags)}]')

    keys = a.detail or [k for _, k, _, _ in changed if (new.get(k) or old.get(k)).kind == 'mob_spot'][:10]
    for k in keys:
        o = new.get(k)
        if not o:
            print(f'\n{k}: no row now')
            continue
        d = o.detail
        facts = [f'{label} {d[f]}' for f, label in (('looted', 'looted'), ('kills_per_hour', 'kills an hour'),
                                                     ('opens_per_hour', 'opened an hour'), ('coins', 'coins a kill'),
                                                     ('own_page', 'own page')) if d.get(f) is not None]
        print(f'\n{k} {o.title}: {money(o.gph)} an hour' + (f', steady {money(d["steady_gph"])}, rare '
              f'{money(d.get("rare_gph"))}' if d.get('steady_gph') is not None else '') + '; ' + ', '.join(facts))
        for x in d.get('drops') or d.get('contents') or []:
            print(f"    {x.get('name')}: {x.get('count')} of {x.get('looted', x.get('opened'))}, "
                  f"{(x.get('per_hour') or 0):.2f} an hour, {money(x.get('value'))} each{' (rare)' if x.get('rare') else ''}")


if __name__ == '__main__':
    main()
