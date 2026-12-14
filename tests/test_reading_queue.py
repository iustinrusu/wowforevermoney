"""The Wowhead reading queue (the user, 2026-11-20: "start with reading high interest, high level items and mobs first"):
items and mobs together, by the gold a day the app can't see yet, high levels first. Hand-worked numbers."""
import unittest
from types import SimpleNamespace

from tests.test_engine import MAT_AH, SETTINGS, make_world
from wfm import coverage
from wfm.engine import Engine

OPEN, DUNGEON = 361, 2017                  # Felwood; Stratholme (map 329: a dungeon)
FARM, RARE, READ, SHOWN = 900, 901, 902, 903


def spawns(zone, n):
    return {zone: [[10.0 + i, 20.0] for i in range(n)]}


def engine():
    w = make_world({MAT_AH: {'numAuctions': 50, 'minBuyout': 1000, 'marketValue': 1000, 'regionSale': 1000,
                             'regionSoldPerDay': 500}})
    w.gamedata.items[MAT_AH].item_level = 60
    w.gamedata.zone_continent = {OPEN: 1, DUNGEON: 329}
    w.gamedata.zones = {OPEN: 'Felwood', DUNGEON: 'Stratholme'}
    for npc, name, n in ((FARM, 'Toxic Thing', 20), (RARE, 'Named Croc', 1), (READ, 'Read Already', 20),
                         (SHOWN, 'Partly Known', 20)):
        w.questie.npcs[npc] = {'name': name, 'minLevel': 59, 'maxLevel': 60, 'spawns': spawns(OPEN, n)}
    return Engine(w, dict(SETTINGS, level=60, kills_per_hour=60))


# each mob: 0.5 Raw Meat a kill (worth 950 after the cut, the AH takes 100 a day at 20%), level 60, typical health
CREATURES = {str(n): {'name': 'x', 'levels': [59, 60], 'type': 7, 'health': 3960, 'coins': 0, 'items': {str(MAT_AH): 0.5}}
             for n in (FARM, RARE, READ, SHOWN)}


class ReadingQueueTests(unittest.TestCase):
    def queue(self, items=()):
        e = engine()
        shown = SimpleNamespace(kind='mob_spot', gph=10000, detail={'npc': SHOWN})       # 1g an hour known now
        return coverage.reading_queue(e, [shown], CREATURES, {}, {READ}, list(items), 0.2)

    def test_mobs_by_gold_the_app_cant_see(self):
        q = self.queue()
        ids = [r['id'] for r in q]
        self.assertNotIn(READ, ids)            # its own page is read
        self.assertNotIn(RARE, ids)            # one spawn point: a rare or named mob, not a farm
        # an hour: 60 kills (typical health at 60) x 0.5 = 30 meat, all within the 100 a day the AH takes: 950 each
        farm = next(r for r in q if r['id'] == FARM)
        self.assertEqual(farm['gold'], 30 * 950)
        shown = next(r for r in q if r['id'] == SHOWN)
        self.assertEqual(shown['gold'], 30 * 950 - 10000)          # minus what Forever data shows already
        self.assertEqual(ids[:2], [FARM, SHOWN])
        self.assertIn('the WoW Classic table suggests about 2.9g an hour from steady drops (mostly Raw Meat)', farm['text'])

    def test_a_mob_in_the_way_at_a_farm_area_moves_up(self):
        e = engine()
        area = SimpleNamespace(kind='farm_area', title='Farm Felwood around 30, 40: Something', key='area:361:30:40',
                               detail={'steady_gph': 150000, 'others': [{'npc': SHOWN, 'name': 'Partly Known', 'points': 6}]})
        shown = SimpleNamespace(kind='mob_spot', gph=5000, detail={'npc': SHOWN})          # 50s an hour known now
        q = coverage.reading_queue(e, [shown, area], CREATURES, {}, {READ}, [], 0.2)
        r = next(r for r in q if r['id'] == SHOWN)
        self.assertEqual(r['score'], (30 * 950 - 5000) * 1.5)                # 23,500 x 1.5 = 35,250
        self.assertEqual(q[0]['id'], SHOWN)                                   # ahead of the mob at 28,500 now
        self.assertIn('in the way at 1 farm area, the best Farm Felwood around 30, 40: Something (15.0g an hour)',
                      r['text'])

    def test_rare_classic_drops_pick_no_page(self):
        # the user, 2026-11-28: consistent farms, not extremely low drops. 0.01 a kill x 60 kills = 0.6 an hour: a rare
        # drop, so it doesn't count toward the mob's place in the queue; 0.02 x 60 = 1.2 an hour does
        e = engine()
        rare = {str(FARM): dict(CREATURES[str(FARM)], items={str(MAT_AH): 0.01})}
        self.assertEqual(coverage.reading_queue(e, [], rare, {}, set(), [], 0.2), [])
        steady = {str(FARM): dict(CREATURES[str(FARM)], items={str(MAT_AH): 0.02})}
        self.assertEqual([r['id'] for r in coverage.reading_queue(e, [], steady, {}, set(), [], 0.2)], [FARM])

    def test_items_by_your_share_of_the_trade_and_level(self):
        row = {'item_id': MAT_AH, 'name': 'Raw Meat', 'market': 400000, 'missing': ['drops'], 'url': 'u'}
        q = self.queue([row])
        item = next(r for r in q if r['kind'] == 'item')
        self.assertEqual(item['gold'], 80000)                       # 40g traded a day x 20%
        self.assertEqual(item['score'], 80000 * 1.0)                # item level 60: in full
        self.assertEqual(q[0]['kind'], 'item')                      # 8g a day beats the mobs' 2.9g

    def test_level_weight(self):
        self.assertEqual(coverage.level_weight(60), 1.0)
        self.assertEqual(coverage.level_weight(30), 0.5)
        self.assertEqual(coverage.level_weight(5), 0.2)
        self.assertEqual(coverage.level_weight(70), 1.0)

    def test_dungeon_only_items_stay_out(self):
        e = engine()
        e.q.npcs[950] = {'name': 'Boss', 'spawns': spawns(DUNGEON, 1)}
        e.q.items[MAT_AH] = {'npcDrops': [950]}
        self.assertTrue(coverage.dungeon_only(e, MAT_AH))
        e.q.npcs[951] = {'name': 'Outside', 'spawns': spawns(OPEN, 3)}
        e.q.items[MAT_AH] = {'npcDrops': [950, 951]}
        self.assertFalse(coverage.dungeon_only(e, MAT_AH))

    def test_data_health_entry(self):
        entry = coverage.queue_check(self.queue(), 60)
        self.assertEqual(entry['name'], 'Wowhead reading queue')
        self.assertTrue(entry['examples'][0].startswith('Mob: Toxic Thing (npc 900, level 59-60, Felwood)'))
        self.assertIn('https://www.wowhead.com/forever/npc=900', entry['examples'][0])


class InstanceAreaTests(unittest.TestCase):
    """Dungeons whose area the AreaTable puts on a continent (2026-11-20: Blackrock Spire's mobs counted as open world)."""

    def test_entrance_areas_but_not_names(self):
        from wfm.gamedata import GameData, is_instance
        gd = GameData(build='test')
        gd.zones = {1583: 'Blackrock Spire', 17804: 'Blackrock Spire', 1477: "The Temple of Atal'Hakkar",
                    9000: 'Some Keep', 9001: 'Some Keep', 361: 'Felwood'}
        gd.zone_continent = {1583: 0, 17804: 229, 1477: 0, 9000: 0, 9001: 329, 361: 1}
        self.assertTrue(is_instance(gd, 1583))       # an instance's own area, on a continent
        self.assertTrue(is_instance(gd, 1477))
        self.assertTrue(is_instance(gd, 9001))       # on an instance map
        # only named like an area on an instance map: not one (2026-12-11, open-world Westfall; tests/test_instances.py)
        self.assertFalse(is_instance(gd, 9000))
        self.assertFalse(is_instance(gd, 361))


if __name__ == '__main__':
    unittest.main()
