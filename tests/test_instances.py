"""Which areas are dungeons, raids or battlegrounds (gamedata.is_instance), from Forever's own Map and LFGDungeons
tables (2026-12-11): Forever's 9 new dungeons had counted as open world, and open-world Westfall as a dungeon."""
import csv
import tempfile
import unittest
from pathlib import Path

from tests.test_wowhead_items import CLOTH, MOB_A, page, row
from wfm import wowhead_items as wi
from wfm.gamedata import INSTANCE_AREAS, INSTANCE_MAPS, GameData, instance_tables, is_instance

BLACKMAW, THANES, SHADOW_HOLD, STORM_CLIFFS, WSG_WINTER, WSG = 2974, 3065, 2806, 2791, 2996, 489
BLACKMAW_AREA, DEADMINES_WESTFALL, WESTFALL, STORM_AREA = 16554, 9, 40, 15532


def write(folder: Path, table: str, rows: list[dict]):
    with open(folder / f'{table}.csv', 'w', encoding='utf-8', newline='') as fh:
        out = csv.DictWriter(fh, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def tables(folder: Path):
    """A few rows as the game has them (build 1.60.1.71346): InstanceType 1 dungeon, 2 raid, 3 battleground; the dungeon
    finder's TypeID 0 dungeon, 5 battleground."""
    m = lambda i, name, kind, area=0: {'ID': i, 'MapName_lang': name, 'InstanceType': kind, 'AreaTableID': area}
    write(folder, 'Map', [m(36, 'Deadmines', 1), m(229, 'Blackrock Spire', 1, 1583),
                          m(BLACKMAW, 'Blackmaw Hold', 1, BLACKMAW_AREA), m(THANES, 'The Hall of Thanes', 1),
                          m(SHADOW_HOLD, 'Shadow Hold', 1, 15809), m(STORM_CLIFFS, 'Storm Cliffs', 2),
                          m(WSG_WINTER, 'Warsong Gulch (Winter)', 0), m(WSG, 'Warsong Gulch', 3, 3277)])
    f = lambda i, name, kind: {'ID': i, 'Name_lang': name, 'TypeID': kind}
    write(folder, 'LFGDungeons', [f(5, 'Deadmines', 0), f(3268, 'Blackmaw Hold', 0), f(3273, 'Hall of Thanes', 0),
                                  f(53, 'Warsong Gulch', 5), f(57, 'Elwynn Forest', 4)])


class InstanceTablesTests(unittest.TestCase):
    def test_the_dungeons_the_game_lists(self):
        with tempfile.TemporaryDirectory() as d:
            tables(Path(d))
            maps, areas = instance_tables(Path(d))
        self.assertEqual(maps - INSTANCE_MAPS, {BLACKMAW, THANES})      # "Hall of Thanes" is "The Hall of Thanes"
        # other versions' maps the client keeps (Shadow Hold), Storm Cliffs (open world in Forever), a battleground
        # copy typed as a world map: not instances unless the dungeon finder lists them
        self.assertFalse({SHADOW_HOLD, STORM_CLIFFS, WSG_WINTER} & maps)
        self.assertIn(WSG, maps)                                         # WoW Classic's list stays
        self.assertEqual(areas - INSTANCE_AREAS, {BLACKMAW_AREA, 3277})   # each listed instance's own area
        self.assertNotIn(15809, areas)

    def test_without_the_tables_classic_lists_alone(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(instance_tables(Path(d)), (INSTANCE_MAPS, INSTANCE_AREAS))

    def test_is_instance(self):
        gd = GameData(build='test')
        with tempfile.TemporaryDirectory() as d:
            tables(Path(d))
            gd.instance_maps, gd.instance_areas = instance_tables(Path(d))
        gd.zones = {BLACKMAW_AREA: 'Blackmaw Hold', 17309: 'Defiled Peak', DEADMINES_WESTFALL: 'Westfall',
                    WESTFALL: 'Westfall', STORM_AREA: 'Storm Cliffs', 1583: 'Blackrock Spire'}
        gd.zone_continent = {BLACKMAW_AREA: BLACKMAW, 17309: BLACKMAW, DEADMINES_WESTFALL: 36, WESTFALL: 0,
                             STORM_AREA: STORM_CLIFFS, 1583: 0}
        self.assertTrue(is_instance(gd, BLACKMAW_AREA))
        self.assertTrue(is_instance(gd, 17309))                 # any area on the dungeon's map
        self.assertTrue(is_instance(gd, DEADMINES_WESTFALL))    # the Deadmines map's own "Westfall"
        self.assertFalse(is_instance(gd, WESTFALL))             # open-world Westfall, the same name
        self.assertFalse(is_instance(gd, STORM_AREA))
        self.assertTrue(is_instance(gd, 1583))                  # an entrance area on a continent


class MobRowsTests(unittest.TestCase):
    """A mob in a Forever dungeon gets value per kill only and stays out of Top picks; one in Westfall is a farm."""

    def row(self, zone: int, continent: int):
        from tests.test_engine import SETTINGS, item, make_world
        from wfm.engine import Engine
        w = make_world({})
        w.gamedata.items[CLOTH] = item(CLOTH, 'Mageweave Cloth', sell=250)
        w.gamedata.zones = {zone: 'Somewhere', DEADMINES_WESTFALL: 'Somewhere'}
        w.gamedata.zone_continent = {zone: continent, DEADMINES_WESTFALL: 36}
        w.gamedata.instance_maps = INSTANCE_MAPS | {BLACKMAW}
        w.forever_pages, _, _ = wi.merge({}, {str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [
            row(MOB_A, 30, 100, minlevel=55, maxlevel=56, location=[zone])]}})})
        e = Engine(w, dict(SETTINGS, level=60, kills_per_hour=60))
        return next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_A), e

    def test_a_mob_in_blackmaw_hold(self):
        o, e = self.row(BLACKMAW_AREA, BLACKMAW)
        self.assertIn('dungeon', o.flags)
        self.assertIsNone(o.gph)                                 # value per kill only
        self.assertEqual(o.profit_unit, int(0.3 * e.fish_value(CLOTH, {})))
        self.assertFalse(e._hourly_ok(o))

    def test_a_mob_in_westfall(self):
        o, e = self.row(WESTFALL, 0)
        self.assertNotIn('dungeon', o.flags)
        self.assertIsNotNone(o.gph)


if __name__ == '__main__':
    unittest.main()
