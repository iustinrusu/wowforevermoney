"""Checklist B4 (2026-12-11): what boxes give (Wowhead Forever first, your own openings only for the rest), the coins
inside them and the quests an item is for (WoW Classic's, shown, never counted), the Lockpicking a lock needs (the
game's Lock table). Numbers are worked out by hand; names and amounts are made up unless they say otherwise."""
import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tests.test_valuation import LEATHER, MAGEWEAVE, SETTINGS, world
from tests.test_wowhead_items import MOB_A, page, row
from wfm import classicrewards, wowhead_items as wi
from wfm.app import quest_text
from wfm.engine import Engine
from wfm.gamedata import Item, lock_skills
from wfm.valuation import merge_contents

BOX, POTION, GEM, MOJO, REWARD, QUEST = 16885, 13446, 7910, 12712, 15867, 4867


def box_world(**kw):
    """A Heavy Junkbox-like box (locked, lock 599) and a bound quest item, on test_valuation's world."""
    w = world(**kw)
    gd = w.gamedata
    gd.items[BOX] = Item(id=BOX, name='Heavy Junkbox', quality=1, item_level=1, req_level=0, sell_price=0, buy_price=0,
                         stack=1, class_id=15, subclass_id=0, bonding=0, openable=True, locked=True, lock_id=599)
    for iid, name, sell in ((POTION, 'Major Healing Potion', 1000), (GEM, 'Star Ruby', 400),
                            (REWARD, 'Reward Ring', 3000)):
        gd.items[iid] = Item(id=iid, name=name, quality=1, item_level=1, req_level=0, sell_price=sell, buy_price=0,
                             stack=20, class_id=7, subclass_id=0, bonding=0)
    gd.items[MOJO] = Item(id=MOJO, name="Warosh's Mojo", quality=1, item_level=1, req_level=0, sell_price=0,
                          buy_price=0, stack=1, class_id=0, subclass_id=8, bonding=4)
    gd.lock_skill = {599: 250}
    w.forever_pages = {}
    return w


class BoxContentsFromPagesTests(unittest.TestCase):
    def item_pages(self):
        data, _, _ = wi.merge({}, {
            str(POTION): page('Major Healing Potion', {'contained-in-item': {'kind': 'item', 'rows': [row(BOX, 99, 1165)]}}),
            str(GEM): page('Star Ruby', {'contained-in-item': {'kind': 'item', 'rows': [row(BOX, 12, 24)]}})})
        return data

    def test_items_pages_give_a_floor(self):
        b = wi.box_contents(self.item_pages())[BOX]
        self.assertFalse(b['complete'])
        self.assertAlmostEqual(b['items'][POTION], 99 / 1165)
        self.assertAlmostEqual(b['items'][GEM], 12 / 24)
        self.assertEqual(b['looted'], 1165)

    def test_the_boxs_own_page_gives_everything(self):
        """Its own page: 120 potions in 1,500 openings (beats the potion page's 1,165), Mageweave 600 times, 1 or 3 at
        50/50 (2 on average). The ruby's 24 openings are a smaller sample the own page never saw: left out."""
        data, _, _ = wi.merge(self.item_pages(), {f'item={BOX}': page('Heavy Junkbox', {'contains': {'kind': 'item', 'rows': [
            row(POTION, 120, 1500), row(MAGEWEAVE, 600, 1500, stack={'1': 50, '3': 50})]}})})
        b = wi.box_contents(data)[BOX]
        self.assertTrue(b['complete'])
        self.assertAlmostEqual(b['items'][POTION], 120 / 1500)
        self.assertAlmostEqual(b['items'][MAGEWEAVE], 0.8)
        self.assertNotIn(GEM, b['items'])

    def test_an_own_page_with_only_classic_rows_leaves_the_item_pages(self):
        """2026-12-11: a mob's own page with no Forever drops (all Classic Era) threw its item-page drops away."""
        data, _, _ = wi.merge({}, {
            str(MAGEWEAVE): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [row(MOB_A, 30, 100)]}}),
            f'npc={MOB_A}': page('Cyclone Thing', {'drops': {'kind': 'item', 'total': 11, 'classic': 11, 'rows': []}})})
        m = wi.mob_drops(data)[MOB_A]
        self.assertAlmostEqual(m['items'][MAGEWEAVE], 0.3)
        self.assertFalse(m['complete'])


class MergeContentsTests(unittest.TestCase):
    PAGES = {BOX: {'items': {POTION: 99 / 1165, GEM: 0.5}, 'counts': {POTION: (99, 1165), GEM: (12, 24)},
                   'looted': 1165, 'complete': False, 'read': '2026-12-01'}}

    def test_wowhead_first_your_openings_for_the_rest(self):
        """Your 3 boxes gave 3 potions and 6 Thick Leather. Wowhead counts the potion (99 of 1,165 openings), so your
        potions aren't used; it has no count for the leather, so yours stand: 6 / 3 = 2 an opening."""
        c = merge_contents({}, {BOX: {'opened': 3, 'items': {POTION: 3, LEATHER: 6}}}, self.PAGES)[BOX]
        self.assertAlmostEqual(c['per_open'][POTION], 99 / 1165)
        self.assertAlmostEqual(c['per_open'][LEATHER], 2.0)
        self.assertEqual(c['from'], {POTION: 'wowhead', GEM: 'wowhead', LEATHER: 'own'})
        self.assertEqual((c['own_items'], c['own_opened'], c['opened'], c['complete']), ({LEATHER}, 3, 1165, False))
        self.assertEqual(c['sources'], ['Wowhead Forever: 2 item pages that list it (read 2026-12-01)',
                                        'your 3 openings (a small sample)'])

    def test_your_openings_alone(self):
        c = merge_contents({}, {BOX: {'opened': 3, 'items': {POTION: 3}}})[BOX]
        self.assertEqual((c['per_open'], c['own_items'], c['opened']), ({POTION: 1.0}, {POTION}, 3))

    def test_the_bigger_sample_wins_per_item(self):
        """The containers file: 40 of 100 openings gave 1-3 Mageweave (0.8); an item page: 300 of 1,000 (0.6)."""
        file = {str(BOX): {'opened': 100, 'items': [[MAGEWEAVE, 40, 1, 3]]}}
        pages = {BOX: {'items': {MAGEWEAVE: 0.6}, 'counts': {MAGEWEAVE: (300, 1000)}, 'looted': 1000,
                       'complete': False, 'read': '2026-12-01'}}
        c = merge_contents(file, None, pages)[BOX]
        self.assertAlmostEqual(c['per_open'][MAGEWEAVE], 0.6)
        self.assertEqual(c['opened'], 1000)
        self.assertTrue(c['complete'])            # the file read the box's whole Contains tab


REWARDS = {'coins': {str(BOX): [300, 600]},
           'quests': {str(QUEST): {'title': 'Classic Title', 'level': 60, 'money': 0, 'max_level_money': 5970,
                                   'items': [[REWARD, 1]], 'choice': [], 'repeatable': False, 'needs': {str(MOJO): 1}},
                      '99': {'title': 'Not in Forever', 'level': 60, 'money': 500, 'max_level_money': 0, 'items': [],
                             'choice': [], 'repeatable': False, 'needs': {str(MOJO): 1}}},
           'needs': {str(MOJO): [QUEST, 99]}, 'starts': {}}


class ShownNotCountedTests(unittest.TestCase):
    def engine(self, own=None):
        w = box_world(own=own)
        w.classic_rewards = REWARDS
        w.questie.quests = {QUEST: {'name': 'Urok Doomhowl'}}         # quest 99 is not in Forever's list
        return Engine(w, dict(SETTINGS))

    def test_a_box_from_wowhead_and_your_openings(self):
        """Wowhead: 0.5 rubies an opening (400 each, vendor); yours: 2 Thick Leather an opening (50 each): 300."""
        e = self.engine(own={BOX: {'opened': 3, 'items': {LEATHER: 6}}})
        e.w.forever_pages, _, _ = wi.merge({}, {
            str(GEM): page('Star Ruby', {'contained-in-item': {'kind': 'item', 'rows': [row(BOX, 12, 24)]}})})
        v = e.valuer({}).value(BOX)
        self.assertEqual(v.channels['open'], int(0.5 * 400 + 2 * 50))
        self.assertIn('contents_partial', v.flags)
        self.assertIn('contents_own', v.flags)
        self.assertEqual({c['item_id']: c['source'] for c in v.contents},
                         {GEM: 'Wowhead Forever', LEATHER: 'your openings'})

    def test_coins_and_lock_shown_not_counted(self):
        e = self.engine(own={BOX: {'opened': 2, 'items': {LEATHER: 2}}})
        v = e.valuer({}).value(BOX)
        self.assertEqual(v.coins, (300, 600))                   # 3s-6s in WoW Classic
        self.assertEqual(v.channels['open'], 50)                 # one Thick Leather an opening; no coins in it
        self.assertEqual(v.lock_skill, 250)
        self.assertIn('locked', v.flags)

    def test_quests_shown_not_counted(self):
        e = self.engine()
        v = e.valuer({}).value(MOJO)
        self.assertEqual(v.value, 0)                              # a bound quest item: no gold, as before
        self.assertEqual(len(v.quests), 1)                        # quest 99 isn't in Forever's quest list
        q = v.quests[0]
        self.assertEqual((q['name'], q['needs'], q['max_level_money']), ('Urok Doomhowl', 1, 5970))
        self.assertEqual(q['items'], [{'item_id': REWARD, 'name': 'Reward Ring', 'count': 1, 'value': 3000}])
        self.assertEqual(quest_text(q), 'Urok Doomhowl (needs 1) pays 59s 70c more at level 60, Reward Ring, once '
                                        '(WoW Classic rewards)')

    def test_the_watch_leaves_quest_items_and_lists_your_openings(self):
        e = self.engine(own={BOX: {'opened': 2, 'items': {LEATHER: 2}}})
        e.w.inventory = {'x': {MOJO: 1, BOX: 1}}
        watch = {u['item_id']: u['issue'] for u in e.undervaluation_watch()}
        self.assertNotIn(MOJO, watch)                            # worth a one-time reward, shown in its details
        self.assertEqual(watch.get(BOX), 'contents_own')


class ClassicTablesTests(unittest.TestCase):
    SQL = """CREATE TABLE `item_template` (
  `entry` mediumint unsigned NOT NULL DEFAULT '0',
  `name` varchar(255) NOT NULL DEFAULT '',
  `startquest` mediumint unsigned NOT NULL DEFAULT '0',
  `minMoneyLoot` int unsigned NOT NULL DEFAULT '0',
  `maxMoneyLoot` int unsigned NOT NULL DEFAULT '0',
  PRIMARY KEY (`entry`)
) ENGINE=MyISAM;
INSERT INTO `item_template` VALUES (16885,'Heavy Junkbox',0,300,600),(5000,'A Note',77,0,0),(1,'Rock',0,0,0);
CREATE TABLE `quest_template` (
  `entry` mediumint unsigned NOT NULL DEFAULT '0',
  `Title` text,
  `QuestLevel` smallint NOT NULL DEFAULT '0',
  `SpecialFlags` tinyint unsigned NOT NULL DEFAULT '0',
  `ReqItemId1` mediumint unsigned NOT NULL DEFAULT '0',
  `ReqItemCount1` smallint unsigned NOT NULL DEFAULT '0',
  `RewItemId1` mediumint unsigned NOT NULL DEFAULT '0',
  `RewItemCount1` smallint unsigned NOT NULL DEFAULT '0',
  `RewChoiceItemId1` mediumint unsigned NOT NULL DEFAULT '0',
  `RewChoiceItemCount1` smallint unsigned NOT NULL DEFAULT '0',
  `RewOrReqMoney` int NOT NULL DEFAULT '0',
  `RewMoneyMaxLevel` int unsigned NOT NULL DEFAULT '0',
  PRIMARY KEY (`entry`)
) ENGINE=MyISAM;
INSERT INTO `quest_template` VALUES (4867,'Urok\\'s Test',60,0,12712,1,15867,1,0,0,0,5970),(77,'Read It',30,1,0,0,0,0,9,2,-500,100),(8,'Unrelated',5,0,0,0,0,0,0,0,100,0);
"""

    def test_build(self):
        d = classicrewards.build_from_lines(self.SQL.splitlines(keepends=True))
        self.assertEqual(d['coins'], {'16885': [300, 600]})
        self.assertEqual(d['starts'], {'5000': 77})
        self.assertEqual(d['needs'], {'12712': [4867]})
        self.assertEqual(set(d['quests']), {'4867', '77'})                # quest 8: no item asks for or starts it
        q = d['quests']['4867']
        self.assertEqual((q['title'], q['money'], q['max_level_money'], q['items'], q['needs']),
                         ("Urok's Test", 0, 5970, [[15867, 1]], {'12712': 1}))
        q = d['quests']['77']
        self.assertEqual((q['money'], q['choice'], q['repeatable']), (0, [[9, 2]], True))   # -500: it costs gold

    def test_quests_for_and_coins(self):
        d = classicrewards.build_from_lines(self.SQL.splitlines(keepends=True))
        self.assertEqual(classicrewards.coins(d, 16885), (300, 600))
        self.assertIsNone(classicrewards.coins(d, 1))
        got = classicrewards.quests_for(d, 5000, {77: {'name': 'Read It (Forever)'}})
        self.assertEqual([(x['quest'], x['name'], x['starts'], x['needs']) for x in got],
                         [(77, 'Read It (Forever)', True, 0)])
        self.assertEqual(classicrewards.quests_for(d, 12712, {}), [])       # not in Forever's quest list: not shown


class LockTableTests(unittest.TestCase):
    def test_lockpicking_skill(self):
        cols = ['ID'] + [f'_Index_{k}' for k in range(8)] + [f'Skill_{k}' for k in range(8)] + [f'Type_{k}' for k in range(8)]

        def lock(i, slots):
            r = {c: 0 for c in cols}
            r['ID'] = i
            for k, (typ, idx, skill) in enumerate(slots):
                r[f'Type_{k}'], r[f'_Index_{k}'], r[f'Skill_{k}'] = typ, idx, skill
            return r
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / 'Lock.csv', 'w', encoding='utf-8', newline='') as fh:
                out = csv.DictWriter(fh, fieldnames=cols)
                out.writeheader()
                # the game's rows (build 1.60.1.71346): Heavy Junkbox 599, Thorium Lockbox 62; a key-only lock
                out.writerows([lock(599, [(2, 1, 250), (2, 5, 0), (2, 6, 0)]), lock(62, [(2, 1, 225), (2, 5, 0)]),
                               lock(8, [(1, 4882, 0)])])
            self.assertEqual(lock_skills(Path(d)), {599: 250, 62: 225})
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(lock_skills(Path(d)), {})


if __name__ == '__main__':
    unittest.main()


class PickpocketTests(unittest.TestCase):
    """2026-12-11 (the user: "it should include pickpocketing" for a rogue): one pick before each kill."""

    def rows(self, cls):
        from tests.test_engine import SETTINGS as ESET, item, make_world
        from tests.test_wowhead_items import CLOTH
        w = make_world({})
        w.gamedata.items[CLOTH] = item(CLOTH, 'Mageweave Cloth', sell=250)
        w.gamedata.items[BOX] = item(BOX, 'Heavy Junkbox', sell=0)
        w.gamedata.items[BOX].openable = True
        w.gamedata.items[GEM] = item(GEM, 'Star Ruby', sell=400)
        w.forever_pages, _, _ = wi.merge({}, {
            str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [
                row(MOB_A, 30, 100, minlevel=40, maxlevel=40, location=[33])]}}),
            # the junkbox's own page: 1 Mageweave an opening; its "Pick pocketed from": 50 of 1,000 picks gave one
            f'item={BOX}': page('Heavy Junkbox', {'contains': {'kind': 'item', 'rows': [row(CLOTH, 900, 900)]},
                                                   'pick-pocketed-from': {'kind': 'npc', 'rows': [row(MOB_A, 50, 1000)]}}),
            # a gem's page: 2 of 15 picks (too few to count)
            str(GEM): page('Star Ruby', {'pick-pocketed-from': {'kind': 'npc', 'rows': [row(MOB_A, 2, 15)]}})})
        w.questie.npcs[MOB_A] = {'name': 'Pocket Mark', 'minLevel': 40, 'maxLevel': 40, 'zoneID': 33}
        e = Engine(w, dict(ESET, level=40, kills_per_hour=60, **({'class': cls} if cls else {})))
        return e, next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_A)

    def test_a_rogue_counts_a_pick_each_kill(self):
        e, o = self.rows('ROGUE')
        cloth = e.fish_value(4338, {})
        box = e.fish_value(BOX, {})
        self.assertEqual(box, cloth)                                 # a junkbox: one Mageweave an opening
        # 0.3 cloth a kill + 0.05 junkboxes a pick (one pick a kill)
        self.assertEqual(o.profit_unit, int(0.3 * cloth + 0.05 * box))
        self.assertIn('pickpocket', o.flags)
        self.assertTrue(o.detail['pickpocket_counted'])
        self.assertEqual(o.detail['pickpocket'][0]['item_id'], BOX)
        self.assertEqual((o.detail['pickpocket'][0]['count'], o.detail['pickpocket'][0]['picked']), (50, 1000))
        gem = next(x for x in o.detail['pickpocket'] if x['item_id'] == GEM)
        self.assertTrue(gem['small'])                                # 15 picks: shown, not in the value above

    def test_another_class_sees_it_not_counted(self):
        e, o = self.rows('MAGE')
        self.assertEqual(o.profit_unit, int(0.3 * e.fish_value(4338, {})))
        self.assertIn('pickpocket_extra', o.flags)
        self.assertFalse(o.detail['pickpocket_counted'])
        self.assertGreater(o.detail['pickpocket_value'], 0)

    def test_the_class_comes_from_the_addon(self):
        from wfm.profile import apply
        eff, det = apply({'character': 'Someone'}, {'characters': {'Someone': {'class': 'rogue', 'level': 60}}})
        self.assertEqual((eff['class'], det['class']), ('ROGUE', 'ROGUE'))


class SpawnCapTests(unittest.TestCase):
    """2026-12-11 (the user: "Yes, cap them"): a mob row counts no more kills an hour than its spawn points allow."""

    def row(self, spawns, respawn):
        from tests.test_engine import SETTINGS as ESET, item, make_world
        from tests.test_wowhead_items import CLOTH
        w = make_world({})
        w.gamedata.items[CLOTH] = item(CLOTH, 'Mageweave Cloth', sell=250)
        w.forever_pages, _, _ = wi.merge({}, {str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [
            row(MOB_A, 30, 100, minlevel=40, maxlevel=40, location=[33])]}})})
        w.questie.npcs[MOB_A] = {'name': 'Rare Thing', 'minLevel': 40, 'maxLevel': 40, 'zoneID': 33, 'spawns': spawns}
        w.classic_respawn = respawn
        e = Engine(w, dict(ESET, level=40, kills_per_hour=60))
        return e, next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_A)

    def test_few_spawn_points_cap_the_pace(self):
        """4 points in the zone at 6 minutes: at most 4 x 60 / 6 = 40 kills an hour (the setting says 60)."""
        e, o = self.row({33: [[10, 10], [12, 11], [14, 12], [16, 13]], 40: [[5, 5]] * 9}, {str(MOB_A): 6.0, '1': 5.0})
        self.assertAlmostEqual(o.detail['kills_per_hour'], 40.0)
        self.assertEqual((o.detail['spawn_points'], o.detail['respawn_min'], o.detail['kill_cap']), (4, 6.0, 40.0))
        self.assertIn('spawn_capped', o.flags)
        self.assertIn('4 spawn points in the zone', o.detail['pace_source'])
        self.assertEqual(o.gph, int(o.profit_unit * 40))

    def test_enough_points_leave_the_setting(self):
        e, o = self.row({33: [[10 + i, 10] for i in range(20)]}, {str(MOB_A): 5.0})       # 240 an hour possible
        self.assertAlmostEqual(o.detail['kills_per_hour'], 60.0)
        self.assertNotIn('spawn_capped', o.flags)

    def test_a_mob_new_in_forever_takes_the_typical_respawn(self):
        """Not in WoW Classic's database: the median of every respawn (5 minutes here): 2 points -> 24 an hour."""
        e, o = self.row({33: [[10, 10], [11, 11]]}, {'1': 5.0, '2': 5.0, '3': 10.0})
        self.assertAlmostEqual(o.detail['kills_per_hour'], 24.0)
        self.assertIn('new in Forever', o.detail['pace_source'])

    def test_unknown_points_or_respawns_leave_the_setting(self):
        e, o = self.row({33: [[-1, -1]]}, {str(MOB_A): 5.0})                                # an instance placeholder
        self.assertAlmostEqual(o.detail['kills_per_hour'], 60.0)
        e, o = self.row({33: [[10, 10]]}, {})
        self.assertAlmostEqual(o.detail['kills_per_hour'], 60.0)

    def test_respawn_table(self):
        from wfm import classicspawns
        sql = '''CREATE TABLE `creature` (
  `guid` int unsigned NOT NULL,
  `id` mediumint unsigned NOT NULL DEFAULT '0',
  `map` smallint unsigned NOT NULL DEFAULT '0',
  `spawntimesecsmin` int unsigned NOT NULL DEFAULT '120',
  `spawntimesecsmax` int unsigned NOT NULL DEFAULT '120',
  PRIMARY KEY (`guid`)
) ENGINE=MyISAM;
INSERT INTO `creature` VALUES (1,8521,0,300,390),(2,8521,0,300,390),(3,8521,0,600,600),(4,99,1,300,300),(5,7,36,60,60),(6,0,0,300,300),(7,0,0,600,600);
INSERT INTO `creature_spawn_entry` VALUES (6,5982),(6,5983);
INSERT INTO `spawn_group` VALUES (10,'Slayers',0,0,0,0,0,0),(11,'Chests',1,0,0,0,0,0);
INSERT INTO `spawn_group_entry` VALUES (10,5982,0,0,0),(11,1234,0,0,0);
INSERT INTO `spawn_group_spawn` VALUES (10,7,-1,0),(11,7,-1,0);
'''
        d = classicspawns.build_from_lines(sql.splitlines(keepends=True))
        self.assertEqual(d['8521'], 5.75)              # 5.75, 5.75, 10: the median
        self.assertEqual(d['99'], 5.0)
        self.assertNotIn('7', d)                       # map 36: a dungeon
        self.assertEqual(d['5982'], 10.0)              # spawn point 6 (5 min) and its group's point 7 (10 min): median
        self.assertEqual(d['5983'], 5.0)
        self.assertNotIn('1234', d)                    # a group of objects
        self.assertEqual(classicspawns.typical({'a': 5.0, 'b': 5.75, 'c': 10.0}), 5.75)
