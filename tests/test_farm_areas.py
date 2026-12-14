"""Farm areas (to-do C5, wfm/farmareas.py and Engine.farm_areas): numbers worked out by hand in the comments."""
import unittest

from tests.test_engine import SETTINGS as ESET, make_world
from wfm import farmareas
from wfm.engine import Engine, Opportunity

ZONE = 33
HUNTER, STALKER, BRUTE, CRITTER, GUARD = 1001, 1002, 1003, 1004, 1005
CHEST, MITHRIL, GOLD, HERB = 2001, 3001, 3002, 3003


class ModelTests(unittest.TestCase):
    def test_kills_follow_spawn_points_and_fill_the_hour(self):
        """10 and 5 points, 60 and 30 kills an hour alone: kills = L x points with 10L/60 + 5L/30 = 1 hour, so L = 3:
        30 and 15 kills."""
        kills, busy = farmareas.allocate([{'points': 10, 'pace': 60, 'cap': None}, {'points': 5, 'pace': 30, 'cap': None}])
        self.assertEqual([round(k, 6) for k in kills], [30, 15])
        self.assertEqual(busy, 1.0)

    def test_a_capped_mob_leaves_its_time_to_the_others(self):
        """L = 1 / (10/60 + 10/60) = 3: A's 30 passes its cap of 20; A takes 20 (1/3 h), B gets the other 2/3 h at 60
        an hour: 40."""
        kills, busy = farmareas.allocate([{'points': 10, 'pace': 60, 'cap': 20}, {'points': 10, 'pace': 60, 'cap': None}])
        self.assertEqual([round(k, 6) for k in kills], [20, 40])
        self.assertEqual(busy, 1.0)

    def test_every_mob_capped_means_waiting(self):
        """2 and 1 points at a 5-minute respawn: at most 24 and 12 an hour; L = 1 / (3/60) = 20 passes both, so 24 + 12
        kills take 36 minutes and the rest of the hour is waiting."""
        kills, busy = farmareas.allocate([{'points': 2, 'pace': 60, 'cap': 24}, {'points': 1, 'pace': 60, 'cap': 12}])
        self.assertEqual([round(k, 6) for k in kills], [24, 12])
        self.assertEqual(busy, 0.6)

    def test_evaluate_counts_worth_and_the_steady_part(self):
        mobs = [{'pace': 60, 'respawn': None, 'value': 100, 'steady': 80},
                {'pace': 30, 'respawn': None, 'value': 200, 'steady': 200}]
        a = farmareas.evaluate(mobs, {0: 10, 1: 5})                     # 30 and 15 kills, as above
        self.assertEqual((round(a['gph']), round(a['steady']), round(a['kills'])), (6000, 5400, 45))   # 30x100 + 15x200

    def test_the_best_spots_that_dont_overlap(self):
        """A rich camp at 20, 20 and a poorer one at 60, 60 are two areas, the rich one first; a dense camp is one area,
        not several overlapping ones; 2 points alone are not an area."""
        camp = lambda x, y, n: [(x + (i % 3), y + (i // 3)) for i in range(n)]
        mobs = [{'points': camp(20, 20, 9), 'pace': 60, 'respawn': 5, 'value': 100, 'steady': 100},
                {'points': camp(60, 60, 6), 'pace': 60, 'respawn': 5, 'value': 50, 'steady': 50},
                {'points': [(90, 10), (91, 10)], 'pace': 60, 'respawn': 5, 'value': 999, 'steady': 999}]
        areas = farmareas.find(mobs)
        self.assertEqual(len(areas), 2)
        self.assertEqual([sorted(a['counts']) for a in areas], [[0], [1]])
        self.assertEqual(areas[0]['centre'], (21.0, 21.0))             # moved to the middle of the camp's 9 points
        self.assertEqual(round(areas[0]['gph']), 6000)                 # 60 kills (cap 108) x 1s
        self.assertEqual(farmareas.count_inside([(21, 21), (28, 21), (30, 21)], (21, 21)), 2)


def mob_row(npc, value, steady=None, pace=60.0, doable=True, flags=()):
    return Opportunity(kind='mob_spot', key=f'mob:{npc}', item_id=npc * 10, title=f'Kill mob {npc}', profit_unit=value,
                       cost_unit=0, units_day=0, daily=0, gph=int(value * pace), doable=doable,
                       needs='' if doable else 'level 55+ (you are 40)', flags=['wowhead_forever', 'kills_from_settings', *flags],
                       detail={'npc': npc, 'kill_pace': pace, 'kills_per_hour': pace, 'levels': '40-41',
                               'steady_value': value if steady is None else steady,
                               'rare_items': [{'item_id': 7, 'name': 'Rare Ring', 'one_in': 500, 'per_hour': 0.1}]})


class EngineTests(unittest.TestCase):
    def setUp(self):
        w = make_world({})
        w.gamedata.zones[ZONE] = 'Stranglethorn Vale'
        q = w.questie
        q.npcs.update({
            HUNTER: {'name': 'Bloodscalp Hunter', 'minLevel': 40, 'maxLevel': 41,
                     'spawns': {ZONE: [[20, 20], [21, 20], [20, 21], [22, 22]]}},
            STALKER: {'name': 'Jungle Stalker', 'minLevel': 40, 'maxLevel': 41, 'spawns': {ZONE: [[23, 20], [21, 23]]}},
            BRUTE: {'name': "Mosh'Ogg Brute", 'minLevel': 41, 'maxLevel': 42, 'spawns': {ZONE: [[22, 21], [60, 60]]}},
            CRITTER: {'name': 'Jungle Rat', 'minLevel': 1, 'maxLevel': 1, 'spawns': {ZONE: [[21, 22]]}},
            GUARD: {'name': 'Grom\'gol Grunt', 'minLevel': 55, 'maxLevel': 55, 'friendlyToFaction': 'H',
                    'spawns': {ZONE: [[20, 22]]}}})
        q.objects.update({
            CHEST: {'name': 'Battered Chest', 'spawns': {ZONE: [[21, 21], [80, 80]]}},
            MITHRIL: {'name': 'Mithril Deposit', 'spawns': {ZONE: [[24, 24], [25, 20]]}},
            GOLD: {'name': 'Gold Vein', 'spawns': {ZONE: [[24, 24], [25, 20]]}},     # the same spots as the mithril
            HERB: {'name': 'Kingsblood', 'spawns': {ZONE: [[19, 19]]}}})
        w.gatherlite = {'types': {HERB: 'herb'}}
        w.classic_respawn = {str(HUNTER): 5.0, str(STALKER): 10.0}
        self.w = w
        self.chest = Opportunity(kind='object_spot', key=f'object:{CHEST}', item_id=5, title='Open Battered Chest',
                                 profit_unit=3000, cost_unit=0, units_day=0, daily=0,
                                 detail={'object': CHEST, 'name': 'Battered Chest'})

    def areas(self, rows, **settings):
        e = Engine(self.w, dict(ESET, level=40, kills_per_hour=60, **settings))
        return e, e.farm_areas(rows + [self.chest])

    def test_an_area_counts_what_spawns_there(self):
        """Hunters: 4 points, 60 kills an hour alone, back in 5 min (at most 48 an hour); Stalkers: 2 points, 30 alone,
        back in 10 min (at most 12). Shared by points: L = 1 / (4/60 + 2/30) = 7.5, so 30 and 15; the Stalkers' 15 passes
        12, so they take 12 (24 minutes) and the Hunters get the other 36 minutes: 36. Worth 36 x 1s + 12 x 2s = 60s,
        steady 36 x 80c + 12 x 2s = 52s 80c; 48 kills, 1s 25c a kill."""
        e, out = self.areas([mob_row(HUNTER, 100, steady=80), mob_row(STALKER, 200, pace=30.0)])
        self.assertEqual(len(out), 1)
        a = out[0]
        d = a.detail
        self.assertEqual((a.kind, a.gph, d['steady_gph'], d['rare_gph'], a.profit_unit), ('farm_area', 6000, 5280, 720, 125))
        self.assertEqual(d['centre'], [21.2, 21.0])                    # the middle of the 6 points
        self.assertEqual(a.title, 'Farm Stranglethorn Vale around 21, 21: Bloodscalp Hunter, Jungle Stalker')
        self.assertEqual([(m['name'], m['points'], m['kills'], m['capped']) for m in d['mobs']],
                         [('Bloodscalp Hunter', 4, 36.0, False), ('Jungle Stalker', 2, 12.0, True)])
        self.assertEqual((d['kills_per_hour'], d['busy'], d['spawn_points']), (48.0, 1.0, 6))
        self.assertEqual(d['mobs'][1]['respawn_min'], 10.0)
        self.assertIn('classic_respawn', a.flags)
        self.assertNotIn('respawn_wait', a.flags)
        self.assertEqual(d['rare_items'][0]['name'], 'Rare Ring')
        # beside it, never counted: the chest's spawn point in the circle, the ore spots the two ores share, the herb,
        # and the hostile mob with no drop data (not the critter or the friendly guard)
        self.assertEqual(d['chests'], [{'object': CHEST, 'name': 'Battered Chest', 'key': f'object:{CHEST}', 'points': 1,
                                        'value': 3000}])
        self.assertEqual([(n['kind'], n['spots'], [(x['name'], x['points']) for x in n['names']]) for n in d['nodes']],
                         [('ore', 2, [('Mithril Deposit', 2), ('Gold Vein', 2)]), ('herb', 1, [('Kingsblood', 1)])])
        self.assertEqual([(x['name'], x['points']) for x in d['others']], [("Mosh'Ogg Brute", 1)])
        self.assertNotIn('others_here', a.flags)                       # 1 point beside 6

    def test_many_other_mobs_in_the_way_are_flagged(self):
        self.w.questie.npcs[BRUTE]['spawns'] = {ZONE: [[22, 21], [21, 22], [20, 23]]}   # 3 points beside 6: half
        e, out = self.areas([mob_row(HUNTER, 100), mob_row(STALKER, 200, pace=30.0)])
        self.assertEqual(out[0].detail['others_points'], 3)
        self.assertIn('others_here', out[0].flags)

    def test_areas_stay_out_of_top_picks_and_rank_by_the_steady_part(self):
        e, out = self.areas([mob_row(HUNTER, 100, steady=80), mob_row(STALKER, 200, pace=30.0)])
        self.assertFalse(e._hourly_ok(out[0]))
        self.assertEqual(e.rank(out[0])[1]['base'], 5280)

    def test_every_mob_at_its_limit_leaves_time_waiting(self):
        """Respawns of 30 min: at most 8 and 4 an hour; 8 x 1 min + 4 x 2 min = 16 minutes of killing."""
        self.w.classic_respawn = {str(HUNTER): 30.0, str(STALKER): 30.0}
        e, out = self.areas([mob_row(HUNTER, 100), mob_row(STALKER, 200, pace=30.0)])
        d = out[0].detail
        self.assertEqual(([m['kills'] for m in d['mobs']], round(d['busy'], 3)), ([8.0, 4.0], 0.267))
        self.assertIn('respawn_wait', out[0].flags)

    def test_a_mob_too_high_makes_the_area_not_doable(self):
        e, out = self.areas([mob_row(HUNTER, 100), mob_row(STALKER, 200, pace=30.0, doable=False)])
        self.assertFalse(out[0].doable)
        self.assertEqual(out[0].needs, 'level 55+ (you are 40)')

    def test_elites_dungeon_mobs_and_too_few_points_make_no_area(self):
        e, out = self.areas([mob_row(HUNTER, 100, flags=('elite',)), mob_row(STALKER, 200, flags=('dungeon',))])
        self.assertEqual(out, [])
        e, out = self.areas([mob_row(STALKER, 200)])                     # 2 points: a spot, not an area
        self.assertEqual(out, [])


if __name__ == '__main__':
    unittest.main()


class BusyFarmTests(unittest.TestCase):
    """Busy farms (the user, 2026-12-14: "some areas are contested ... I might not get every one that spawns", then
    "Guess from Wowhead"): Wowhead Forever's loots per spawn point a day against the typical mob within 10 levels."""

    def test_the_newest_count_of_each_mob(self):
        from tests.test_wowhead_items import page, row
        from wfm import wowhead_items as wi
        data = {'items': {
            '1': page('Cloth', {'dropped-by': {'kind': 'npc', 'rows': [row(500, 3, 100), row(501, 1, 40)]}}, read='2026-11-14'),
            '2': page('Egg', {'dropped-by': {'kind': 'npc', 'rows': [row(500, 9, 300)]}}, read='2026-12-06'),
            '3': page('Hide', {'skinned-from': {'kind': 'npc', 'rows': [row(501, 5, 999)]}}, read='2026-12-10')},
            'npcs': {'501': page('Mob 501', {'drops': {'kind': 'item', 'rows': [row(7, 2, 60), row(8, 1, 60)]}},
                                 read='2026-11-20')}}
        t = wi.mob_traffic(data)
        self.assertEqual(t[500], {'loots': 300, 'read': '2026-12-06'})       # the newer page: the bigger window
        self.assertEqual(t[501], {'loots': 60, 'read': '2026-11-20'})        # its own page; skins are not kills

    def test_loots_a_spawn_point_a_day(self):
        """300 loots by 6 Dec, 30 days after Forever opened (6 Nov), over 4 open-world spawn points: 2.5 a point a day."""
        from tests.test_wowhead_items import page, row
        w = make_world({})
        w.gamedata.zones[ZONE] = 'Stranglethorn Vale'
        w.forever_pages = {'items': {'2': page('Egg', {'dropped-by': {'kind': 'npc', 'rows': [row(500, 9, 300)]}},
                                                read='2026-12-06')}}
        w.questie.npcs[500] = {'name': 'Mob', 'maxLevel': 45, 'spawns': {ZONE: [[1, 1], [2, 2], [3, 3], [4, 4], [-1, -1]]}}
        t = Engine(w, dict(ESET)).traffic()[500]
        self.assertEqual((t['points'], t['days'], t['per_day'], t['level']), (4, 30, 2.5, 45))

    def engine(self, busy=7.0, **settings):
        """20 mobs at level 45 with 4 loots a point a day (typical: 4) and mob 1 with `busy`."""
        e = Engine(make_world({}), dict(ESET, **settings))
        tr = {100 + i: {'loots': 1, 'read': '2026-12-06', 'days': 30, 'points': 5, 'per_day': 4.0, 'level': 45}
              for i in range(20)}
        tr[1] = {'loots': 1, 'read': '2026-12-06', 'days': 30, 'points': 5, 'per_day': busy, 'level': 47}
        e._traffic = tr
        return e

    def test_the_share_of_a_busy_farm(self):
        """Typical 4 a day. Up to 1.25 x 4 = 5 counts as typical: all yours. 10 a day: 1.25 x 4 / 10 = half. 100 a day:
        0.05, held at a tenth."""
        self.assertEqual(self.engine(5.0).busy_share(1)[0], 1.0)
        share, info = self.engine(10.0).busy_share(1)
        self.assertEqual((share, info['typical'], info['mobs']), (0.5, 4.0, 21))
        self.assertEqual(self.engine(100.0).busy_share(1)[0], 0.1)
        self.assertEqual(self.engine(10.0, busy_farms=False).busy_share(1), (1.0, None))   # Settings: off

    def test_no_guess_without_enough_mobs_to_compare(self):
        e = self.engine(10.0)
        e._traffic = {k: v for k, v in e._traffic.items() if k in (1, 100, 101)}
        self.assertEqual(e.busy_share(1), (1.0, None))
        self.assertEqual(self.engine().busy_share(999), (1.0, None))        # no Wowhead count for it

    def test_a_busy_mob_row_kills_only_its_share(self):
        """60 kills an hour at a busy farm leaving half: 30, flagged; the value per kill stays."""
        from tests.test_engine import item
        from tests.test_wowhead_items import CLOTH, MOB_A, page, row
        from wfm import wowhead_items as wi
        w = make_world({})
        w.gamedata.items[CLOTH] = item(CLOTH, 'Mageweave Cloth', sell=250)
        w.forever_pages, _, _ = wi.merge({}, {str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [
            row(MOB_A, 30, 100, minlevel=40, maxlevel=40, location=[33])]}})})
        w.questie.npcs[MOB_A] = {'name': 'Busy Thing', 'minLevel': 40, 'maxLevel': 40, 'zoneID': 33,
                                 'spawns': {33: [[10 + i, 10] for i in range(20)]}}
        w.classic_respawn = {str(MOB_A): 5.0}

        def row_for(busy):
            e = Engine(w, dict(ESET, level=40, kills_per_hour=60))
            e._traffic = {100 + i: {'loots': 1, 'read': '2026-12-06', 'days': 30, 'points': 5, 'per_day': 4.0,
                                    'level': 40} for i in range(20)}
            e._traffic[MOB_A] = {'loots': 1, 'read': '2026-12-06', 'days': 30, 'points': 20, 'per_day': busy,
                                 'level': 40}
            return next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_A)
        quiet, busy = row_for(4.0), row_for(10.0)
        self.assertAlmostEqual(quiet.detail['kills_per_hour'], 60.0)
        self.assertAlmostEqual(busy.detail['kills_per_hour'], 30.0)
        self.assertEqual((busy.profit_unit, busy.gph), (quiet.profit_unit, int(quiet.profit_unit * 30)))
        self.assertIn('busy_farm', busy.flags)
        self.assertNotIn('busy_farm', quiet.flags)
        self.assertEqual((busy.detail['share'], busy.detail['kill_pace']), (0.5, 60.0))   # the area model's own pace
        self.assertIn('busy farm', busy.detail['pace_source'])

    def test_in_an_area_a_busy_mob_counts_as_fewer_spawn_points(self):
        """10 points each, 60 kills an hour alone, no cap; A leaves you half: 5 and 10 points, L = 1 / (15/60) = 4: 20
        and 40 kills, the mob beside it fills the time."""
        mobs = [{'pace': 60, 'respawn': None, 'value': 100, 'steady': 100, 'share': 0.5},
                {'pace': 60, 'respawn': None, 'value': 100, 'steady': 100}]
        a = farmareas.evaluate(mobs, {0: 10, 1: 10})
        self.assertEqual([round(a['per'][i]['kills'], 6) for i in (0, 1)], [20, 40])
        self.assertEqual(a['per'][0]['points'], 10)                          # shown as its real spawn points
