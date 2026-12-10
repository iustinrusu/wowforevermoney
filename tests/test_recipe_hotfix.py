"""Recipe materials from the client's hotfix cache (SpellReagents, 2026-12-10).

A Forever hotfix on 9 Dec 2026 cut the materials of over 150 recipes; the client tables of build 71346 still list the
old ones, and the server sent the new ones to the client's hotfix cache (201 records, 191 changed). The amounts change
in nearly every record, so the layout check judges them on where they are used, not on their values (hotfix.TUNED).
Made-up recipes and items below; the real examples (Dreamstaff, Unsanctified Grenade) are in the comments.
"""
import csv
import json
import random
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_engine import FISH, PRODUCT, SETTINGS, make_world
from wfm import audit, gamedata, hotfix
from wfm.engine import Engine
from wfm.gamedata import GameData, Recipe

LAYOUT = [tuple(x) for x in json.loads(hotfix.SEED_LAYOUTS['SpellReagents'].read_text(encoding='utf-8'))['layout']]
COLS = ['ID'] + [c for c, _, _ in LAYOUT]
TUNED = hotfix.TUNED['SpellReagents']


def blob(row: dict, layout=LAYOUT) -> bytes:
    out = b''
    for col, kind, size in layout:
        fmt = {'int': hotfix._INT, 'uint': hotfix._UINT}[kind][size]
        out += struct.pack(fmt, int(row.get(col, 0)))
    return out


def row(rid, spell, mats):
    r = {c: 0 for c in COLS}
    r.update(ID=rid, SpellID=spell)
    for i, (m, n) in enumerate(mats):
        r[f'Reagent_{i}'], r[f'ReagentCount_{i}'] = m, n
    return r


def write_cache(path, records, build=71346):
    out = bytearray(b'XFTH' + struct.pack('<II', 9, build) + bytes(32))
    for rid, data, status in records:
        out += (b'XFTH' + struct.pack('<iIIIIII', 93, rid, 0, hotfix.TABLE_HASH['SpellReagents'], rid, len(data), status)
                + data)
    Path(path).write_bytes(bytes(out))


class Fixture:
    """60 recipes in the client table; the server changes an amount in 54 of them, removes a material from 6 (an
    amount of 0, item id kept, as it did for Greater Astral Essence), swaps one material (Unsanctified Grenade: 2
    Enchanted Thorium Bar -> 1 Thorium Bar), and sends one recipe the client table lacks."""

    def __init__(self, tmp: Path):
        rnd = random.Random(9)
        self.client, self.server = {}, {}
        for i in range(60):
            mats = [(2000 + rnd.randint(0, 50) * 7 + k, rnd.randint(1, 20)) for k in range(rnd.randint(3, 6))]
            self.client[30000 + i] = row(30000 + i, 1249000 + i, mats)
            new = [(m, n // 2 or 2) if k == 0 else (m, n) for k, (m, n) in enumerate(mats)]   # always changed
            if i < 6:
                new = new[:-1] + [(new[-1][0], 0)]                     # material removed: amount 0
            if i == 59:
                new[1] = (3000, 1)                                     # material swapped
            if i % 10 == 5:
                new = mats                                             # sent, but the same as the client's
            self.server[30000 + i] = row(30000 + i, 1249000 + i, new)
        self.server[39999] = row(39999, 1317999, [(4000, 3)])          # a spell the client table lacks
        self.csv = tmp / 'SpellReagents.csv'
        with open(self.csv, 'w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            w.writeheader()
            for r in self.client.values():
                w.writerow(r)
        self.cache = tmp / 'DBCache.bin'
        write_cache(self.cache, [(rid, blob(r), 1) for rid, r in self.server.items()] + [(39998, b'', 3)])

    def overlap(self):
        return [(blob(self.server[i]), {k: str(v) for k, v in self.client[i].items()}) for i in self.client]


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.f = Fixture(Path(self.d.name))

    def test_infers_the_layout_though_the_server_changed_most_amounts(self):
        layout_file = Path(self.d.name) / 'spellreagents_hotfix_layout.json'
        h = hotfix.load_table_hotfixes('SpellReagents', self.f.cache, self.f.csv, layout_file)
        self.assertTrue(h.inferred)
        self.assertEqual(h.layout, LAYOUT)
        self.assertTrue(h.fits)
        self.assertGreaterEqual(h.field_agreement, hotfix.FIT_FIELDS)
        self.assertLess(h.agreement, 0.2, 'whole records: nearly every one changed')
        self.assertEqual(h.rows[30010]['ReagentCount_0'], self.f.server[30010]['ReagentCount_0'], 'the server wins')
        self.assertEqual(h.rows[30000][f'ReagentCount_{self._last(30000)}'], 0, 'a removed material reads 0')
        self.assertEqual(h.rows[30059]['Reagent_1'], 3000, 'a swapped material')
        self.assertEqual((h.new_items, h.updated_items), (1, 60))
        self.assertNotIn(39998, h.rows, 'an invalid record is skipped')
        self.assertEqual(h.unreliable, [], 'the changed amounts are not "unreliable": the server changed them')
        again = hotfix.load_table_hotfixes('SpellReagents', self.f.cache, self.f.csv, layout_file)
        self.assertEqual((again.inferred, again.layout_source), (False, 'saved for this build'))

    def _last(self, rid):
        return max(i for i in range(8) if self.f.client[rid][f'Reagent_{i}'])

    def test_judged_on_amounts_by_value_the_right_layout_would_fail(self):
        # the ItemSparse check (98% of fields equal) rejects the right layout here: the real cache gave 94.1%
        self.assertFalse(hotfix.fit(LAYOUT, self.f.overlap()).ok)
        self.assertTrue(hotfix.fit(LAYOUT, self.f.overlap(), TUNED).ok)
        with self.assertRaises(ValueError):
            hotfix.infer_layout(COLS, self.f.overlap())                # without the amount rule, no layout is found

    def test_a_wrong_layout_of_the_same_length_does_not_fit(self):
        # amounts read as 1 byte and sources as 2: still 76 bytes, but the second amount reads the first one's high byte
        wrong = (LAYOUT[:9] + [(f'ReagentCount_{i}', 'int', 1) for i in range(8)]
                 + [(f'ReagentReCraftCount_{i}', 'int', 2) for i in range(8)]
                 + [(f'ReagentSource_{i}', 'int', 2) for i in range(8)])
        self.assertEqual(sum(s for _, _, s in wrong), sum(s for _, _, s in LAYOUT))
        f = hotfix.fit(wrong, self.f.overlap(), TUNED)
        self.assertEqual(f.whole, 1.0)
        self.assertFalse(f.ok)

    def test_the_amount_rule(self):
        self.assertTrue(hotfix._agrees('ReagentCount_0', 2, '4', TUNED), 'Dreamstaff: Small Radiant Shard 4 -> 2')
        self.assertTrue(hotfix._agrees('ReagentCount_5', 0, '2', TUNED), 'a material removed with an amount of 0')
        self.assertFalse(hotfix._agrees('ReagentCount_6', 3, '0', TUNED), 'an amount where the table has no material')
        self.assertFalse(hotfix._agrees('ReagentCount_0', 4 + (2 << 16), '4', TUNED), 'two amounts read as one')
        self.assertFalse(hotfix._agrees('ReagentCount_0', 1e-44, '4', TUNED), 'a 4-byte float of small amounts')
        self.assertFalse(hotfix._agrees('Reagent_0', 3000, '2001', TUNED), 'materials are compared by value')

    def test_the_seed_layout_is_shipped_and_used(self):
        lay, build = hotfix._saved_layout(hotfix.SEED_LAYOUTS['SpellReagents'])
        self.assertIsNone(build, 'labelled as the seed, not as a build')
        self.assertEqual(len(lay), 33)
        self.assertEqual(sum(s for _, _, s in lay), 76, 'the record size in the real cache')
        h = hotfix.load_table_hotfixes('SpellReagents', self.f.cache, self.f.csv, Path(self.d.name) / 'x.json',
                                       earlier_layouts=[hotfix.SEED_LAYOUTS['SpellReagents']])
        self.assertEqual((h.inferred, h.layout_source), (False, 'the seed in the repository'))

    def test_one_cache_read_serves_both_tables(self):
        cache = hotfix.read_cache(self.f.cache)
        h = hotfix.load_table_hotfixes('SpellReagents', Path('not read'), self.f.csv, cache=cache)
        self.assertEqual(len(h.rows), 61)
        items = hotfix.load_item_hotfixes(Path('not read'), self.f.csv, cache=cache)
        self.assertEqual((items.rows, items.layout_source), ({}, 'nothing sent for this table'))


class OverlayTests(unittest.TestCase):
    def gd(self):
        gd = GameData(build='test')
        gd.recipes = [Recipe(spell_id=1249064, name='Dreamstaff', profession='Enchanting', skill_line=333,
                             product_id=1, product_count=1, reagents=[(11178, 4), (11177, 4), (249430, 4)],
                             trivial_low=0, trivial_high=0, min_rank=1),
                      Recipe(spell_id=1317270, name='Unsanctified Grenade', profession='Engineering', skill_line=202,
                             product_id=2, product_count=1, reagents=[(9999, 1), (12655, 2), (18943, 3)],
                             trivial_low=0, trivial_high=0, min_rank=1),
                      Recipe(spell_id=7, name='Unchanged', profession='Tailoring', skill_line=197, product_id=3,
                             product_count=1, reagents=[(2996, 2)], trivial_low=0, trivial_high=0, min_rank=1)]
        return gd

    ROWS = {1: {'SpellID': 1249064, 'Reagent_0': 11178, 'Reagent_1': 11177, 'Reagent_2': 249430,
                'ReagentCount_0': 4, 'ReagentCount_1': 2, 'ReagentCount_2': 2},
            2: {'SpellID': 1317270, 'Reagent_0': 9999, 'Reagent_1': 12359, 'Reagent_2': 18943,
                'ReagentCount_0': 1, 'ReagentCount_1': 1, 'ReagentCount_2': 3},
            3: {'SpellID': 7, 'Reagent_0': 2996, 'ReagentCount_0': 2},
            4: {'SpellID': 555, 'Reagent_0': 1, 'ReagentCount_0': 1}}

    def test_the_server_materials_replace_the_game_files(self):
        gd = self.gd()
        counts = gamedata.apply_reagent_hotfixes(gd, self.ROWS)
        staff, grenade, same = gd.recipes
        self.assertEqual(staff.reagents, [(11178, 4), (11177, 2), (249430, 2)])
        self.assertEqual(staff.client_reagents, [(11178, 4), (11177, 4), (249430, 4)])
        self.assertEqual(grenade.reagents, [(9999, 1), (12359, 1), (18943, 3)])
        self.assertIsNone(same.client_reagents, 'sent but the same: nothing to show')
        self.assertEqual((len(counts['changed']), counts['same'], counts['not_recipes'], gd.hotfix_recipes), (2, 1, 1, 2))

    def test_applying_again_starts_from_the_game_files(self):
        gd = self.gd()
        gamedata.apply_reagent_hotfixes(gd, self.ROWS)
        gamedata.apply_reagent_hotfixes(gd, self.ROWS)
        self.assertEqual(gd.recipes[0].client_reagents, [(11178, 4), (11177, 4), (249430, 4)], 'never stacks')
        gamedata.apply_reagent_hotfixes(gd, {})
        self.assertEqual(gd.recipes[0].reagents, [(11178, 4), (11177, 4), (249430, 4)])
        self.assertIsNone(gd.recipes[0].client_reagents)
        self.assertEqual(gd.hotfix_recipes, 0)

    def test_an_amount_of_zero_removes_the_material(self):
        self.assertEqual(gamedata.reagent_list({'Reagent_0': 5, 'ReagentCount_0': 3, 'Reagent_1': 11082,
                                                'ReagentCount_1': 0}), [(5, 3)])

    def test_material_changes(self):
        # Dreamstaff (9 Dec): Small Radiant Shard 4 -> 2, Magenta Dye 4 -> 2; Unsanctified Grenade: a swap
        self.assertEqual(gamedata.material_changes([(11178, 4), (11177, 4), (249430, 4)],
                                                   [(11178, 4), (11177, 2), (249430, 2)]),
                         [(11177, 4, 2), (249430, 4, 2)])
        self.assertEqual(gamedata.material_changes([(9999, 1), (12655, 2)], [(9999, 1), (12359, 1)]),
                         [(12655, 2, 0), (12359, 0, 1)])


class CraftRowTests(unittest.TestCase):
    def test_the_row_is_costed_with_the_server_materials_and_says_so(self):
        r = Recipe(spell_id=500, name='Transmute', profession='Cooking', skill_line=185, product_id=PRODUCT,
                   product_count=1, reagents=[(FISH, 1)], trivial_low=140, trivial_high=180, min_rank=1,
                   client_reagents=[(FISH, 3)])
        prices = {FISH: {'numAuctions': 3, 'minBuyout': 100, 'marketValue': 100, 'regionSoldPerDay': 500},
                  PRODUCT: {'numAuctions': 5, 'minBuyout': 1000, 'marketValue': 1000, 'regionSoldPerDay': 50,
                            'regionSalePercent': 0.6}}
        row = next(o for o in Engine(make_world(prices, [r]), dict(SETTINGS, gold=100)).crafts() if o.key == 'craft:500')
        self.assertEqual(row.cost_unit, 100, 'one fish, not the game files\' three')
        self.assertIn('server_mats', row.flags)
        self.assertEqual(row.detail['server_mats'], [{'item_id': FISH, 'name': 'Raw Spotted Yellowtail',
                                                      'before': 3, 'now': 1}])
        r.client_reagents = None
        row = next(o for o in Engine(make_world(prices, [r]), dict(SETTINGS, gold=100)).crafts() if o.key == 'craft:500')
        self.assertNotIn('server_mats', row.flags)
        self.assertIsNone(row.detail['server_mats'])


class DataHealthTests(unittest.TestCase):
    def engine(self):
        price = {11177: 300, 249430: 5000, 12655: 20000, 12359: 900}
        return SimpleNamespace(name=lambda m: {11177: 'Small Radiant Shard', 249430: 'Magenta Dye',
                                               12655: 'Enchanted Thorium Bar', 12359: 'Thorium Bar'}.get(m, str(m)),
                               cheapest=lambda m: SimpleNamespace(value=price[m]) if m in price else None)

    def test_lists_the_changed_recipes_biggest_cut_first(self):
        gd = OverlayTests().gd()
        world = SimpleNamespace(gamedata=gd, status={'hotfix_recipes': SimpleNamespace(status='ok', note='')},
                                recipe_hotfix_info={'changed': [
                                    (1249064, [(11177, 4), (249430, 4)], [(11177, 2), (249430, 2)]),
                                    (1317270, [(12655, 2)], [(12359, 1)])]})
        c = audit.recipe_hotfix_check(world, self.engine())
        self.assertEqual(c['status'], 'pass')
        self.assertIn('2 recipes are costed with the materials the Forever server sent', c['detail'])
        self.assertEqual(c['examples'][0], 'Unsanctified Grenade: Enchanted Thorium Bar 2 → none, Thorium Bar none → 1 '
                                           '(costs 3g 91s 0c less at today\'s prices)')       # 40,000 - 900
        self.assertEqual(c['examples'][1], 'Dreamstaff: Small Radiant Shard 4 → 2, Magenta Dye 4 → 2 '
                                           '(costs 1g 6s 0c less at today\'s prices)')        # 2 x 300 + 2 x 5,000

    def test_a_second_source_confirms_or_warns(self):
        gd = OverlayTests().gd()
        changed = [(1249064, [(11177, 4)], [(11177, 2)]), (1317270, [(12655, 2)], [(12359, 1)])]
        fr = SimpleNamespace(recipes={1249064: {'reagents': [(11177, 2)]}, 1317270: {'reagents': [(12655, 2)]}})
        world = SimpleNamespace(gamedata=gd, forever_recipes=fr, recipe_hotfix_info={'changed': changed},
                                status={'hotfix_recipes': SimpleNamespace(status='ok', note='')})
        c = audit.recipe_hotfix_check(world, self.engine())
        self.assertEqual(c['status'], 'warn')
        self.assertIn('ForeverRecipes, a second source, lists the same materials for 1 of them and others for 1',
                      c['detail'])
        fr.recipes[1317270]['reagents'] = [(12359, 1)]
        c = audit.recipe_hotfix_check(world, self.engine())
        self.assertEqual(c['status'], 'pass')
        self.assertIn('lists the same materials for 2 of them.', c['detail'])

    def test_says_when_the_server_materials_are_not_used(self):
        world = SimpleNamespace(gamedata=GameData(build='t'), recipe_hotfix_info={},
                                status={'hotfix_recipes': SimpleNamespace(status='warn', note='layout does not fit')})
        c = audit.recipe_hotfix_check(world, self.engine())
        self.assertEqual((c['status'], c['detail']), ('warn', 'layout does not fit'))
        self.assertIsNone(audit.recipe_hotfix_check(SimpleNamespace(status={}), self.engine()))


class WorldLoaderTests(unittest.TestCase):
    """World._load_recipe_hotfixes: used only when the layout fits; a failure has its own Data health row."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        tmp = Path(self.d.name)
        self.folder = tmp / 'gamedata' / '1.60.1.71346'
        self.folder.mkdir(parents=True)
        self.f = Fixture(self.folder)
        patcher = mock.patch.object(gamedata, 'build_dir', lambda build: self.folder.parent / build)
        patcher.start()
        self.addCleanup(patcher.stop)

    def world(self):
        from wfm.world import World
        w = World.__new__(World)
        w.status, w.log = {}, lambda *a: None
        w.gamedata = GameData(build='1.60.1.71346')
        w.gamedata.recipes = [Recipe(spell_id=r['SpellID'], name=f'Recipe {rid}', profession='Tailoring',
                                     skill_line=197, product_id=1, product_count=1,
                                     reagents=gamedata.reagent_list(r), trivial_low=0, trivial_high=0, min_rank=1)
                              for rid, r in self.f.client.items()]
        return w

    def test_applies_the_server_materials(self):
        w = self.world()
        w._load_recipe_hotfixes(self.f.cache, hotfix.read_cache(self.f.cache))
        st = w.status['hotfix_recipes']
        self.assertEqual(st.status, 'ok')
        self.assertEqual(len(w.recipe_hotfix_info['changed']), 54)    # 60, less 6 sent unchanged
        self.assertEqual(w.recipe_hotfix_info['same'], 6)
        self.assertIn('54 recipes are costed with the materials the Forever server sent', st.note)
        self.assertIn('the seed in the repository', st.note)
        self.assertTrue((self.folder / 'spellreagents_hotfix_layout.json').exists())
        changed = next(r for r in w.gamedata.recipes if r.spell_id == 1249010)
        self.assertEqual(changed.reagents, gamedata.reagent_list(self.f.server[30010]))

    def test_a_layout_that_cannot_be_checked_leaves_the_game_files(self):
        rnd = random.Random(3)
        write_cache(self.f.cache, [(rid, bytes(rnd.randrange(256) for _ in range(76)), 1) for rid in self.f.client])
        w = self.world()
        before = [list(r.reagents) for r in w.gamedata.recipes]
        w._load_recipe_hotfixes(self.f.cache, hotfix.read_cache(self.f.cache))
        self.assertIn(w.status['hotfix_recipes'].status, ('warn', 'error'))
        self.assertIn('game files', w.status['hotfix_recipes'].note)
        self.assertEqual([r.reagents for r in w.gamedata.recipes], before)

    def test_no_cache_resets_to_the_game_files(self):
        w = self.world()
        w._load_recipe_hotfixes(self.f.cache, hotfix.read_cache(self.f.cache))
        w._load_recipe_hotfixes(None, None)
        self.assertEqual(w.gamedata.hotfix_recipes, 0)
        self.assertTrue(all(r.client_reagents is None for r in w.gamedata.recipes))
        self.assertEqual(w.status['hotfix_recipes'].status, 'missing')


if __name__ == '__main__':
    unittest.main()
