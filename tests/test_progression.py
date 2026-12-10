"""Server phase tracker (progression.py, strategy item 4), worked out by hand."""
import json
import tempfile
import unittest
from pathlib import Path

from wfm import demand, progression
from wfm.gamedata import Item

TODAY = 1000


def item(iid, name, level=60):
    return Item(id=iid, name=name, quality=1, item_level=level, req_level=0, sell_price=0, buy_price=0, stack=20,
                class_id=7, subclass_id=0, bonding=0)


CURATED = {'server_phases': {'phases': [
    {'key': 'first_60s', 'name': 'Many players at 60', 'classic': 'Pre-raid gear rose.',
     'items': [{'id': 1, 'name': 'Devilsaur Leather', 'note': 'Devilsaur set.'}]},
    {'key': 'mc_ony', 'name': 'Molten Core and Onyxia', 'classic': 'Fire resistance sold.',
     'drops': [{'id': 10, 'name': 'Fiery Core'}, {'id': 11, 'name': 'Lava Core'}],
     'items': [{'id': 2, 'name': 'Greater Fire Protection Potion', 'note': 'Fire resistance.'},
               {'id': 3, 'name': 'Wrong Name', 'note': 'dropped'}]},
    {'key': 'bwl', 'name': 'Blackwing Lair', 'classic': 'Onyxia Scale Cloak.',
     'drops': [{'id': 12, 'name': 'Elementium Ore'}], 'items': []},
]}}
ITEMS = {1: item(1, 'Devilsaur Leather'), 2: item(2, 'Greater Fire Protection Potion'), 3: item(3, 'Something Else'),
         10: item(10, 'Fiery Core'), 11: item(11, 'Lava Core'), 12: item(12, 'Elementium Ore'),
         20: item(20, 'Linen Cloth', 10), 21: item(21, 'Runecloth', 55)}


def week(sold, price, days):
    return {d: (float(sold), price) for d in days}


def market(low_then, high_then, low_now, high_now):
    """Two goods: Linen (item level 10) and Runecloth (55), 1g each; sold a day 3-4 weeks back and in the last week."""
    then, now = range(973, 980), range(994, 1001)
    return {20: {**week(low_then, 10000, then), **week(low_now, 10000, now)},
            21: {**week(high_then, 10000, then), **week(high_now, 10000, now)}}


class ProgressionTests(unittest.TestCase):
    def test_names_are_checked(self):
        phases, dropped = progression.load(CURATED, ITEMS)
        self.assertEqual([e['id'] for e in phases[1]['items']], [2])
        self.assertEqual(dropped, [{'id': 3, 'expected': 'Wrong Name', 'found': 'Something Else'}])

    def test_the_endgame_share_decides_levelling_or_many_at_60(self):
        phases, _ = progression.load(CURATED, ITEMS)
        days_of = market(60, 40, 40, 60)       # level 55+ goods: 40% of the gold traded then, 60% now
        ctx = demand.context(days_of)
        est = progression.estimate(phases, {}, days_of, ITEMS, ctx)
        self.assertEqual((est['stage'], est['next'], est['next_name']), ('first_60s', 'mc_ony', 'Molten Core and Onyxia'))
        self.assertAlmostEqual(est['endgame_now']['share'], 0.6)
        self.assertAlmostEqual(est['endgame_then']['share'], 0.4)
        self.assertEqual(est['why'][0], 'No drop of Molten Core and Onyxia or Blackwing Lair sells 1 or more a day in '
                                        'the region, so guilds are not running them yet.')
        self.assertEqual(est['why'][1], 'Goods of item level 55 and up take 60% of the gold the region trades a day, '
                                        'up from 40% in the week to 6 Sep; 50% or more counts as many players at 60.')
        low = progression.estimate(phases, {}, market(60, 40, 55, 45), ITEMS, demand.context(market(60, 40, 55, 45)))
        self.assertEqual((low['stage'], low['next']), ('levelling', 'first_60s'))         # 45%: still levelling

    def test_a_raids_drops_selling_means_guilds_run_it(self):
        phases, _ = progression.load(CURATED, ITEMS)
        days_of = market(60, 40, 55, 45)
        prices = {10: {'regionSoldPerDay': 0.4, 'numAuctions': 3}, 11: {'regionSoldPerDay': 2.5}}
        est = progression.estimate(phases, prices, days_of, ITEMS, demand.context(days_of))
        self.assertEqual((est['stage'], est['stage_name'], est['next']), ('mc_ony', 'Molten Core and Onyxia', 'bwl'))
        self.assertEqual(est['why'][0], 'Raid drops trade on the auction house: Molten Core and Onyxia (Lava Core 2 a '
                                        'day). Guilds are running it.')
        mc = est['raids'][0]
        self.assertEqual([(d['name'], d['sold_per_day'], d['listed'], d['in_tsm']) for d in mc['drops']],
                         [('Fiery Core', 0.4, 3, True), ('Lava Core', 2.5, 0, True)])
        self.assertFalse(est['raids'][1]['run'])
        both = progression.estimate(phases, {**prices, 12: {'regionSoldPerDay': 1.0}}, days_of, ITEMS, None)
        self.assertEqual((both['stage'], both['next']), ('bwl', None))        # the latest raid run; nothing after

    def test_build_lists_the_phases_items_with_forever_data(self):
        days_of = {**market(60, 40, 40, 60), 2: {**week(10, 14000, range(973, 980)), **week(160, 14000, range(994, 1001))}}
        prices = {2: {'regionSoldPerDay': 464.0, 'regionSale': 14000, 'numAuctions': 37}}
        out = progression.build(CURATED, ITEMS, prices, days_of, demand.context(days_of),
                                {2: {'sources': ['made by Alchemy'], 'ways': [{'kind': 'craft'}], 'yours': True}})
        self.assertEqual([r['name'] for r in out['now_items']], ['Devilsaur Leather'])
        g = out['next_items'][0]
        self.assertEqual((g['name'], g['sold_per_day'], g['price'], g['listed'], g['sources'], g['yours']),
                         ('Greater Fire Protection Potion', 464.0, 14000, 37, ['made by Alchemy'], True))
        self.assertEqual(g['demand']['vs_then']['trend'], 'up')       # 10 -> 160 a day
        self.assertEqual((out['now_classic'], out['next_classic']), ('Pre-raid gear rose.', 'Fire resistance sold.'))
        self.assertEqual(len(out['dropped']), 1)

    def test_alerts_on_a_new_stage_and_on_next_phase_items_rising(self):
        est = {'stage': 'mc_ony', 'stage_name': 'Molten Core and Onyxia', 'next_name': 'Blackwing Lair',
               'why': ['Raid drops trade on the auction house: Molten Core and Onyxia (Lava Core 2 a day).']}
        rising = {7: {'phase': 'rising', 'now_sold': 1234.0}, 8: {'phase': 'rising', 'now_sold': 5.0}}
        names = lambda i: f'Item {i}'
        ev = progression.events('first_60s', est, {7, 8}, {7: 'at_peak', 8: 'rising'}, rising, names, 9)
        self.assertEqual([(e['type'], e['item_id'], e['important']) for e in ev],
                         [('server_phase', None, True), ('prepare', 7, False)])     # 8 was rising already
        self.assertEqual(ev[0]['text'], 'Server phase: now Molten Core and Onyxia. Raid drops trade on the auction '
                                        'house: Molten Core and Onyxia (Lava Core 2 a day).')
        self.assertEqual(ev[1]['text'], 'Item 7: sales started rising (1,234 a day in the region). In WoW Classic it '
                                        'sold most with Blackwing Lair, the next phase: get ready.')
        self.assertEqual(progression.events('mc_ony', est, {7}, None, rising, names, 9), [])   # first run, same stage
        self.assertEqual(len(progression.events(None, est, set(), {}, rising, names, 9)), 0)    # no stage seen before

    def test_the_last_stage_is_kept_across_restarts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'state.json'
            self.assertEqual(progression.load_state(path), {})
            progression.save_state('first_60s', path)
            self.assertEqual(progression.load_state(path)['stage'], 'first_60s')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['stage'], 'first_60s')

    def test_the_shipped_list_matches_the_item_names(self):
        data = json.loads((Path(__file__).resolve().parent.parent / 'data' / 'investments.json').read_text(encoding='utf-8'))
        phases = data['server_phases']['phases']
        self.assertEqual([p['key'] for p in phases], ['first_60s', 'mc_ony', 'bwl', 'zg', 'aq', 'naxx'])
        for p in phases:
            self.assertTrue(p['classic'] and p['name'])
            for e in p.get('items', []) + p.get('drops', []):
                self.assertEqual(set(e) - {'id', 'name', 'note'}, set())
            self.assertEqual(bool(p.get('drops')), p['key'] != 'first_60s')     # every raid has its own drops


if __name__ == '__main__':
    unittest.main()
