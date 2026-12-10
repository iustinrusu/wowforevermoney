"""Recipe finder (recipefinder.py, strategy item 6), worked out by hand with a stand-in engine."""
import unittest
from types import SimpleNamespace

from wfm import recipefinder

NO_SOURCES = {'automatic': False, 'trainers': [], 'items': [], 'sold_by': [], 'dropped_by': [], 'other_drops': [],
              'quests': [], 'tradeable': None, 'fee': None, 'fee_skill': None, 'trainer_count': 0}


def recipe(spell, name, product, prof='Leatherworking', **kw):
    return SimpleNamespace(spell_id=spell, name=name, product_id=product, profession=prof, reagents=[(1, 1)],
                           tool_id=kw.get('tool', 0), use_item=kw.get('use', 0))


def opp(kind, key, item, daily, spell=None, payback=None, flags=(), doable=True, needs=''):
    return SimpleNamespace(kind=kind, key=key, item_id=item, daily=daily, profit_unit=daily, doable=doable, needs=needs,
                           flags=list(flags), detail={'recipe_spell': spell, 'learn_payback': payback}, title=key)


def engine(recipes, sources, known=(set(), set()), automatic=()):
    items = {100: 'Devilsaur Leggings', 101: 'Greater Fire Protection Potion', 102: 'Rugged Armor Kit',
             103: 'Salt Shaker', 104: 'Tanning Rack', 105: 'Hidden Thing', 200: 'Pattern: Devilsaur Leggings',
             201: 'Recipe: Greater Fire Protection Potion'}
    gd = SimpleNamespace(recipes=recipes, items={i: SimpleNamespace(name=n, quality=2) for i, n in items.items()},
                         zones={33: 'Stranglethorn Vale', 1584: 'Blackrock Depths'})
    return SimpleNamespace(
        gd=gd, q=SimpleNamespace(npcs={9024: {'name': 'Pyromancer Loregrain'}, 689: {'name': 'Crystal Spine Basilisk'}}),
        w=SimpleNamespace(forever_recipes=SimpleNamespace(automatic=set(automatic), npcs={})),
        su=SimpleNamespace(thresholds={1: (290,), 2: (275,), 3: (250,), 5: (1,)}, level_required={1: 55}),
        recipe_sources=lambda r: {**NO_SOURCES, **sources.get(r.spell_id, {})},
        known_recipes=lambda: known, name=lambda i: items.get(i, f'Item {i}'),
        required_skill=lambda r: (290, True) if r.spell_id == 1 else (100, False))


class RecipeFinderTests(unittest.TestCase):
    def test_wowhead_forever_drops_and_world_drops(self):
        pages = {'items': {'201': {'read': '2026-11-27', 'tabs': {'dropped-by': {'rows': [
            {'id': 689, 'count': 1, 'outof': 42029, 'location': [33]},
            {'id': 9024, 'count': 249, 'outof': 1406, 'location': [1584]}]}}}}}
        name = lambda n: {9024: 'Pyromancer Loregrain', 689: 'Crystal Spine Basilisk'}[n]
        zone = lambda z: {33: 'Stranglethorn Vale', 1584: 'Blackrock Depths'}.get(z, '')
        d = recipefinder.forever_drops(pages, [201], name, zone)
        self.assertEqual([(m['name'], round(m['chance'], 4), m['kills'], m['zone']) for m in d['mobs']],
                         [('Pyromancer Loregrain', 0.1771, 1406, 'Blackrock Depths'),          # 249 of 1,406 kills
                          ('Crystal Spine Basilisk', 0.0, 42029, 'Stranglethorn Vale')])
        self.assertEqual((d['mob_count'], d['world'], d['read']), (2, False, '2026-11-27'))
        self.assertIsNone(recipefinder.forever_drops(pages, [999], name, zone))
        many = {'items': {'5': {'read': 'x', 'tabs': {'dropped-by': {'rows': [
            {'id': n, 'count': 1, 'outof': 1000, 'location': []} for n in range(10)]}}}}}
        w = recipefinder.forever_drops(many, [5], lambda n: f'Mob {n}', zone)
        self.assertEqual((w['mob_count'], w['world'], len(w['mobs'])), (10, True, 5))   # 10 mobs at 0.1%: world drop

    def test_every_way_cheapest_gold_first(self):
        src = {**NO_SOURCES, 'fee': 5000, 'fee_skill': 250, 'trainer_count': 4,
               'trainers': [{'npc': 1, 'name': 'Trainer'}],
               'sold_by': [{'npc': 2, 'name': 'Seller', 'zone': 'Desolace', 'item': 200, 'copper': 1600, 'limited': True,
                            'cost_text': '1600 copper'},
                           {'npc': 3, 'name': 'Quartermaster', 'item': 200, 'copper': None,
                            'cost_text': "40 Merchant's Favor"},
                           {'npc': 4, 'name': 'Unpriced', 'item': 200, 'copper': None, 'cost_text': None}],
               'items': [{'item_id': 200, 'name': 'Pattern', 'ah': {'cost': 900, 'source': 'lowest listing'}}],
               'dropped_by': [{'npc': 5, 'name': 'Bog Lurker', 'zone': 'Wetlands', 'chance': 0.21}],
               'other_drops': [{'name': 'Battered Chest'}], 'quests': [{'name': 'The Lost Pattern', 'level': 17}]}
        w = recipefinder.ways(src, None)
        self.assertEqual([(x['kind'], x['cost']) for x in w],
                         [('ah', 900), ('vendor', 1600), ('trainer', 5000), ('currency', None), ('vendor', None),
                          ('drop', None), ('container', None), ('quest', None)])
        self.assertEqual(w[5]['mobs'][0]['chance'], 0.0021)          # ForeverRecipes' 0.21% as a share
        self.assertFalse(w[5]['forever'])
        wh = {'mobs': [{'npc': 6, 'name': 'Read Mob', 'chance': 0.05}], 'mob_count': 1, 'world': False, 'read': 'r'}
        self.assertEqual([x['kind'] for x in recipefinder.ways(src, wh) if 'drop' in x['kind']], ['drop'])
        self.assertTrue(next(x for x in recipefinder.ways(src, wh) if x['kind'] == 'drop')['forever'])   # Wowhead first

    def test_build_skips_what_you_need_not_learn_and_rates_each_recipe(self):
        recipes = [recipe(1, 'Devilsaur Leggings', 100), recipe(2, 'Greater Fire Protection Potion', 101, 'Alchemy'),
                   recipe(3, 'Rugged Armor Kit', 102), recipe(4, 'Salt Shaker', 103, tool=103),
                   recipe(5, 'Tanning Rack', 104), recipe(6, 'Hidden Thing', 105)]          # 6: not verified
        sources = {1: {'items': [{'item_id': 200, 'name': 'Pattern: Devilsaur Leggings',
                                  'ah': {'cost': 50000, 'source': 'lowest listing'}}],
                       'sold_by': [{'npc': 2, 'name': 'Seller', 'item': 200, 'copper': 5000, 'limited': True,
                                    'cost_text': '5000 copper'}], 'tradeable': True},
                   2: {'dropped_by': [{'npc': 9, 'name': 'Mob', 'chance': 1.0}]}}
        opps = [opp('craft', 'craft:1', 100, 70000, 1, {'pays_back_days': 0.1, 'crafts': 0.2}, ['crowded']),
                opp('craft', 'craft_de:1', 100, 90000, 1, flags=['tsm_disenchant', 'hard_to_sell'], doable=False),
                opp('vendor_flip', 'vflip:200', 200, 27000),
                opp('craft', 'craft:2', 101, 17000, 2, doable=False, needs='Learn Alchemy')]
        eng = engine(recipes, sources, known=({3}, {'Leatherworking'}), automatic={5})
        rows = recipefinder.build(eng, opps, {101: {'phase': 'rising', 'now_sold': 164.0}}, {101: 'Molten Core'}, {})
        by = {r['spell']: r for r in rows}
        self.assertEqual(sorted(by), [1, 2, 3])          # the tool, the automatic and the unverified recipe left out
        d = by[1]
        self.assertEqual((d['cheapest'], d['how'], d['ah_vs_vendor']), ({'kind': 'vendor', 'cost': 5000}, 'vendor', 10.0))
        self.assertEqual(d['flip'], {'key': 'vflip:200', 'daily': 27000, 'profit_unit': 27000})
        # selling it (70g a day) over crafting and disenchanting it (90g, an estimate, needs an enchanter)
        self.assertEqual((d['craft']['key'], d['craft']['daily'], d['craft']['clean']), ('craft:1', 70000, True))
        self.assertEqual(d['craft']['pays_back_days'], 0.1)
        self.assertEqual((d['known'], d['skill'], d['skill_exact'], d['level']), (False, 290, True, 55))
        self.assertEqual(by[3]['known'], True)
        self.assertIsNone(by[2]['known'])                         # TSM lists no Alchemy recipes for you
        self.assertEqual((by[2]['how'], by[2]['cheapest']), ('drop', None))
        self.assertEqual(by[2]['ahead'], 'in WoW Classic its product sold most with Molten Core, the next phase '
                                         "(Classic history); its product's sales are rising in Forever (164 a day in "
                                         'the region)')
        self.assertEqual((by[3]['how'], by[3]['ways'], by[3]['ahead']), ('unknown', [], ''))
        self.assertEqual(len(recipefinder.build(eng, opps, {}, {}, {}, include_unverified=True)), 4)
        de_only = recipefinder.build(engine(recipes, sources), [opps[1]], {}, {}, {})[0]['craft']
        self.assertEqual((de_only['flags'], de_only['clean']), (['tsm_disenchant', 'hard_to_sell'], False))

    def test_page_filters_and_orders(self):
        rows = [
            {'spell': 1, 'profession': 'Leatherworking', 'known': False, 'how': 'vendor', 'ahead': '', 'skill': 290,
             'ways': [{'kind': 'vendor'}], 'cheapest': {'cost': 5000}, 'craft': {'daily': 90000, 'pays_back_days': 0.5}},
            {'spell': 2, 'profession': 'Alchemy', 'known': None, 'how': 'drop', 'ahead': 'rising', 'skill': 275,
             'ways': [{'kind': 'drop'}], 'cheapest': None, 'craft': {'daily': 17000, 'pays_back_days': None}},
            {'spell': 3, 'profession': 'Leatherworking', 'known': True, 'how': 'trainer', 'ahead': '', 'skill': 100,
             'ways': [{'kind': 'trainer'}, {'kind': 'quest'}], 'cheapest': {'cost': 900}, 'craft': None},
            {'spell': 4, 'profession': 'Tailoring', 'known': False, 'how': 'currency', 'ahead': 'x', 'skill': None,
             'ways': [{'kind': 'currency'}], 'cheapest': None, 'craft': {'daily': 40000, 'pays_back_days': 0.1}},
            {'spell': 5, 'profession': 'Tailoring', 'known': False, 'how': 'ah', 'ahead': '', 'skill': 1,
             'ways': [{'kind': 'ah'}], 'cheapest': {'cost': 100},
             'craft': {'daily': 500000, 'pays_back_days': None, 'clean': False}},     # a problem: after the clean ones
        ]
        for r in rows[:4]:
            if r['craft']:
                r['craft']['clean'] = True
        spells = lambda p: [r['spell'] for r in p['rows']]
        self.assertEqual(spells(recipefinder.page(rows)), [1, 4, 2, 5])              # you know 3; best clean craft first
        self.assertEqual(spells(recipefinder.page(rows, learn='all', sort='cheap')), [5, 3, 1, 2, 4])
        self.assertEqual(spells(recipefinder.page(rows, sort='payback')), [4, 1, 2, 5])
        self.assertEqual(spells(recipefinder.page(rows, learn='all', sort='skill')), [5, 3, 2, 1, 4])
        self.assertEqual(spells(recipefinder.page(rows, 'Leatherworking', 'all')), [1, 3])
        self.assertEqual(spells(recipefinder.page(rows, how='gold', learn='all')), [1, 5, 3])    # no craft row: last
        self.assertEqual(spells(recipefinder.page(rows, how='drop')), [2])
        self.assertEqual(spells(recipefinder.page(rows, how='quest', learn='all')), [3])
        self.assertEqual(spells(recipefinder.page(rows, how='currency')), [4])
        p = recipefinder.page(rows, ahead=True)
        self.assertEqual((spells(p), p['total'], p['all'], p['ahead']), ([4, 2], 2, 5, 2))
        self.assertEqual(p['professions'], ['Alchemy', 'Leatherworking', 'Tailoring'])


if __name__ == '__main__':
    unittest.main()
