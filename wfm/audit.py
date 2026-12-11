"""Data audits: cross-check every source against the others so wrong numbers get caught, not trusted.

Run on every recompute (shown on the Data health page) and from the command line:
    python -m wfm.audit
"""
from __future__ import annotations

import time

from . import coverage, everloot, foreverrecipes, gamedata, gatherlite, interactions, tsmdestroy, wowhead_items
from .engine import PROFESSIONS


def _check(name, status, detail, examples=None):
    return {'name': name, 'status': status, 'detail': detail, 'examples': (examples or [])[:10]}


def material_coverage(world) -> dict:
    """coverage.audit for the world: which traded looted items have Forever source data, and the item reading queue."""
    gd, q, prices = world.gamedata, world.questie, world.prices or {}
    read = getattr(world, 'forever_pages', None) or {}
    return coverage.audit(gd.items, prices, q.items if q else {}, gd.recipes,
                          getattr(world, 'forever_skinning', None), getattr(world, 'forever_fishing', None),
                          pages=wowhead_items.page_kinds(read), node_items=wowhead_items.covered_by_objects(read),
                          unlooted=wowhead_items.no_sources(read),
                          fish_hint=coverage.fish_items(getattr(world, 'classic_fishing', None)))


def change_text(engine, changes) -> str:
    """'Small Radiant Shard 4 → 2, Enchanted Thorium Bar 2 → none' (gamedata.material_changes)."""
    return ', '.join(f'{engine.name(m)} {a or "none"} → {b or "none"}' for m, a, b in changes)


def recipe_hotfix_check(world, engine) -> dict | None:
    """The recipes the Forever server changed (SpellReagents in your client's hotfix cache, 2026-12-10): the app costs
    them with the server's materials. Listed with what changed, the biggest cost cut at today's prices first."""
    from .pricing import fmt_money
    st = (getattr(world, 'status', None) or {}).get('hotfix_recipes')
    if st is None:
        return None
    info = getattr(world, 'recipe_hotfix_info', None) or {}
    changed = info.get('changed') or []
    if not changed:
        return _check('Recipe materials the server changed', 'warn' if st.status in ('warn', 'error') else 'pass',
                      st.note)
    names = {r.spell_id: r.name for r in world.gamedata.recipes}
    unit = lambda m: (lambda q: q.value if q else 0)(engine.cheapest(m))
    rows = []
    for spell, old, new in changed:
        saved = sum(n * unit(m) for m, n in old) - sum(n * unit(m) for m, n in new)
        rows.append((saved, f'{names.get(spell) or spell}: {change_text(engine, gamedata.material_changes(old, new))}'
                            + (f' (costs {fmt_money(abs(saved))} {"less" if saved > 0 else "more"} at today\'s prices)'
                               if saved else '')))
    rows.sort(key=lambda t: -t[0])
    cheaper = sum(1 for saved, _ in rows if saved > 0)
    # a second source: ForeverRecipes reads recipes in game (2.11.5, 9 Dec: the server's materials for all 181)
    fr = getattr(world, 'forever_recipes', None)
    theirs = [sorted(fr.recipes[sp]['reagents']) == sorted(new) for sp, _, new in changed
              if fr and sp in fr.recipes] if fr else []
    other = theirs.count(False)
    second = (f' ForeverRecipes, a second source, lists the same materials for {theirs.count(True):,} of them'
              + (f' and others for {other:,} (see "Recipe ingredients agree with ForeverRecipes")' if other else '')
              + '.' if theirs else ' ForeverRecipes has none of them, so nothing confirms them yet.' if fr else '')
    return _check('Recipe materials the server changed', 'warn' if other else 'pass',
                  f'{len(changed):,} recipes are costed with the materials the Forever server sent your client (its '
                  f'hotfix cache); the game files still list the old ones. {cheaper:,} of them cost less at today\'s '
                  f'prices.{second} Biggest cost cut first.', [t for _, t in rows])


DE_AGREE = 0.25          # a disenchant's worth by the Classic table within 25% of the Forever counts: they agree


def disenchant_check(world, engine) -> dict | None:
    """The estimate tables against Wowhead Forever's disenchant counts, item by item, at today's prices (checklist
    B15, the user: "Yes, use them", then "tsm should come first everywhere", 2026-12-07). The app uses TSM's table
    (its Forever section) first for every item it has, Wowhead's counts where it has none, and ForeverRecipes' WoW
    Classic table only when TSM's is missing; this says how far the tables are off where counts exist. Only items with
    SOLID+ disenchants are compared; fewer are listed apart. The verdict is about TSM's table (the one in use)."""
    from .pricing import fmt_money
    fr, gd = getattr(world, 'forever_recipes', None), world.gamedata
    td = getattr(world, 'tsm_disenchant', None)
    forever = engine.forever_disenchants() if hasattr(engine, 'forever_disenchants') else {}
    if not forever:
        return None
    worth = lambda per: sum(q * engine.sell_value(mid)[0] for mid, q in per.items())
    mats = lambda per: ', '.join(f'{engine.name(m)} {q:.2f}' for m, q in sorted(per.items(), key=lambda x: -x[1])[:3])
    rows, few, apart = [], 0, 0
    for iid, f in sorted(forever.items(), key=lambda kv: -kv[1]['times']):
        it = gd.items.get(iid)
        if not it:
            continue
        if f['small_sample']:
            few += 1
            continue
        tsm = {m: per for m, _, _, _, per in tsmdestroy.materials(td, iid, it.class_id, it.quality, it.item_level)}
        pid, _ = foreverrecipes.disenchant_profile(fr, iid, it.class_id, it.subclass_id, it.quality, it.item_level)
        classic = {mid: chance * (lo + hi) / 2 for mid, chance, lo, hi in foreverrecipes.disenchant_materials(fr, pid)}
        used = tsm if td else classic                       # the estimate the app uses for items without counts
        fv, uv = worth(f['items']), worth(used)
        off = abs(uv - fv) / fv if fv else (0 if not uv else 9.99)
        if not used or off > DE_AGREE:
            apart += 1
        text = f"{it.name} ({f['times']} disenchants): Forever {fmt_money(fv)} a disenchant ({mats(f['items'])})"
        for label, per in (('TSM', tsm if td else None), ('Classic table', classic if fr else None)):
            if per is None:
                continue
            text += (f"; {label} {fmt_money(worth(per))} ({mats(per)})" if per else f'; {label}: no entry for it')
        if used and off > DE_AGREE:
            text += f": {'TSM' if td else 'the Classic table'} says {'more' if uv > fv else 'less'} by {min(off, 9.99) * 100:.0f}%"
        rows.append((off if used else 9.99, text))
    rows.sort(key=lambda r: -r[0])
    compared, used_name = len(rows), ("TSM's table (its Forever section)" if td else "the WoW Classic table (ForeverRecipes)")
    detail = (f"The app values disenchanting with {used_name} first, for every item it has (the user's choice); "
              f"Wowhead Forever's counts only where that table has no entry. Wowhead Forever item pages read so far "
              f"show what {len(forever)} items really gave when disenchanted. Compared at today's prices on the "
              f"{compared} with {wowhead_items.SOLID}+ disenchants: {compared - apart} agree within "
              f"{DE_AGREE * 100:.0f}%, {apart} differ or have no table entry"
              + (f"; {few} with fewer disenchants are too few to compare" if few else '') + '.')
    return _check('Disenchanting: estimate tables vs Forever counts', 'pass' if not apart else 'warn', detail,
                  [r[1] for r in rows])


def run(world, engine) -> list[dict]:
    out = []
    gd, su, q, prices = world.gamedata, world.skillup, world.questie, world.prices
    if not gd:
        return [_check('Game data loaded', 'fail', 'No game data.')]

    # 1. Game tables match the installed client.
    cb = world.client_build
    out.append(_check('Game data matches your client build', 'pass' if cb == gd.build else 'fail',
                      f'client {cb}, tables {gd.build}'))

    # 2-4. SkillUpForever's cross-checks, when it is installed (optional since 2026-11-19)
    raw = getattr(world, 'skillup_raw', None) or su
    if raw.vendor_prices:
        # 2. Vendor prices: ours vs SkillUpForever's independent list.
        diffs = [(i, engine.name(i), p, gd.items[i].buy_price) for i, p in raw.vendor_prices.items()
                 if i in gd.items and gd.items[i].buy_price and gd.items[i].buy_price != p]
        out.append(_check('Vendor prices agree with SkillUpForever', 'pass' if not diffs else 'warn',
                          f'{len(raw.vendor_prices)} compared, {len(diffs)} differ',
                          [f'{n} ({i}): {a} vs {b}' for i, n, a, b in diffs]))
        # 3. Items an old list says vendors sell, but Questie's Forever data has no vendor for.
        phantom = [f'{engine.name(i)} ({i})' for i in raw.vendor_prices if not engine.vendor_price(i)]
        out.append(_check('Vendor-sold items confirmed by a Forever vendor', 'pass' if not phantom else 'warn',
                          f'{len(phantom)} listed as vendor-sold with no vendor you can use (treated as not vendor-sold)',
                          phantom))

    # 4. Recipes: ours (the game tables) vs ForeverRecipes', and SkillUpForever's when it is installed.
    ours = {r.spell_id: r for r in gd.recipes}
    fr = getattr(world, 'forever_recipes', None)
    if fr and fr.recipes:
        f_reag, f_out, f_before = [], [], 0
        for sid, d in fr.recipes.items():
            r = ours.get(sid)
            if not r or not d.get('product'):
                continue
            if sorted(d['reagents']) != sorted(r.reagents):
                if r.client_reagents is not None and sorted(d['reagents']) == sorted(r.client_reagents):
                    f_before += 1           # its data predates the server's change: the game files' old materials
                else:
                    f_reag.append(f'{r.name}: ForeverRecipes {sorted(d["reagents"])} vs game {sorted(r.reagents)}')
            if d['product'] != r.product_id or abs(float(d['count']) - r.product_count) > 0.01:
                f_out.append(f'{r.name}: ForeverRecipes {d["product"]} x{d["count"]:g} vs game {r.product_id} '
                             f'x{r.product_count:g}')
        fnote = '' if fr.source_build == gd.build else (f' (its data is from build {fr.source_build}, your tables '
                                                        f'{gd.build}; differences may be real game changes)')
        before = (f'; {f_before} more list the materials from before the server changed them (see "Recipe materials '
                  f'the server changed")' if f_before else '')
        out.append(_check('Recipe ingredients agree with ForeverRecipes', 'pass' if not f_reag else 'warn',
                          f'{len(f_reag)} recipes differ{fnote}{before}', f_reag))
        out.append(_check('Recipe outputs agree with ForeverRecipes', 'pass' if not f_out else 'warn',
                          f'{len(f_out)} differ', f_out))
    reag_diff, out_diff, su_before = [], [], 0
    for sid, d in (raw.recipe_data or {}).items():
        r = ours.get(sid)
        if not r:
            continue
        theirs = sorted((x['itemID'], x['quantity']) for x in d.get('reagents', []))
        if theirs != sorted(r.reagents):
            if r.client_reagents is not None and theirs == sorted(r.client_reagents):
                su_before += 1
            else:
                reag_diff.append(f'{r.name}: SkillUp {theirs} vs game {sorted(r.reagents)}')
        o = d.get('output')
        if isinstance(o, dict) and (o.get('itemID') != r.product_id or abs(float(o.get('quantity', 1)) - r.product_count) > 0.01):
            out_diff.append(f'{r.name}: SkillUp {o} vs game {r.product_id} x{r.product_count}')
    if raw.recipe_data:
        note = '' if raw.source_build == gd.build else (f' (SkillUp data is from build {raw.source_build}; differences '
                                                        'may be real game changes)')
        before = (f'; {su_before} more list the materials from before the server changed them' if su_before else '')
        out.append(_check('Recipe ingredients agree with SkillUpForever', 'pass' if not reag_diff else 'warn',
                          f'{len(reag_diff)} recipes differ{note}{before}', reag_diff))
        out.append(_check('Recipe outputs agree with SkillUpForever', 'pass' if not out_diff else 'warn',
                          f'{len(out_diff)} differ', out_diff))
    rh = recipe_hotfix_check(world, engine)
    if rh:
        out.append(rh)
    de = disenchant_check(world, engine)
    if de:
        out.append(de)

    # 5. Skill requirements known exactly.
    crafts = [r for r in gd.recipes if r.profession in PROFESSIONS and r.reagents and not getattr(r, 'tool_id', 0)
              and not getattr(r, 'use_item', 0)]
    known = getattr(su, 'requirement_known', None) or set()
    exact = sum(1 for r in crafts if r.spell_id in known or (su.thresholds.get(r.spell_id) or [0])[0] > 1)
    unverified = sum(1 for r in crafts if r.spell_id not in su.thresholds)
    source = "ForeverRecipes'" if fr and fr.recipes else "SkillUpForever's"
    out.append(_check('Recipe skill requirements', 'pass' if exact / max(len(crafts), 1) > 0.8 else 'warn',
                      f'{exact} of {len(crafts)} exact; others estimated as yellow - 40. '
                      f'{unverified} recipes in the game tables but not in {source} list of recipes you can learn '
                      'in Forever are hidden unless you enable unverified recipes.'))

    # 6. TSM values are in range.
    bad_rate = [i for i, p in prices.items() if not 0 <= p.get('regionSalePercent', 0) <= 1]
    neg = [i for i, p in prices.items() if any(v < 0 for v in p.values())]
    out.append(_check('TSM values in valid ranges', 'pass' if not bad_rate and not neg else 'fail',
                      f'{len(bad_rate)} sale rates outside 0-1, {len(neg)} negative values'))

    # 7. TSM items exist in game data.
    unknown = [i for i in prices if i not in gd.items]
    partial = [i for i in prices if i in gd.items and gd.items[i].partial]
    no_sell = [i for i in partial if not gd.items[i].sell_price]
    out.append(_check('TSM items exist in game data', 'pass' if len(unknown) < 0.02 * max(len(prices), 1) else 'warn',
                      f'{len(prices)} priced items: {len(prices) - len(partial) - len(unknown)} fully in game tables, '
                      f'{len(partial)} filled from Wowhead tooltips/Questie ({len(no_sell)} without a known vendor price yet), '
                      f'{len(unknown)} unknown', [str(i) for i in unknown]))

    # 8. Realm present.
    realm = world.settings.snapshot().get('realm')
    realms = world.price_data.realms() if world.price_data else []
    out.append(_check('Your realm is in the TSM data', 'pass' if realm in realms else 'fail',
                      f'looking for "{realm}", TSM has {realms}'))

    # 9. Price sanity: listings wildly above the region average distort "sell" prices.
    spikes = [f'{engine.name(i)}: lowest {p["minBuyout"]}c vs region {p["regionMarketValue"]}c'
              for i, p in prices.items()
              if p.get('numAuctions', 0) and p.get('regionMarketValue') and p.get('minBuyout', 0) > 5 * p['regionMarketValue']]
    out.append(_check('Price spikes (lowest listing > 5x region value)', 'pass' if len(spikes) < 50 else 'warn',
                      f'{len(spikes)} items; their sell price is capped at the realm market value and the actual '
                      f'average sale price', spikes))

    # 9a. Price health: odd lowest listings (valued at the recent average instead).
    from .pricing import ah_sell
    odd = [f'{engine.name(i)}: lowest {p.get("minBuyout")}c with {p.get("numAuctions")} listed, recent average '
           f'{p.get("marketValue")}c' for i, p in prices.items() if 'price_looks_off' in (ah_sell(p).flags if ah_sell(p) else ())]
    out.append(_check('Odd lowest listings', 'pass',
                      f'{len(odd)} items have only a few listings far from their recent average; they are valued at '
                      f'the recent average until more listings confirm the new price', odd))

    # 9b. Listings above what items actually sell for: priced at real sales instead.
    capped = [f'{engine.name(i)}: listed {min(p.get("minBuyout") or 10**12, p.get("marketValue") or 10**12)}c, '
              f'sells for {p["regionSale"]}c' for i, p in prices.items()
              if p.get('regionSale') and p.get('regionSoldPerDay', 0) >= 1
              and min(p.get('minBuyout') or 10**12, p.get('marketValue') or 10**12) > 1.5 * p['regionSale']]
    basis = world.settings.snapshot().get('sale_price_basis', 'realm')
    safe = basis in ('actual_sales', 'lower', 'realm')
    out.append(_check('Listings far above actual sales', 'pass' if safe else 'warn',
                      f'{len(capped)} actively traded items are listed 1.5x+ above what they actually sell for. '
                      f'Sale price basis: '
                      + ('the lower of the lowest listing and the usual sale price, so they are valued at what they '
                         'usually sell for ("up to" shows the lowest listing)' if basis == 'lower' else
                         'actual sales, so they are valued at what they sell for' if basis == 'actual_sales' else
                         "your realm's lowest listing (your choice); those 3x+ above what sells are flagged and kept out "
                         'of Top picks, and each row shows the profit at the usual sale price too' if basis == 'realm' else
                         'lowest buyout, so these may not sell at the price shown (flag "sells for less")') + '.',
                      capped))

    # 10. Questie vendor items have a vendor price.
    if q:
        no_price = [f'{engine.name(i)} ({i})' for i, qi in q.items.items() if qi.get('vendors') and i in gd.items
                    and not gd.items[i].buy_price]
        out.append(_check('Vendor items have a buy price', 'pass' if len(no_price) < 50 else 'warn',
                          f'{len(no_price)} vendor items without a price in game data', no_price))

    # 11. Classic fishing tables vs Forever data (your catches + Wowhead Forever counts).
    if getattr(world, 'classic_fishing', None):
        rows = [o for o in engine.fishing_spots({}) if o.detail.get('forever') and o.detail['forever_catches'] >= 100]
        agree, differ = [], []
        for o in rows:
            d = o.detail
            new = ', '.join(f['name'] for f in d['new_in_forever'][:4])
            ratio = (d['observed_value'] or 0) / d['classic_value'] if d.get('classic_value') else None
            worth = (f"worth per catch: Classic {d['classic_value']}c, Forever {d['observed_value']}c"
                     if ratio is not None else '')
            if d['classic_spot'] and not d['new_in_forever'] and not d['classic_missing'] and 0.7 <= ratio <= 1.3:
                agree.append(f"{d['zone']}: matches Classic \"{d['classic_spot']}\" ({d['forever_catches']:,} Forever "
                             f"catches; {worth})")
            elif d['classic_spot']:
                differ.append(f"{d['zone']}: closest Classic table \"{d['classic_spot']}\"; {worth}"
                              f"{'; Forever adds ' + new if new else ''}"
                              f"{'; lacks ' + ', '.join(f['name'] for f in d['classic_missing']) if d['classic_missing'] else ''}")
            else:
                differ.append(f"{d['zone']}: no Classic table explains Forever's catches here ({d['forever_catches']:,}); "
                              f"new: {new or '-'}")
        classic_only = sum(1 for o in engine.fishing_spots({}) if 'classic_unconfirmed' in o.flags)
        out.append(_check('Classic fishing tables vs Forever data', 'warn' if differ else 'pass',
                          f'{len(rows)} zones with 100+ Forever catches: {len(agree)} match Classic, {len(differ)} differ. '
                          f'{classic_only} fishing rows are Classic-only (unconfirmed, kept out of Top picks).',
                          differ + agree))

    def untrusted_note(w):
        bad = [(s, a, g) for (s, a), g in (getattr(w, 'source_grades', None) or {}).items() if not g['trusted']]
        if not bad:
            return ''
        parts = [f"{a.replace('_', ' ')} from {s} data was wrong in {g['rate']:.0%} of {g['checked']} checks" for s, a, g in bad]
        return (' Not trusted until checked in game: ' + '; '.join(parts) +
                f' ({getattr(w, "untrusted_items", 0):,} unchecked items affected; their vendor price is treated as unknown'
                ' and they are first in line for checks).')

    # 11b. Item data verified by your own game client (ForeverMoneyBridge item checks): which sources were right.
    checked = [it for it in gd.items.values() if it.checked]
    by_src: dict[str, list] = {}
    for it in checked:
        by_src.setdefault(it.checked['against'], []).append(it)
    rows, worst = [], 0.0
    for src, its in sorted(by_src.items()):
        bad = [it for it in its if it.checked['differs']]
        rate = len(bad) / len(its)
        if src in ('client', 'server', 'server-new', 'wowhead') and len(its) >= 20:
            worst = max(worst, rate)
        rows.append(f'{src}: {len(its)} checked, {len(bad)} differed ({rate:.0%})')
    examples = [f"{it.name} ({it.id}): {', '.join(it.checked['differs'])} differed from {it.checked['against']} data"
                for it in checked if it.checked['differs']][:10]
    disagree = world.source_disagreements() if hasattr(world, 'source_disagreements') else []
    earlier = [it for it in checked if it.checked.get('earlier_build')]
    patched = [it for it in earlier if it.checked.get('patched')]
    patch_note = ''
    if earlier:
        patch_note = (f' {len(earlier)} of these checks were made on an earlier game build, so your client checks them '
                      f'again (a few hundred each login).')
        if patched:
            patch_note += (f" The game's patch changed {len(patched)} of those items "
                           f"(compared with build {getattr(world, 'patch_from', None) or 'before'}): for what it "
                           f"changed, the new build's value counts until the new check, and these go first.")
            examples = [f"{it.name} ({it.id}): {', '.join(it.checked['patched'])} changed by the patch, checked again "
                        f"first" for it in patched][:5] + examples
    out.append(_check('Item data checked in your game', 'warn' if worst > 0.05 or not checked else 'pass',
                      (f'{len(checked)} items verified by your game client; ' + '; '.join(rows) + '.' if checked else
                       'No items verified in game yet: log in (or /reload) with ForeverMoneyBridge 1.4+, then /reload '
                       'again a minute later.') + patch_note + f' {len(disagree)} items where sources disagree (a '
                      f'patch changed them, TSM reads them differently, or the server data and Wowhead differ) are '
                      f'first in line for checking.' + untrusted_note(world), examples[:10]))

    # 12. Undervaluation watch: what you loot, carry or catch, valued through every channel.
    engine.valuer(engine.best_uses())
    watch = engine.undervaluation_watch()
    unknown = [u for u in watch if u['issue'] == 'contents_unknown']
    own = [u for u in watch if u['issue'] == 'contents_own']
    no_value = [u for u in watch if u['issue'] == 'no_value']
    open_it = [u for u in watch if u['issue'] == 'open_it']
    fmt = lambda u: f"{u['name']} ({u['item_id']}): {u['value']}c via {u['how']}; seen in {', '.join(u['where'])}"
    out.append(_check('Possibly undervalued items', 'warn' if unknown or no_value or own else 'pass',
                      f'{len(unknown)} openable items with unknown Forever contents (valued as a floor), '
                      f'{len(own)} boxes partly valued from the few you opened yourself (their Wowhead Forever pages '
                      f'are next to read), {len(no_value)} with no known value, {len(open_it)} worth more opened than '
                      f'sold. Values follow current prices. What a box gives comes from Wowhead Forever first (its own '
                      f'page, or the items\' pages that list it: a floor until its own page is read); your own openings '
                      f'(ForeverMoneyBridge) count only for items no Wowhead Forever count has. Coins inside a box and '
                      f'quest rewards are shown in the item\'s details, never counted (WoW Classic figures; a quest '
                      f'pays once).',
                      [fmt(u) for u in unknown + own + no_value + open_it]))

    # Forever source data for every material and item (the user's top priority, 2026-11-14)
    try:
        cov = material_coverage(world)
        kinds = ', '.join(f'{coverage.KIND_TEXT[k]} {c[0]} of {c[1]}' for k, c in sorted(cov['by_kind'].items()))
        out.append(_check('Forever source data for every material', 'warn' if cov['queue'] else 'pass',
                          f"{cov['materials_covered']} of {cov['materials']} traded materials (and {cov['covered']} of "
                          f"{cov['total']} traded items that are looted) have Forever data for every way they are "
                          f"obtained. By way: {kinds}. Without it, values per mob, node or pool are missing or come "
                          f"from WoW Classic. {len(cov['read_no_data'])} items have their Wowhead Forever page read, "
                          f"but Wowhead has not recorded Forever data yet for some ways of getting them (re-read "
                          f"later; listed below). What to read next, items and mobs together: the check "
                          f"'Wowhead reading queue'.",
                          [coverage.describe(r) + ' (page read: no Forever data on Wowhead yet)'
                           for r in cov['read_no_data']]))
    except Exception as e:          # never let a check break the audit
        out.append(_check('Forever source data for every material', 'warn', f'Could not work it out: {e}'))

    # GatherLite: a second Forever source for where nodes, chests and pools are (QuestieDB is the first)
    try:
        gl = getattr(world, 'gatherlite', None) or {}
        if gl.get('nodes'):
            c = gatherlite.compare(gl, q.objects if q else {}, engine.name)
            pools = [r for r in c['only_gatherlite'] if 'School' in r['name'] or 'Debris' in r['name']
                     or 'Wreckage' in r['name']]
            out.append(_check('Node positions: QuestieDB vs GatherLite', 'info',
                              f"GatherLite (an addon, generated from Wowhead's Forever maps) lists {gl.get('points', 0):,} "
                              f"positions for {gl.get('objects', 0)} herbs, veins, chests and pools: {c['gatherlite']:,} distinct "
                              f"after merging repeats of the same node (points closer than {gatherlite.MERGE:g} of the "
                              f"map), against {c['questie']:,} QuestieDB spawns for the same objects. They differ zone by "
                              f"zone: GatherLite has Forever-only zones and more chests, QuestieDB has dungeons. Herb and "
                              f"ore spots still count nodes from QuestieDB. {len(c['only_gatherlite'])} objects only "
                              f"GatherLite places, {len(pools)} of them fishing pools: "
                              + ', '.join(f"{r['name']} ({r['gatherlite']})" for r in pools[:6]) + '.',
                              [f"{r['name']} ({r['object']}): GatherLite {r['gatherlite']:,}, QuestieDB {r['questie']:,}"
                               + (f"; zones only GatherLite has: {', '.join(engine.gd.zones.get(z, str(z)) for z in r['zones_only_gatherlite'][:5])}"
                                  if r['zones_only_gatherlite'] else '') for r in c['rows']]))
    except Exception as e:          # never let a check break the audit
        out.append(_check('Node positions: QuestieDB vs GatherLite', 'warn', f'Could not work it out: {e}'))

    # Vendor prices: TSM (read in game) vs your own client's checks vs the game files (to-do A4, 2026-11-19)
    out.append(vendor_price_check(world))

    # Every way an item is made, and whether the app counts it (2026-11-19, after the Salt Shaker was missed)
    try:
        out.append(interactions.check(interactions.report(gd, prices), engine.name))
    except Exception as e:          # never let a check break the audit
        out.append(_check('Item interactions covered (every way an item is made)', 'warn', f'Could not work it out: {e}'))

    # ForeverRecipes (the main source) vs SkillUpForever, when both are installed
    if fr and fr.recipes and raw.thresholds:
        c = foreverrecipes.compare(raw, fr)
        filled = len(getattr(su, 'from_skillup', ()) or ())
        out.append(_check('Recipe skill levels: SkillUpForever vs ForeverRecipes', 'pass' if not c['diff'] else 'warn',
                          f"{c['both']:,} recipes in both: {c['same']:,} have the same colours (yellow, green, grey), "
                          f"{len(c['diff'])} differ. ForeverRecipes is the main source; SkillUpForever fills {filled} "
                          f"required skills it doesn't know. {len(c['only_forever_recipes'])} recipes only "
                          "ForeverRecipes has (rogue poisons among them).",
                          [f"{engine.name(ours[s].product_id) if s in ours else s} ({s}): SkillUpForever {a}, ForeverRecipes {b}"
                           for s, a, b in c['diff']]))

    # AH deposits as your game states them (ForeverMoneyBridge 1.6.12; checklist B3, 2026-12-10)
    try:
        out.append(deposit_check(engine.deposit_summary()))
    except Exception as e:          # never let a check break the audit
        out.append(_check(DEPOSIT_CHECK, 'warn', f'Could not work it out: {e}'))

    # Everloot: a second Forever source for drop rates (player uploads), compared with the Wowhead pages read (2c)
    try:
        out.append(everloot_check(getattr(world, 'everloot', None) or {}, getattr(world, 'forever_pages', None) or {},
                                  engine.name, q))
    except Exception as e:          # never let a check break the audit
        out.append(_check('Drop rates: Wowhead Forever vs Everloot', 'warn', f'Could not work it out: {e}'))
    return out


FILE_SOURCES = {'client': 'the client tables', 'server': 'the hotfix cache (changed items)',
                'server-new': 'the hotfix cache (new items)', 'wowhead': 'Wowhead tooltips', 'questie': 'QuestieDB'}


DEPOSIT_CHECK = 'AH deposits measured in your game'


def deposit_check(s: dict) -> dict:
    """What the game said a listing's deposit is (Engine.deposit_summary), and what your sale mails show. Pass when
    the rule gives the game's own deposit for 95%+ of the measured items; warn while nothing is measured (no deposit
    is counted then), or when the sale mails show a cut other than the one in Settings."""
    inv = s.get('invoices') or {}
    mails = ''
    if inv.get('sales'):
        cut = inv.get('cut')
        mails = (f" Your \"Auction successful\" mails: {inv['sales']} sales, {inv['deposit_back']} with the deposit "
                 f"back" + (f", the AH took {cut:.1%} of the sale price" if cut is not None else '')
                 + (f" (Settings: {s['cut_setting']:.0%})" if cut is not None else '') + '.')
    if not s.get('measured'):
        return _check(DEPOSIT_CHECK, 'warn',
                      'Not measured yet. Open the auction house once with Gold Ever After 1.6.12 or newer: it asks the '
                      'game for the deposit on each kind of item in your bags at 2, 8 and 24 hours (nothing is posted). '
                      'Then /reload. Until then no deposit is counted in any profit.' + mails)
    shares = ', '.join(f'{h} h {float(v):.1%}' for h, v in sorted(s['shares'].items(), key=lambda kv: int(kv[0])))
    when = time.strftime('%d %b %Y', time.localtime(s['newest'])) if s.get('newest') else '?'
    detail = (f"{s['items']} kinds of item measured (newest {when}, game build {', '.join(s['builds']) or '?'}); the "
              f"deposit for one is {shares} of what a vendor pays for it (the median of the {s['used']} items a vendor "
              f"pays 1s or more for). The rule gives the game's own deposit for {s['agree']:.0%} of the measurements.")
    if s.get('minimum'):
        detail += f" The least a listing cost: {s['minimum']}c."
    if s.get('stacks_agree') is not None:
        detail += f" The rule gives the game's deposit for a whole stack in {s['stacks_agree']:.0%} of the {s['stacks']} stacks measured."
    if s.get('other_houses'):
        detail += (f" Also measured at {len(s['other_houses'])} other auction house(s) (left out: the neutral one "
                   f"charges more).")
    detail += f" Profits assume {s['hours']}-hour listings (Settings)." + mails
    off_cut = inv.get('cut') is not None and abs(inv['cut'] - s['cut_setting']) > 0.005
    status = 'pass' if s['agree'] >= 0.95 and not off_cut else 'warn'
    examples = [f"{m['name']} ({m['item_id']}), {m['hours']} h: the game {m['game']}c, the rule {m['rule']}c"
                for m in s.get('misses') or []]
    return _check(DEPOSIT_CHECK, status, detail, examples)


def vendor_price_check(world) -> dict:
    """What a vendor pays for each item, three ways (to-do A4): TSM's VendorSell read in game, your own client's checks
    (ForeverMoneyBridge), the game files. The order the app uses: your client, then TSM, then the files."""
    name = 'Vendor prices: TSM vs your client vs the game files'
    gd = world.gamedata
    rep = getattr(world, 'tsm_vendor_report', None) or {}
    if not rep.get('sell') and not rep.get('buy'):
        return _check(name, 'warn', "None from TSM yet: ForeverMoneyBridge reads TSM's VendorSell and VendorBuy in game "
                      'about 30 seconds after you log in; /reload after that minute to save them. Until then vendor '
                      'prices come from your client\'s checks and the game files.')
    grades = {src: g for (src, attr), g in (getattr(world, 'source_grades', None) or {}).items() if attr == 'sell_price'}
    f_checked, f_wrong = sum(g['checked'] for g in grades.values()), sum(g['wrong'] for g in grades.values())
    per = ', '.join(f"{FILE_SOURCES.get(s, s)} {g['wrong']:,} of {g['checked']:,}"
                    for s, g in sorted(grades.items()) if g['checked'])
    same, cd, d = rep.get('client_same', 0), rep.get('client_differ') or [], rep.get('differ') or []
    priced = [it for it in gd.items.values() if it.sell_price > 0]
    only_files = sorted((it for it in priced if not it.sell_from_tsm and it.source != 'in-game'), key=lambda it: it.id)
    buys = (((getattr(world, 'profile', None) or {}).get('tsm_vendor') or {}).get('buy') or {})
    lower = 0
    for k, v in buys.items():
        try:
            it = gd.items.get(int(k))
            lower += bool(it and it.buy_price and int(v) < it.buy_price)
        except (TypeError, ValueError):
            continue
    text = (f"What a vendor pays you, best source first: your own client's check, then TSM's VendorSell (read in game), "
            f"then the game files. TSM has a price for {rep.get('sell', 0):,} items: every item with a vendor price but "
            f"{len(only_files)}. On the {same + len(cd):,} items your client checked, TSM agreed on {same:,}; the game files "
            f"were wrong on {f_wrong:,} of {f_checked:,} ({per}). So the game files are only the fallback now: "
            f"{len(only_files)} items have a vendor price from them alone (examples below). TSM and the game files disagree "
            f"on {len(d):,} items your client hasn't checked: TSM's price is used, and they go first in the in-game checks "
            f"(800 a login). TSM differs from your client on {len(cd)}: your client's price is used (TSM keeps an item's "
            f"price in its own saved data and can miss a server change), and the item is checked again when the check is "
            f"{world.RECHECK_DAYS if hasattr(world, 'RECHECK_DAYS') else 3}+ days old. What a vendor charges: TSM's VendorBuy "
            f"for {rep.get('buy', 0):,} items, the price you paid (with any reputation discount: {lower} are below the "
            f"game files' list price); a price ForeverMoneyBridge saw at the vendor comes first.")
    rows = ([f"{n} ({i}): your client {a}c, TSM {b}c" for i, n, a, b, _ in cd]
            + [f"{it.name} ({it.id}): only the game files ({FILE_SOURCES.get(it.source, it.source)}), {it.sell_price}c"
               for it in only_files]
            + [f"{n} ({i}): game file {a}c ({FILE_SOURCES.get(src, src)}), TSM {b}c" for i, n, a, b, src in
               sorted(d, key=lambda r: -abs(r[2] - r[3]))])
    return _check(name, 'pass' if not cd else 'info', text, rows)


def everloot_check(ev: dict, pages: dict, item_name, q=None) -> dict:
    """The Data health entry: how well Everloot's rates agree with the Wowhead Forever counts for the same pairs."""
    name = 'Drop rates: Wowhead Forever vs Everloot'
    if not ev.get('rates'):
        return _check(name, 'info', 'No Everloot data saved (data/everloot/drops_*.json). ' + everloot.CREDIT)
    c = everloot.compare(ev, pages)
    n = c['counts']

    def label(kind, i):
        if kind == 'item':
            return item_name(i)
        rec = ((q.npcs if kind == 'npc' else q.objects).get(i) if q else None) or {}
        return rec.get('name') or f'{"mob" if kind == "npc" else "object"} {i}'

    detail = (f"Everloot (everloot.app) collects WoW: Forever loot from players' uploads: {c['everloot_rates']:,} public "
              f"drop rates (data of {c['as_of'] or '?'}). {len(c['pairs'])} of them are for a mob or object and item "
              f"that the Wowhead Forever pages read so far also count. Compared only where both sides looted at least "
              f"{everloot.MIN_LOOTS} times: {n['agree']} agree within chance, {n['gap']} are far apart (at least "
              f"{everloot.GAP_RATIO:g} times apart and {everloot.GAP_Z:g}+ standard errors: listed first); "
              f"{n['small']} pairs have too few loots on one side to say. Everloot's rates are not used in any number "
              f"yet: this check shows whether the two sources agree before they could fill each other's gaps. "
              + everloot.CREDIT)
    shown = [p for p in c['pairs'] if p['verdict'] != 'small']
    return _check(name, 'warn' if n['gap'] else 'pass', detail,
                  [('Far apart: ' if p['verdict'] == 'gap' else 'Agree within chance: ') + everloot.describe(p, label) for p in shown])


def summary(results: list[dict]) -> dict:
    s = {'pass': 0, 'warn': 0, 'fail': 0}
    for r in results:
        s[r['status']] = s.get(r['status'], 0) + 1
    return s


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')  # the texts hold arrows; output sent to a file is cp1252 otherwise
    from .engine import Engine
    from .paths import GamePaths, find_wow_dir
    from .settings import Settings
    from .world import World
    st = Settings()
    w = World(GamePaths(find_wow_dir(st.snapshot().get('wow_dir'))), st, log=lambda m: None)
    w.load_all()
    from . import anomalies
    from .profile import apply
    eng = Engine(w, apply(st.snapshot(), w.profile)[0])
    for r in run(w, eng) + [anomalies.audit_check(Engine(w, apply(st.snapshot(), w.profile)[0]).run())]:
        print(f"[{r['status'].upper():4}] {r['name']}: {r['detail']}")
        for ex in r['examples'][:5]:
            print(f'         - {ex}')
