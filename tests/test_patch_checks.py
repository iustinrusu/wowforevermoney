"""In-game item checks made before a patch (2026-12-09): build 71346 cut Undeath Engine's vendor price from 2g 50s to
50s, and a check of 7 Dec kept the old price, counted as fresh for 7 days and ranked above the new build's data."""
import csv
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from wfm import gamedata
from wfm.gamedata import GameData, Item

COLS = ['ID', 'Display_lang', 'SellPrice', 'OverallQualityID', 'ItemLevel', 'RequiredLevel', 'Stackable', 'Bonding']


def item(iid, name, sell=0, quality=1):
    return Item(id=iid, name=name, quality=quality, item_level=10, req_level=0, sell_price=sell, buy_price=0, stack=1,
                class_id=7, subclass_id=0, bonding=0)


def write_table(path, rows):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({**{c: 0 for c in COLS}, 'Stackable': 1, **r})


OLD = [{'ID': 273130, 'Display_lang': 'Undeath Engine', 'SellPrice': 25000},
       {'ID': 272016, 'Display_lang': 'Gold Nugget', 'SellPrice': 500, 'Bonding': 0},
       {'ID': 2589, 'Display_lang': 'Linen Cloth', 'SellPrice': 13, 'Stackable': 20}]
NEW = [{'ID': 273130, 'Display_lang': 'Undeath Engine', 'SellPrice': 5000},
       {'ID': 272016, 'Display_lang': 'Gold Nugget', 'SellPrice': 500, 'Bonding': 1},
       {'ID': 2589, 'Display_lang': 'Linen Cloth', 'SellPrice': 13, 'Stackable': 20},
       {'ID': 300000, 'Display_lang': 'New In This Build', 'SellPrice': 1}]


class PatchChangesTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.old, self.new = Path(self.d.name) / 'old.csv', Path(self.d.name) / 'new.csv'
        write_table(self.old, OLD)
        write_table(self.new, NEW)

    def test_what_the_patch_changed(self):
        self.assertEqual(gamedata.patch_changes(self.old, self.new), {273130: {'sell_price'}, 272016: {'bonding'}})

    def test_no_table_no_changes(self):
        self.assertEqual(gamedata.patch_changes(Path(self.d.name) / 'missing.csv', self.new), {})

    def test_the_world_compares_with_the_newest_earlier_build_and_keeps_it(self):
        from wfm.world import World
        root = Path(self.d.name)
        for b, rows in (('1.60.1.71139', OLD), ('1.60.1.71309', OLD), ('1.60.1.71346', NEW)):
            (root / b).mkdir()
            write_table(root / b / 'ItemSparse.csv', rows)
        w = World.__new__(World)
        w.gamedata = GameData(build='1.60.1.71346')
        builds = ['1.60.1.71139', '1.60.1.71309', '1.60.1.71346']
        with mock.patch.object(gamedata, 'cached_builds', return_value=builds), \
                mock.patch.object(gamedata, 'build_dir', side_effect=lambda b: root / b):
            w._load_patch_changes()
            self.assertEqual(w.patch_from, '1.60.1.71309')
            self.assertEqual(w.patch_changes, {273130: {'sell_price'}, 272016: {'bonding'}})
            (root / '1.60.1.71309' / 'ItemSparse.csv').write_text('ID\n', encoding='utf-8')   # kept: not read again
            w._load_patch_changes()
            self.assertEqual(w.patch_changes, {273130: {'sell_price'}, 272016: {'bonding'}})


class EarlierBuildChecksTests(unittest.TestCase):
    SINCE = 1796803633                     # when the app first saw build 71346 (its tables' download time)

    def test_which_checks_are_from_an_earlier_build(self):
        eb = gamedata.earlier_build
        self.assertTrue(eb({'v': '71309', 't': self.SINCE + 99}, '71346', self.SINCE), 'its build number says so')
        self.assertFalse(eb({'v': '71346', 't': self.SINCE - 99}, '71346', self.SINCE), 'the build number wins')
        self.assertTrue(eb({'t': self.SINCE - 1}, '71346', self.SINCE), 'no build number: older than the build')
        self.assertFalse(eb({'t': self.SINCE + 1}, '71346', self.SINCE))
        self.assertFalse(eb({'t': 5}, '', 0), 'build unknown: never earlier')

    def checked_world(self):
        # the build came a day ago: checks of the last week, two before it and two after (relative to now, so the
        # 7-day freshness holds whenever the tests run)
        self.since = since = int(time.time()) - 86400
        gd = GameData(build='1.60.1.71346', downloaded=since)
        # the new build's tables: Undeath Engine sells for 50s now; Gold Nugget's file price is wrong (the check fixed it)
        gd.items = {273130: item(273130, 'Undeath Engine', sell=5000), 272016: item(272016, 'Gold Nugget', sell=400),
                    2589: item(2589, 'Linen Cloth', sell=13), 2592: item(2592, 'Wool Cloth', sell=33)}
        old, new = since - 2 * 86400, since + 3600
        info = {'273130': {'n': 'Undeath Engine', 's': 25000, 'q': 1, 't': old},       # before the patch
                '272016': {'n': 'Gold Nugget', 's': 500, 'q': 1, 't': old},            # before, not changed by it
                '2589': {'n': 'Linen Cloth', 's': 13, 'q': 1, 't': new},               # after the build came
                '2592': {'n': 'Wool Cloth', 's': 33, 'q': 1, 't': old, 'v': '71346'}}  # carries this build
        return gd, info

    def test_the_patch_beats_an_older_check_only_where_it_changed_something(self):
        gd, info = self.checked_world()
        gamedata.apply_ingame(gd, info, '71346', self.since, {273130: {'sell_price'}, 272016: {'bonding'}})
        ue, gn = gd.items[273130], gd.items[272016]
        self.assertEqual(ue.sell_price, 5000, "the new build's price stands until the next check")
        self.assertEqual(ue.source, 'in-game')
        self.assertEqual(ue.checked['patched'], ['sell_price'])
        self.assertEqual(ue.checked['differs'], [], 'not counted against the client tables')
        self.assertTrue(ue.checked['earlier_build'])
        self.assertEqual(gn.sell_price, 500, 'an older check still wins where the patch changed nothing')
        self.assertEqual(gn.checked['differs'], ['sell_price'])
        self.assertNotIn('patched', gn.checked, 'bonding changed, but the check has no binding to override')
        self.assertFalse(gd.items[2589].checked['earlier_build'])
        self.assertFalse(gd.items[2592].checked['earlier_build'])
        # your client checks it again on this build: its value, and nothing stale is left
        info['273130'] = {'n': 'Undeath Engine', 's': 5000, 'q': 1, 't': self.since + 7200, 'v': '71346'}
        gamedata.apply_ingame(gd, info, '71346', self.since, {273130: {'sell_price'}})
        self.assertNotIn('patched', ue.checked)
        self.assertFalse(ue.checked['earlier_build'])

    def test_checks_from_an_earlier_build_are_asked_for_again_patched_first(self):
        from wfm.world import World
        gd, info = self.checked_world()
        w = World.__new__(World)
        w.gamedata, w.client_build, w.tooltips, w.tsm_vendor_report = gd, '1.60.1.71346', {}, {}
        w.prices = {272016: {'minBuyout': 100}}
        w.profile = {'item_info': info}
        gamedata.apply_ingame(gd, info, *w.check_build(), {273130: {'sell_price'}})
        self.assertEqual(w.source_disagreements(), [273130])
        # the patched one first, then the rest checked on an earlier build; the two checked on this build are fresh
        self.assertEqual(w.item_checks_wanted(set()), [273130, 272016])

    def test_no_patch_known_changes_nothing(self):
        gd, info = self.checked_world()
        gamedata.apply_ingame(gd, info)
        self.assertEqual(gd.items[273130].sell_price, 25000)
        self.assertFalse(gd.items[273130].checked['earlier_build'])


if __name__ == '__main__':
    unittest.main()
