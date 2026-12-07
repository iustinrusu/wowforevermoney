"""Objects you open in the world (checklist B9): Shellfish Traps, Giant Clams, chests, dungeon crates.
wowhead_items.opened_objects reads what one opening gives from Wowhead Forever pages; Engine.object_spots makes one
row per object. Names, ids and counts are made up or rounded; rates are worked out by hand. Money in copper."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from wfm import markets, plan, questie, wowhead_items as wi
from wfm.engine import OBJECTS_PER_HOUR, Engine

SHELLFISH, PEARL, ORE, LINEN, SWISS = 13545, 4611, 2770, 2589, 414
TRAP, CLAM, VEIN, CHEST, CRATE, POOL, AMBER, RELIC = 176582, 2744, 1731, 106318, 176224, 693670, 656333, 153556
DESOLACE, STV, ELWYNN, DIRE_MAUL, DM_NORTH = 405, 33, 12, 2557, 10022


def row(i, count, outof, **kw):
    return {'id': i, 'count': count, 'outof': outof, **kw}


def page(name, tabs, read='2026-12-01'):
    return {'name': name, 'url': 'https://www.wowhead.com/forever/item=1', 'read': read, 'tabs': tabs}


def contained_in(*rows_):
    return {'contained-in-object': {'kind': 'object', 'rows': list(rows_)}}


def pages():
    data, saved, problems = wi.merge({}, {
        # 1,251 of 1,484 Shellfish Trap openings gave Shellfish: 77% one, 23% two (Wowhead's stack spread)
        str(SHELLFISH): page('Shellfish', contained_in(row(TRAP, 1251, 1484, location=[DESOLACE], stack={'1': 77, '2': 23}))),
        str(PEARL): page('Blue Pearl', contained_in(row(CLAM, 190, 200, location=[STV]))),
        # Copper Ore: a vein (Mined from) and an amber chunk GatherLite calls ore; Linen Cloth from a chest
        str(ORE): page('Copper Ore', {'mined-from-object': {'kind': 'object', 'rows': [row(VEIN, 900, 1000)]},
                                      **contained_in(row(AMBER, 95, 100), row(CHEST, 60, 1000))}),
        str(LINEN): page('Linen Cloth', contained_in(row(CHEST, 200, 1000), row(POOL, 50, 100))),
        str(SWISS): page('Alterac Swiss', contained_in(row(CRATE, 50, 100, stack={'6': 100}), row(RELIC, 4, 16))),
    })
    assert len(saved) == 5 and not problems, problems
    return data


def world(prices=None):
    from tests.test_engine import item, make_world
    w = make_world(prices or {})
    gd = w.gamedata
    for iid, name, sell in ((SHELLFISH, 'Shellfish', 25), (PEARL, 'Blue Pearl', 50), (ORE, 'Copper Ore', 5),
                            (LINEN, 'Linen Cloth', 13), (SWISS, 'Alterac Swiss', 10)):
        gd.items[iid] = item(iid, name, sell=sell)
    gd.zones.update({DESOLACE: 'Desolace', STV: 'Stranglethorn Vale', ELWYNN: 'Elwynn Forest', DIRE_MAUL: 'Dire Maul'})
    gd.zone_continent.update({DESOLACE: 1, STV: 0, ELWYNN: 0, DIRE_MAUL: 429})          # 429: Dire Maul's map
    w.questie.objects.update({
        TRAP: {'name': 'Shellfish Trap', 'spawns': {DESOLACE: [[50, 50]] * 11}, 'zoneID': DESOLACE},
        CLAM: {'name': 'Giant Clam', 'spawns': {STV: [[20, 30]] * 41}, 'zoneID': STV},
        VEIN: {'name': 'Copper Vein', 'spawns': {ELWYNN: [[1, 1]] * 30}, 'zoneID': ELWYNN},
        AMBER: {'name': 'Large Chunk of Amber', 'spawns': {ELWYNN: [[1, 1]] * 5}, 'zoneID': ELWYNN},
        CHEST: {'name': 'Battered Chest', 'spawns': {ELWYNN: [[1, 1]] * 41}, 'zoneID': ELWYNN},
        POOL: {'name': 'Strange Debris', 'spawns': {ELWYNN: [[1, 1]]}, 'zoneID': ELWYNN},
        # QuestieDB files it under its own id for Dire Maul North, which the game's AreaTable doesn't have
        CRATE: {'name': 'Supply Crate', 'spawns': {DM_NORTH: [[-1, -1]]}, 'zoneID': DIRE_MAUL},
        RELIC: {'name': 'Thaurissan Relic', 'spawns': {DESOLACE: [[1, 1]] * 28}, 'zoneID': DESOLACE},
    })
    w.questie.parent_zones = {DM_NORTH: DIRE_MAUL}
    w.gatherlite = {'types': {AMBER: 'ore', CHEST: 'container', CLAM: 'container'}}
    w.forever_pages = pages()
    return w


def engine(w=None, **settings):
    from tests.test_engine import SETTINGS
    return Engine(w or world(), {**SETTINGS, 'level': 60, **settings})


def rows(e):
    return {o.detail['object']: o for o in e.object_spots({})}


class OpenedObjectsTests(unittest.TestCase):
    def test_only_contained_in_tabs_and_own_contains_tabs_count(self):
        found = wi.opened_objects(pages())
        self.assertNotIn(VEIN, found)                       # "Mined from": a node, the Mining rows have it
        self.assertAlmostEqual(found[TRAP]['items'][SHELLFISH], 1251 / 1484 * 1.23)
        self.assertEqual(found[TRAP]['counts'][SHELLFISH], (1251, 1484))
        self.assertFalse(found[TRAP]['complete'])           # the trap's own page is not read: a floor
        self.assertEqual(found[CHEST]['items'], {ORE: 0.06, LINEN: 0.2})
        # the object's own page: every item it gives, and a Fishing tab is a pool's, not an opening's
        data, _, _ = wi.merge(pages(), {f'object={TRAP}': page('Shellfish Trap', {
            'contains': {'kind': 'item', 'rows': [row(SHELLFISH, 1700, 2000), row(PEARL, 20, 2000)]}})})
        data, _, _ = wi.merge(data, {f'object={POOL}': page('Strange Debris', {
            'fishing': {'kind': 'item', 'rows': [row(LINEN, 80, 100)]}})})
        found = wi.opened_objects(data)
        self.assertTrue(found[TRAP]['complete'])
        self.assertAlmostEqual(found[TRAP]['items'][PEARL], 0.01)
        self.assertAlmostEqual(found[POOL]['items'][LINEN], 0.5)     # only the item page's row: still a pool by name


class ObjectRowTests(unittest.TestCase):
    def test_a_trap_at_fixed_spots_earns_by_the_hour(self):
        e = engine()
        trap = rows(e)[TRAP]
        self.assertEqual(e.fish_value(SHELLFISH, {}), 25)                     # a vendor's price: no market limit
        per_open = 1251 / 1484 * 1.23                                          # 1.037 Shellfish an opening
        self.assertEqual(trap.profit_unit, int(per_open * 25))                 # 25c an opening
        self.assertEqual(trap.gph, int(per_open * 25 * OBJECTS_PER_HOUR))     # 30 openings an hour: 7s 77c
        self.assertEqual(trap.title, 'Open Shellfish Trap in Desolace')
        self.assertEqual(trap.kind, 'object_spot')
        self.assertEqual(set(trap.flags), {'wowhead_forever', 'contents_partial', 'assumed_object_rate'})
        self.assertEqual(trap.detail['zones'], [{'zone_id': DESOLACE, 'zone': 'Desolace', 'spawns': 11, 'dungeon': False}])
        self.assertEqual(trap.detail['contents'][0]['count'], 1251)
        self.assertAlmostEqual(trap.detail['contents'][0]['per_hour'], round(per_open * 30, 2))
        self.assertTrue(Engine._hourly_ok(trap))
        # the openings-an-hour setting, never your logged time
        self.assertEqual(rows(engine(objects_per_hour=60))[TRAP].gph, int(per_open * 25 * 60))

    def test_an_hours_loot_beyond_the_market_counts_at_the_next_price(self):
        # Blue Pearl: 50c from a vendor, 25s on the AH, but the region buys only 10 a day (your share: 2)
        price = {'minBuyout': 2500, 'marketValue': 2500, 'numAuctions': 20, 'regionMarketValue': 2500,
                 'regionSale': 2500, 'regionSoldPerDay': 10, 'regionSalePercent': 0.5}
        e = engine(world({PEARL: price}))
        clam = rows(e)[CLAM]
        per_open = 190 / 200
        self.assertEqual(clam.profit_unit, int(per_open * e.loot_worth(PEARL, {}, per_open, OBJECTS_PER_HOUR)))
        # 28.5 pearls an hour, 2 sell at the AH price, the rest go to a vendor: far under the AH price
        self.assertLess(e.loot_worth(PEARL, {}, per_open, OBJECTS_PER_HOUR), e.loot_worth(PEARL, {}, per_open, 1) / 5)

    def test_a_chest_has_a_value_per_opening_only(self):
        e = engine()
        chest = rows(e)[CHEST]
        self.assertIsNone(chest.gph)                                           # random spots, a few at a time
        self.assertEqual(chest.profit_unit, int(0.06 * 5 + 0.2 * 13))          # 2c: ore and linen at vendor prices
        self.assertIn('random_spawns', chest.flags)
        self.assertNotIn('assumed_object_rate', chest.flags)
        self.assertEqual(chest.detail['what'], 'chest')
        self.assertFalse(Engine._hourly_ok(chest))

    def test_a_dungeon_object_under_a_wing_id_is_in_its_dungeon(self):
        crate = rows(engine())[CRATE]
        self.assertEqual(crate.title, 'Open Supply Crate in Dire Maul')        # 10022 -> Dire Maul (QuestieDB's table)
        self.assertIsNone(crate.gph)
        self.assertIn('dungeon', crate.flags)
        self.assertEqual(crate.profit_unit, int(0.5 * 6 * 10))                  # half the openings gave a stack of 6

    def test_nodes_and_pools_are_not_object_rows(self):
        found = rows(engine())
        self.assertNotIn(VEIN, found)            # Mined from: a node
        self.assertNotIn(AMBER, found)           # GatherLite types it as ore (and its name says Chunk)
        self.assertNotIn(POOL, found)            # Strange Debris: a fishing pool by name

    def test_a_small_sample_or_a_zone_far_above_you_stays_out_of_top_picks(self):
        relic = rows(engine())[RELIC]
        self.assertIn('small_sample', relic.flags)                             # 16 openings
        self.assertIsNotNone(relic.gph)
        self.assertFalse(Engine._hourly_ok(relic))
        e = engine(level=20)
        e.zone_level = lambda z: 35.0 if z == DESOLACE else None
        trap = rows(e)[TRAP]
        self.assertFalse(trap.doable)
        self.assertIn('zone_above_you', trap.flags)
        self.assertEqual(trap.needs, 'Level 32+ (most mobs here are level 35+; you are 20)')

    def test_rows_reach_the_run_markets_and_the_plan(self):
        e = engine()
        res = e.run()
        trap = next(o for o in res['opportunities'] if o.key == f'object:{TRAP}')
        self.assertGreater(trap.score, 0)                                     # ranked by gold an hour
        chest = next(o for o in res['opportunities'] if o.key == f'object:{CHEST}')
        self.assertEqual(chest.score, 0)
        way = markets.ways_in(trap)
        self.assertEqual((way['kind'], way['per'], way['value']), ('opening objects', 'an hour', trap.gph))
        step = plan.farm(trap)
        self.assertIn('30 openings an hour', step['why'])
        self.assertEqual(e.gather_rates([trap])[SHELLFISH]['per_hour'], trap.detail['contents'][0]['per_open'] * 30)

    def test_no_pages_no_rows(self):
        w = world()
        w.forever_pages = {}
        self.assertEqual(engine(w).object_spots({}), [])


class ParentZoneTests(unittest.TestCase):
    def test_reads_questiedbs_sub_zone_table(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'subZoneToParentZone.lua'
            f.write_text('ZoneDB.private.subZoneToParentZoneOverride = [[return {\n'
                         '    [1585] = 1584, -- Blackrock Depths - Shadowforge City -> Blackrock Depths\n'
                         '    [10022] = 2557, -- Dire Maul - Gordok Commons (fake ID for Dire Maul North)\n'
                         '    [12] = 12,\n}]]\n', encoding='utf-8')
            self.assertEqual(questie.load_parent_zones(f), {1585: 1584, 10022: 2557})
            self.assertEqual(questie.load_parent_zones(Path(d) / 'missing.lua'), {})


if __name__ == '__main__':
    unittest.main()
