"""Wowhead Forever pages read by hand (wfm/wowhead_items.py), node yields from them (nodes.combine), coverage, and
the importer for pages read out of the Wowhead tab. Names and numbers are made up; rates are worked out by hand."""
import json
import tempfile
import unittest
from pathlib import Path

from wfm import coverage, nodes, wowhead_items as wi

RUNE, CLOTH, ORE, STONE, GEM, HIDE = 20520, 4338, 3858, 7912, 1705, 4235
VEIN, POOL = 2040, 180682
MOB_A, MOB_B = 10901, 4825


def row(i, count, outof, **kw):
    return {'id': i, 'count': count, 'outof': outof, **kw}


def page(name, tabs, read='2026-11-14', url=None):
    return {'name': name, 'url': url or 'https://www.wowhead.com/forever/item=1', 'read': read, 'tabs': tabs}


def cloth_page(read='2026-11-14'):
    return page('Mageweave Cloth', {
        'dropped-by': {'kind': 'npc', 'total': 5, 'classic': 1, 'rows': [
            row(MOB_A, 30, 100, name='Mob A', minlevel=40, maxlevel=41, location=[33], stack={'1': 75, '2': 25}),
            row(MOB_B, 4, 40, name='Mob B', location=[17]),
            row(99, 2, 6, name='Barely seen')]},                       # 6 loots: left out
        'comments': {'rows': [{'id': 1}]},                                # not a source tab
    }, read=read)


class CleanAndMergeTests(unittest.TestCase):
    def test_keeps_source_tabs_and_drops_tiny_samples(self):
        data, saved, problems = wi.merge({}, {str(CLOTH): cloth_page()})
        self.assertEqual((saved, problems), ([f'item={CLOTH}'], []))
        tab = data['items'][str(CLOTH)]['tabs']['dropped-by']
        self.assertEqual([r['id'] for r in tab['rows']], [MOB_A, MOB_B])  # most looted first
        self.assertEqual((tab['total'], tab['classic'], tab['small']), (5, 1, 1))
        self.assertNotIn('comments', data['items'][str(CLOTH)]['tabs'])

    def test_old_pages_without_kind_use_the_tab_name(self):
        p = page('Heavy Hide', {'skinned-from': {'total': 1, 'classic': 0, 'rows': [row(MOB_A, 5, 50)]}})
        data, _, _ = wi.merge({}, {str(HIDE): p})
        self.assertEqual(data['items'][str(HIDE)]['tabs']['skinned-from']['kind'], 'npc')

    def test_a_bad_field_skips_the_whole_page(self):
        bad = cloth_page()
        bad['tabs']['dropped-by']['rows'][0]['count'] = '30'
        for key, p in ((str(CLOTH), bad), ('item=7', page('X', {}, url='https://evil.example/x')),
                       ('spell=5', page('X', {})), (str(RUNE), {**page('X', {}), 'read': 'today'})):
            data, saved, problems = wi.merge({}, {key: p})
            self.assertEqual(saved, [], key)
            self.assertEqual(len(problems), 1, key)

    def test_a_newer_read_is_never_replaced_by_an_older_one(self):
        data, _, _ = wi.merge({}, {str(CLOTH): cloth_page('2026-11-14')})
        data, saved, problems = wi.merge(data, {f'item={CLOTH}': cloth_page('2026-11-01')})
        self.assertEqual(saved, [])
        self.assertIn('newer read', problems[0])
        data, saved, _ = wi.merge(data, {str(CLOTH): cloth_page('2026-11-20')})
        self.assertEqual(data['items'][str(CLOTH)]['read'], '2026-11-20')

    def test_object_and_npc_pages_have_their_own_sections(self):
        data, saved, _ = wi.merge({}, {f'object={VEIN}': page('Mithril Deposit', {'contains': {'kind': 'item', 'rows': [
            row(ORE, 90, 100)]}}), f'npc={MOB_A}': page('Mob A', {'drops': {'kind': 'item', 'rows': [row(CLOTH, 30, 100)]}})})
        self.assertEqual(sorted(saved), [f'npc={MOB_A}', f'object={VEIN}'])
        self.assertEqual((wi.page_ids(data, 'objects'), wi.page_ids(data, 'npcs'), wi.page_ids(data)), ({VEIN}, {MOB_A}, set()))

    def test_save_and_load_round_trip(self):
        data, _, _ = wi.merge({}, {str(CLOTH): cloth_page(), f'object={VEIN}': page('Vein', {'contains': {
            'kind': 'item', 'rows': []}})})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'pages.json'
            wi.save(data, path)
            back = wi.load(path)
            self.assertEqual(back['items'], data['items'])
            self.assertEqual(back['objects'], data['objects'])
            self.assertIn('Classic Era', back['_about'])


class TableTests(unittest.TestCase):
    def setUp(self):
        self.data, _, _ = wi.merge({}, {
            str(CLOTH): cloth_page(),
            str(ORE): page('Mithril Ore', {'mined-from-object': {'kind': 'object', 'rows': [row(VEIN, 160, 200, name='Mithril Deposit')]}}),
            str(STONE): page('Solid Stone', {'mined-from-object': {'kind': 'object', 'rows': [row(VEIN, 50, 200, stack={'1': 50, '3': 50})]}}),
        })

    def test_mob_drops_per_kill(self):
        mobs = wi.mob_drops(self.data)
        # 30 of 100 loots had it; stacks of 1 (75%) and 2 (25%) -> 1.25 each: 0.3 x 1.25 = 0.375 per kill
        self.assertAlmostEqual(mobs[MOB_A]['items'][CLOTH], 0.375)
        self.assertEqual((mobs[MOB_A]['looted'], mobs[MOB_A]['small_sample'], mobs[MOB_A]['zones']), (100, False, [33]))
        self.assertAlmostEqual(mobs[MOB_B]['items'][CLOTH], 0.1)
        self.assertTrue(mobs[MOB_B]['small_sample'])                   # 40 loots < 50
        self.assertFalse(mobs[MOB_A]['complete'])

    def test_object_yields_from_item_pages(self):
        vein = wi.object_yields(self.data)[VEIN]
        self.assertAlmostEqual(vein['items'][ORE], 0.8)                 # 160 / 200
        self.assertAlmostEqual(vein['items'][STONE], 0.5)               # 50 / 200 x average stack 2
        self.assertFalse(vein['complete'])

    def test_a_node_page_replaces_what_item_pages_said(self):
        data, _, _ = wi.merge(self.data, {f'object={VEIN}': page('Mithril Deposit', {'contains': {'kind': 'item', 'rows': [
            row(ORE, 290, 300), row(GEM, 6, 300)]}})})
        vein = wi.object_yields(data)[VEIN]
        self.assertTrue(vein['complete'])
        self.assertEqual(set(vein['items']), {ORE, GEM})               # the stone rows from item pages are gone
        self.assertEqual(vein['looted'], 300)
        self.assertEqual(wi.covered_by_objects(data), {ORE, GEM})

    def test_per_item_the_bigger_sample_wins_over_the_mobs_own_page(self):
        """2026-12-06: Plague Monstrosity's own page (12 Essences of Water in 75 kills) beat the Essence of Water page
        read later (43 in 398) only because it was the mob's page."""
        ESSENCE, GREY = 7080, 4865
        data, _, _ = wi.merge(self.data, {
            str(ESSENCE): page('Essence of Water', {'dropped-by': {'kind': 'npc', 'rows': [
                row(MOB_A, 43, 398, name='Mob A', location=[33])]}}, read='2026-12-06'),
            f'npc={MOB_A}': page('Mob A', {'drops': {'kind': 'item', 'rows': [
                row(ESSENCE, 12, 75), row(GREY, 30, 75)]}}, read='2026-11-27')})
        mob = wi.mob_drops(data)[MOB_A]
        self.assertTrue(mob['complete'])
        self.assertAlmostEqual(mob['items'][ESSENCE], 43 / 398)        # the item page: 398 kills beat 75
        self.assertEqual(mob['counts'][ESSENCE], (43, 398))
        self.assertAlmostEqual(mob['items'][GREY], 30 / 75)            # only on the mob's page: kept
        # Mageweave Cloth's page: 30 in 100 kills, more than the mob page's 75 that never saw it: added
        self.assertAlmostEqual(mob['items'][CLOTH], 0.375)
        self.assertEqual(mob['from_item_pages'], {ESSENCE, CLOTH})
        self.assertEqual((mob['looted'], mob['small_sample'], mob['read']), (398, False, '2026-11-14'))
        self.assertEqual(mob['own_looted'], 75)                        # shown beside it: "398 (its own page: 75)"

    def test_the_mobs_own_page_wins_when_its_sample_is_bigger(self):
        ESSENCE = 7080
        data, _, _ = wi.merge(self.data, {
            str(ESSENCE): page('Essence of Water', {'dropped-by': {'kind': 'npc', 'rows': [
                row(MOB_A, 17, 129, name='Mob A')]}}),
            f'npc={MOB_A}': page('Mob A', {'drops': {'kind': 'item', 'rows': [row(ESSENCE, 85, 617)]}})})
        mob = wi.mob_drops(data)[MOB_A]
        self.assertAlmostEqual(mob['items'][ESSENCE], 85 / 617)
        # Mageweave Cloth: the item page saw it in 100 kills, the mob's own page in 617 kills never did: left out
        self.assertNotIn(CLOTH, mob['items'])
        self.assertEqual((mob['from_item_pages'], mob['looted'], mob['own_looted']), (set(), 617, 617))

    def test_a_node_page_without_stack_sizes_keeps_the_item_pages_average_stack(self):
        """2026-12-10: the Marefoil node's own page (Marefoil in 323 of 368 gathers, no stack sizes) beat the Marefoil
        page (304 of 348, 1-3 each) and the node fell from 1.81 Marefoil a gather to 0.88."""
        HERB, NODE, OTHER = 248823, 566788, 13463
        data, _, _ = wi.merge({}, {
            str(HERB): page('Marefoil', {'gathered-from-object': {'kind': 'object', 'rows': [
                row(NODE, 304, 348, stack={'1': 29.934, '2': 33.553, '3': 36.513})]}}, read='2026-12-09'),
            f'object={NODE}': page('Marefoil', {'herbalism': {'kind': 'item', 'rows': [
                row(OTHER, 341, 368), row(HERB, 323, 368)]}}, read='2026-12-10')})
        node = wi.object_yields(data)[NODE]
        # 1 x 29.934% + 2 x 33.553% + 3 x 36.513% = 2.066 each; 323 / 368 = 0.878 of gathers: 1.81 a gather
        self.assertAlmostEqual(node['items'][HERB], 323 / 368 * 2.06579, places=4)
        self.assertEqual(node['counts'][HERB], (323, 368))              # how often: still the bigger sample
        self.assertEqual(node['stacks_from_other'], {HERB})
        self.assertEqual(node['from_item_pages'], set())
        self.assertAlmostEqual(node['items'][OTHER], 341 / 368)          # no page gives its stacks: as counted
        self.assertIsNone(node['stacks'][OTHER])

    def test_an_item_page_without_stack_sizes_keeps_the_own_pages_average_stack(self):
        ESSENCE = 7080
        data, _, _ = wi.merge(self.data, {
            str(ESSENCE): page('Essence of Water', {'dropped-by': {'kind': 'npc', 'rows': [
                row(MOB_A, 43, 398, name='Mob A')]}}),
            f'npc={MOB_A}': page('Mob A', {'drops': {'kind': 'item', 'rows': [
                row(ESSENCE, 12, 75, stack={'1': 50, '2': 50})]}})})
        mob = wi.mob_drops(data)[MOB_A]
        self.assertAlmostEqual(mob['items'][ESSENCE], 43 / 398 * 1.5)    # the item page's rate, 1.5 each
        self.assertEqual(mob['counts'][ESSENCE], (43, 398))
        self.assertEqual(mob['from_item_pages'], {ESSENCE, CLOTH})
        self.assertEqual(mob['stacks_from_other'], {ESSENCE})

    def test_stack_sizes_on_both_pages_or_neither_change_nothing(self):
        mob_page = page('Mob A', {'drops': {'kind': 'item', 'rows': [row(CLOTH, 300, 1000, stack={'1': 100})]}})
        mob = wi.mob_drops(wi.merge(self.data, {f'npc={MOB_A}': mob_page})[0])[MOB_A]
        self.assertAlmostEqual(mob['items'][CLOTH], 0.3)                 # its own spread: 1 each, not the 1.25
        self.assertEqual(mob['stacks_from_other'], set())
        vein = wi.object_yields(wi.merge(self.data, {f'object={VEIN}': page('Mithril Deposit', {'contains': {
            'kind': 'item', 'rows': [row(ORE, 290, 300)]}})})[0])[VEIN]
        self.assertAlmostEqual(vein['items'][ORE], 290 / 300)            # Mithril Ore's page gave none either
        self.assertEqual(vein['stacks_from_other'], set())

    def test_a_drop_the_mobs_cut_page_may_not_show_is_kept_from_the_item_page(self):
        many = [row(30000 + i, 100 - i, 617) for i in range(wi.MAX_ROWS)]   # Wowhead showed 200, the reader kept 60
        data, _, _ = wi.merge(self.data, {f'npc={MOB_A}': page('Mob A', {'drops': {'kind': 'item', 'total': 200,
                                                                                    'rows': many}})})
        mob = wi.mob_drops(data)[MOB_A]
        self.assertAlmostEqual(mob['items'][CLOTH], 0.375)             # 100 kills < 617, but the page was cut
        self.assertEqual(mob['from_item_pages'], {CLOTH})

    def test_disenchanting_tabs_survive_the_import_and_are_read_back(self):
        """Checklist B15 (2026-12-07): an item page's Disenchanting tab (Glowstar Rod, disenchanted 59 times)."""
        ROD, ESSENCE, DUST_, SHARD = 15281, 16203, 16204, 14344
        data, saved, problems = wi.merge({}, {f'item={ROD}': page('Glowstar Rod', {'disenchanting': {
            'kind': 'item', 'note': 'This item has been disenchanted 59 times.', 'rows': [
                row(ESSENCE, 46, 59, stack={'1': 50.0, '2': 34.783, '3': 15.217}), row(DUST_, 12, 59),
                row(SHARD, 1, 59)]}}, read='2026-12-07')})
        self.assertEqual((saved, problems), ([f'item={ROD}'], []))
        de = wi.disenchants(data)[ROD]
        self.assertEqual((de['times'], de['small_sample'], de['read']), (59, False, '2026-12-07'))
        # 46 of 59 with stacks of 1-3 (1.652 on average): 1.288 a disenchant
        self.assertAlmostEqual(de['items'][ESSENCE], 46 / 59 * 1.65217, places=3)
        self.assertAlmostEqual(de['items'][DUST_], 12 / 59)
        self.assertEqual(de['counts'][SHARD], (1, 59))
        few, _, _ = wi.merge({}, {f'item={ROD}': page('Glowstar Rod', {'disenchanting': {'kind': 'item', 'rows': [
            row(ESSENCE, 10, 13)]}})})
        self.assertTrue(wi.disenchants(few)[ROD]['small_sample'])          # 13 disenchants < 50
        self.assertEqual(wi.disenchants(self.data), {})                    # no page with the tab: nothing

    def test_skinning_rows_join_the_skinning_snapshot(self):
        data, _, _ = wi.merge({}, {str(HIDE): page('Heavy Hide', {'skinned-from': {'kind': 'npc', 'rows': [
            row(MOB_A, 20, 400, name='Mob A', minlevel=30, maxlevel=31, location=[400])]}})})
        snap = {'items': {'783': {'name': 'Light Hide', 'npcs': []}}, 'not_read': {str(HIDE): 'Heavy Hide', '8167': 'Turtle Scale'}}
        out = wi.merge_skinning(snap, data)
        self.assertEqual(set(out['items']), {'783', str(HIDE)})
        self.assertEqual(out['not_read'], {'8167': 'Turtle Scale'})
        self.assertEqual(out['items'][str(HIDE)]['npcs'][0], {'npc': MOB_A, 'name': 'Mob A', 'count': 20, 'outof': 400,
                                                               'min_level': 30, 'max_level': 31, 'zones': [400]})
        self.assertEqual(snap['not_read'], {str(HIDE): 'Heavy Hide', '8167': 'Turtle Scale'}, 'input left alone')

    def test_skinning_rows_are_combined_mob_by_mob(self):
        data, _, _ = wi.merge({}, {str(HIDE): page('Heavy Hide', {'skinned-from': {'kind': 'npc', 'rows': [
            row(MOB_A, 25, 500), row(99, 3, 30)]}}, read='2026-11-14')})
        snap = {'items': {str(HIDE): {'name': 'Heavy Hide', 'checked': '2026-11-13', 'npcs': [
            {'npc': MOB_A, 'name': 'Mob A', 'count': 20, 'outof': 400, 'min_level': 30, 'max_level': 31, 'zones': [400]},
            {'npc': MOB_B, 'name': 'Mob B', 'count': 9, 'outof': 300, 'min_level': 30, 'max_level': 31, 'zones': [400]}]}}}
        npcs = {r['npc']: r for r in wi.merge_skinning(snap, data)['items'][str(HIDE)]['npcs']}
        self.assertEqual(set(npcs), {MOB_A, MOB_B, 99})                 # nothing lost
        self.assertEqual((npcs[MOB_A]['count'], npcs[MOB_A]['outof']), (25, 500))   # the newer read wins

    def test_a_mob_page_skinning_tab_replaces_the_leather_lists(self):
        """A mob's own page lists every item its skins gave; a leather page only its 30-40 most skinned mobs (2026-11-26:
        Ridge Stalker was on none, so the app counted no skin for it)."""
        from wfm import skinning
        pristine = 249428
        data, _, _ = wi.merge(self.data, {f'npc={MOB_A}': {**page('Mob A', {'skinning': {'kind': 'item', 'rows': [
            row(HIDE, 60, 120), row(pristine, 12, 120, stack={'2': 50, '3': 50})]}}), 'facts': {'level': [40, 41]}},
            f'npc={MOB_B}': page('Mob B', {'drops': {'kind': 'item', 'rows': [row(CLOTH, 4, 40)]}})})
        snap = {'items': {str(HIDE): {'name': 'Heavy Hide', 'checked': '2026-11-13', 'npcs': [
            {'npc': MOB_A, 'name': 'Mob A', 'count': 20, 'outof': 400, 'min_level': 30, 'max_level': 31, 'zones': [400]},
            {'npc': MOB_B, 'name': 'Mob B', 'count': 9, 'outof': 300, 'min_level': 30, 'max_level': 31, 'zones': [400]}]}}}
        out = wi.merge_skinning(snap, data)
        self.assertEqual(set(out['mob_pages']), {MOB_A}, 'only a page with a Skinning tab')
        self.assertEqual(out['items'], snap['items'], "the leather lists stay as their pages show (coverage reads them)")
        mobs = skinning.mobs(out)
        a = mobs[MOB_A]
        self.assertTrue(a['own_page'])
        self.assertAlmostEqual(a['items'][HIDE], 0.5)                   # 60 of 120 skins
        self.assertAlmostEqual(a['items'][pristine], 0.25)              # 12 of 120, 2 or 3 at a time: 0.1 x 2.5
        self.assertEqual((a['skinned'], a['min_level'], a['max_level'], a['zones']), (120, 40, 41, [33]))
        self.assertAlmostEqual(mobs[MOB_B]['items'][HIDE], 0.03)        # no Skinning tab read: the leather list stays
        self.assertNotIn('mob_pages', wi.merge_skinning(snap, self.data))


class NodeCombineTests(unittest.TestCase):
    def test_forever_replaces_classic_item_by_item(self):
        classic = {ORE: 2.4, STONE: 0.9, GEM: 0.06}
        items, src = nodes.combine(classic, {'items': {ORE: 0.8}, 'complete': False}, 3.0, ORE)
        self.assertAlmostEqual(items[ORE], 2.4)                         # 0.8 per gather x 3 gathers (Classic)
        self.assertEqual(src, {ORE: 'forever', STONE: 'classic', GEM: 'classic'})

    def test_a_complete_node_page_drops_the_classic_table(self):
        items, src = nodes.combine({ORE: 2.4, STONE: 0.9}, {'items': {ORE: 0.9, GEM: 0.02}, 'complete': True}, 2.0, ORE)
        self.assertEqual(set(items), {ORE, GEM})
        self.assertAlmostEqual(items[GEM], 0.04)
        self.assertEqual(set(src.values()), {'forever'})

    def test_nothing_known_counts_one_of_its_herb_or_ore(self):
        self.assertEqual(nodes.combine({}, None, 1.0, ORE), ({ORE: 1.0}, {ORE: 'assumed'}))


class RowLimitTests(unittest.TestCase):
    """2026-12-11 (session 16): a tab of items keeps its long tail; a tab of sources keeps the 60 most looted."""

    def test_a_chests_contents_keep_their_tail(self):
        rows = [row(30000 + i, 200 - i, 3766) for i in range(89)]                # 89 Forever rows, 137 Classic
        data, _, _ = wi.merge({}, {'object=153454': page('Solid Chest', {'contains': {
            'kind': 'item', 'total': 226, 'classic': 137, 'rows': rows}})})
        tab = data['objects']['153454']['tabs']['contains']
        self.assertEqual(len(tab['rows']), 89)
        self.assertFalse(wi._was_cut(tab))                                     # 226 - 137 = 89: all of them

    def test_a_tab_of_sources_keeps_sixty(self):
        rows = [row(40000 + i, 50, 100 + i) for i in range(90)]
        data, _, _ = wi.merge({}, {str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': rows}})})
        self.assertEqual(len(data['items'][str(CLOTH)]['tabs']['dropped-by']['rows']), wi.MAX_ROWS)

    def test_was_cut(self):
        self.assertTrue(wi._was_cut({'total': 217, 'classic': 60, 'small': 0, 'rows': [{}] * 120}))   # reader kept 120
        self.assertFalse(wi._was_cut({'total': 35, 'classic': 21, 'small': 0, 'rows': [{}] * 14}))
        self.assertFalse(wi._was_cut({'total': 20, 'classic': 4, 'small': 2, 'rows': [{}] * 14}))   # small rows left out
        self.assertTrue(wi._was_cut({'rows': [{}] * 60}))                     # an old page without counts: at the cap


class MobFarmingTests(unittest.TestCase):
    """Engine.mob_spots: one row per mob from "Dropped by" counts, plus a skin you can take; kills/hour from Settings."""

    def world(self):
        from tests.test_engine import item, make_world
        w = make_world({})
        w.gamedata.items[CLOTH] = item(CLOTH, 'Mageweave Cloth', sell=250)        # worth 250c (vendor) to us
        w.gamedata.items[HIDE] = item(HIDE, 'Heavy Hide', sell=400)
        w.forever_pages, _, _ = wi.merge({}, {str(CLOTH): page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'rows': [
            row(MOB_A, 30, 100, minlevel=40, maxlevel=41, location=[33], stack={'1': 75, '2': 25}),
            row(MOB_B, 40, 80, minlevel=50, maxlevel=51, location=[33], classification=1)]}})})
        w.forever_skinning = {'items': {str(HIDE): {'npcs': [{'npc': MOB_A, 'name': 'Mob A', 'count': 50, 'outof': 100,
                                                              'min_level': 40, 'max_level': 41, 'zones': [33]}]}}}
        w.questie.npcs[MOB_A] = {'name': 'Jungle Stalker', 'minLevel': 40, 'maxLevel': 41, 'zoneID': 33}
        return w

    def rows(self, **settings):
        from tests.test_engine import SETTINGS
        from wfm.engine import Engine
        e = Engine(self.world(), dict(SETTINGS, level=40, kills_per_hour=60, **settings))
        return e, {o.detail['npc']: o for o in e.mob_spots({})}

    def test_value_per_kill_with_and_without_a_skin(self):
        e, rows = self.rows(professions={'Skinning': 300})
        cloth, hide = e.fish_value(CLOTH, {}), e.fish_value(HIDE, {})
        a = rows[MOB_A]
        # 30 of 100 kills, 1.25 a drop -> 0.375 cloth a kill; skinned: 50 of 100 skins gave a hide -> 0.5 a skin
        self.assertEqual(a.profit_unit, int(0.375 * cloth + 0.5 * hide))
        # kill speed: 60 an hour for a typical level 40 mob (1,752 health); this one is level 41 (1,902): 55.3 an hour
        self.assertEqual(a.gph, int((0.375 * cloth + 0.5 * hide) * 60 * 1752 / 1902))
        self.assertAlmostEqual(a.detail['kills_per_hour'], round(60 * 1752 / 1902, 1))
        self.assertIn('typical at level 41', a.detail['pace_source'])
        self.assertEqual(a.title, 'Kill Jungle Stalker in ' + e.gd.zones.get(33, 'zone 33'))
        self.assertTrue(a.doable)
        self.assertIn('drops_partial', a.flags)
        _, rows = self.rows(professions={})
        self.assertEqual(rows[MOB_A].profit_unit, int(0.375 * cloth))               # no Skinning: drops only
        self.assertIn('skin_extra', rows[MOB_A].flags)

    def test_a_skin_from_the_mobs_own_page_counts(self):
        """Mob B is on no leather page; its own page's Skinning tab gives the skin (level 51: needs 255)."""
        from tests.test_engine import SETTINGS
        from wfm.engine import Engine
        w = self.world()
        w.forever_pages, _, _ = wi.merge(w.forever_pages, {f'npc={MOB_B}': {**page('Mob B', {'skinning': {
            'kind': 'item', 'rows': [row(HIDE, 90, 100)]}}), 'facts': {'level': [50, 51]}}})
        w.forever_skinning = wi.merge_skinning({}, w.forever_pages)
        e = Engine(w, dict(SETTINGS, level=40, kills_per_hour=60, professions={'Skinning': 300}))
        b = next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_B)
        hide = e.fish_value(HIDE, {})
        self.assertTrue(b.detail['can_skin'])
        self.assertEqual(b.detail['skin_needed'], 255)
        self.assertEqual(b.detail['skin_value'], int(0.9 * hide))
        e2 = Engine(w, dict(SETTINGS, level=40, kills_per_hour=60, professions={'Skinning': 250}))
        b2 = next(o for o in e2.mob_spots({}) if o.detail['npc'] == MOB_B)
        self.assertFalse(b2.detail['can_skin'])                                     # 250 < 255
        self.assertIn('skin_extra', b2.flags)

    def test_elites_and_mobs_far_above_you_stay_out_of_top_picks(self):
        from wfm.engine import Engine
        e, rows = self.rows()
        b = rows[MOB_B]
        self.assertFalse(b.doable)                                                  # level 51, you are 40
        self.assertIn('elite', b.flags)
        self.assertIsNone(b.gph)                    # can't be killed 60 times an hour: value per kill only
        self.assertGreater(b.profit_unit, 0)
        self.assertFalse(Engine._hourly_ok(b))
        self.assertTrue(Engine._hourly_ok(rows[MOB_A]))

    def test_a_floor_never_sets_your_time_value(self):
        # only some drops are counted (no coins, gray items), so mob rows stay out of "what an hour is worth"
        e, _ = self.rows()
        e.run()
        self.assertEqual(e.time_value_source, 'default')

    def test_rare_drops_are_shown_apart_and_left_out_of_the_ranking(self):
        """The user, 2026-11-28: consistent farms (Essence of Water, about 1 in 7 kills), not extremely low drops (an
        epic in hundreds of kills); target 100g an hour. Mob A: cloth 0.375 a kill (about 21 an hour: steady) and a
        gem in 1 of 300 kills (0.18 an hour: rare) worth 100g to a vendor."""
        from tests.test_engine import SETTINGS, item
        from wfm.engine import Engine
        gem = 12800
        w = self.world()
        w.gamedata.items[gem] = item(gem, 'Azerothian Diamond', sell=1000000)
        w.forever_pages, _, _ = wi.merge(w.forever_pages, {str(gem): page('Azerothian Diamond', {'dropped-by': {
            'kind': 'npc', 'rows': [row(MOB_A, 1, 300, minlevel=40, maxlevel=41, location=[33])]}})})
        e = Engine(w, dict(SETTINGS, level=40, kills_per_hour=60, professions={}))
        a = next(o for o in e.mob_spots({}) if o.detail['npc'] == MOB_A)
        pace = a.detail['kills_per_hour']
        drops = {d['item_id']: d for d in a.detail['drops']}
        self.assertEqual(drops[gem]['per_kill'], 0.0033)                              # 1 in 300, as the row keeps it
        steady, rare = 0.375 * e.fish_value(CLOTH, {}), 0.0033 * 1000000
        self.assertEqual(a.gph, int((steady + rare) * 60 * 1752 / 1902))              # gold an hour keeps every drop
        self.assertEqual(a.detail['steady_gph'], int(steady * 60 * 1752 / 1902))
        self.assertEqual(a.detail['rare_gph'], int(rare * 60 * 1752 / 1902))
        self.assertIn('rare_drops', a.flags)                                          # over half the gold is rare
        self.assertTrue(drops[gem]['rare'])
        self.assertFalse(drops[CLOTH]['rare'])
        self.assertAlmostEqual(drops[gem]['per_hour'], round(pace / 300, 2))
        self.assertEqual(a.detail['rare_items'][0], {'item_id': gem, 'name': 'Azerothian Diamond', 'one_in': 300,
                                                     'per_hour': drops[gem]['per_hour']})
        score, rank = e.rank(a)
        self.assertEqual(rank['base'], a.detail['steady_gph'])                        # ranked by the steady part
        self.assertIn('steady gold per hour', rank['basis'])
        self.assertNotIn('meets_target', a.flags)                                     # far under 100g an hour
        e2 = Engine(w, dict(SETTINGS, level=40, kills_per_hour=60, professions={}, farm_target_gold=0.5))
        a2 = next(o for o in e2.mob_spots({}) if o.detail['npc'] == MOB_A)
        self.assertIn('meets_target', a2.flags)                                       # 52c steady an hour >= 50c
        self.assertEqual(a2.detail['target'], 5000)


class UpsideTests(unittest.TestCase):
    """Rows priced at the lower of the two prices show "up to" the profit at the lowest listing."""

    def test_vendor_flip_up_to(self):
        from tests.test_engine import MAT_VENDOR, SETTINGS, make_world
        from wfm.engine import Engine
        prices = {MAT_VENDOR: {'numAuctions': 5, 'minBuyout': 100, 'marketValue': 100, 'regionMarketValue': 90,
                               'regionSale': 50, 'regionSoldPerDay': 10, 'regionSalePercent': 0.5}}
        e = Engine(make_world(prices), dict(SETTINGS, sale_price_basis='lower'))
        o = next(o for o in e.vendor_flips() if o.item_id == MAT_VENDOR)
        e.add_upside(o)
        # vendor price 10c; usual sale 50c -> 47c after the 5% cut: 37c each; lowest listing 100c -> 95c: 85c
        self.assertEqual(o.profit_unit, 37)
        self.assertEqual((o.detail['upside']['profit_unit'], o.detail['upside']['price']), (85, 100))
        self.assertEqual(o.detail['upside']['daily'], int(85 * o.units_day))
        e2 = Engine(make_world(prices), dict(SETTINGS, sale_price_basis='min_buyout'))
        o2 = next(o for o in e2.vendor_flips() if o.item_id == MAT_VENDOR)
        e2.add_upside(o2)
        self.assertEqual(o2.profit_unit, 85)
        self.assertNotIn('upside', o2.detail)


class SkinningFromItemPagesTests(unittest.TestCase):
    def test_a_mob_of_unknown_level_is_not_doable(self):
        from wfm import skinning
        table = {7: {'npc': 7, 'name': 'Thicket Lurker', 'min_level': 0, 'max_level': 0, 'zones': [16732],
                     'skinned': 500, 'items': {HIDE: 0.5}},
                 8: {'npc': 8, 'name': 'Known Boar', 'min_level': 30, 'max_level': 31, 'zones': [16732],
                     'skinned': 400, 'items': {HIDE: 0.4}}}
        spot = skinning.spots(table, lambda i, share=1.0: 100, str, 300, 60)[0]
        mobs = {m['npc']: m for m in spot['mobs']}
        self.assertFalse(mobs[7]['can_kill'] or mobs[7]['can_skin'])
        self.assertTrue(mobs[8]['can_kill'] and mobs[8]['can_skin'])
        self.assertEqual((spot['min_level'], spot['max_level'], spot['value']), (30, 31, 40))   # only the known mob


class CoverageTests(unittest.TestCase):
    def test_node_pages_cover_mining_but_not_mob_drops(self):
        kinds = {'mining', 'drops'}
        self.assertEqual(coverage.covered_kinds(ORE, kinds, set(), set(), set(), {ORE}), {'mining'})
        self.assertEqual(coverage.covered_kinds(ORE, kinds, set(), set(), {ORE}, set()), kinds)


class ImportTests(unittest.TestCase):
    """Pages read out of the Wowhead tab, saved with `python -m wfm.wowhead_items import <file>`."""

    def test_compact_rows_are_expanded(self):
        p = page('Mageweave Cloth', {'dropped-by': {'kind': 'npc', 'total': 2, 'classic': 0, 'small': 3, 'rows': [
            [MOB_A, 30, 100, 40, 41, 33, 1, {'1': 75, '2': 25}], [MOB_B, 4, 40, None, None, [17, 18]]]}})
        data, saved, problems = wi.merge({}, {f'item={CLOTH}': p})
        self.assertEqual(problems, [])
        rows = data['items'][str(CLOTH)]['tabs']['dropped-by']['rows']
        self.assertEqual(rows[0], {'id': MOB_A, 'count': 30, 'outof': 100, 'minlevel': 40, 'maxlevel': 41,
                                   'classification': 1, 'location': [33], 'stack': {'1': 75.0, '2': 25.0}})
        self.assertEqual(rows[1], {'id': MOB_B, 'count': 4, 'outof': 40, 'location': [17, 18]})
        self.assertEqual(data['items'][str(CLOTH)]['tabs']['dropped-by']['small'], 3)

    def test_import_file_merges_and_saves(self):
        with tempfile.TemporaryDirectory() as d:
            src, target = Path(d) / 'batch.json', Path(d) / 'pages.json'
            src.write_text(json.dumps({str(CLOTH): cloth_page(), 'item=1': {'tabs': 'x'}}), encoding='utf-8')
            saved, problems, total = wi.import_file(src, target)
            self.assertEqual((saved, len(problems), total['items']), ([f'item={CLOTH}'], 1, 1))
            self.assertIn(str(CLOTH), wi.load(target)['items'])


class VendorPageTests(unittest.TestCase):
    """A vendor's Sells tab (checklist A0, 2026-11-20): what it sells in Forever, the stock, the price."""
    MODULATOR, CARROT, SCHEMATIC, PATTERN, OTHER = 4363, 11122, 264211, 215369, 6270
    KORGAR, WIZZLE, FIZZLE = 260565, 4453, 248200

    def pages(self):
        url = 'https://www.wowhead.com/forever/npc=1'
        return {f'npc={self.KORGAR}': {**page("Kor'gar", {}, url=url), 'sells': [[self.MODULATOR, 2, 210, 0],
                                                                                [self.OTHER, -1, 100]]},
                f'npc={self.WIZZLE}': {**page('Wizzle Brassbolts', {}, url=url), 'sells': [[self.CARROT, -1, 28650, 0]]},
                f'npc={self.FIZZLE}': {**page('Fizzlefuse', {}, url=url),
                                       'sells': [[self.SCHEMATIC, -1, 0, 0], [self.PATTERN, -1, 500, 0, 1]]}}

    def test_sells_rows_are_kept_and_checked(self):
        data, saved, problems = wi.merge({}, self.pages())
        self.assertEqual(problems, [])
        self.assertEqual(data['npcs'][str(self.KORGAR)]['sells'][0], {'id': self.MODULATOR, 'stock': 2, 'cost': 210})
        lists = wi.vendor_lists(data)
        self.assertEqual(sorted(lists), [self.WIZZLE, self.FIZZLE, self.KORGAR])
        self.assertEqual(lists[self.FIZZLE][self.PATTERN], {'id': self.PATTERN, 'stock': -1, 'cost': 500, 'other_cost': True})
        bad = self.pages()
        bad[f'npc={self.KORGAR}']['sells'][0][1] = -5                    # a stock below -1 is not a stock
        self.assertEqual(wi.merge({}, bad)[2][0].split(':')[0], f'npc={self.KORGAR}')

    def test_the_forever_list_decides_who_sells_what(self):
        from types import SimpleNamespace
        from tests.test_engine import SETTINGS, item, make_world
        from wfm.engine import Engine
        from wfm.questie import QuestieDB
        w = make_world({}, [])
        for i in (self.MODULATOR, self.CARROT, self.SCHEMATIC, self.PATTERN, self.OTHER):
            w.gamedata.items[i] = item(i, f'Item {i}', buy=300)
        # QuestieDB: Wizzle and Kor'gar sell the Modulator; Borya-like 3364 (unread) sells the other; Fizzlefuse the schematic
        w.questie = QuestieDB(items={self.MODULATOR: {'vendors': [self.WIZZLE, self.KORGAR]}, self.OTHER: {'vendors': [3364]},
                                     self.SCHEMATIC: {'vendors': [self.FIZZLE]}, self.PATTERN: {'vendors': [self.FIZZLE]}},
                              npcs={n: {'name': f'NPC {n}', 'friendlyToFaction': 'AH', 'zoneID': 1}
                                    for n in (self.WIZZLE, self.KORGAR, self.FIZZLE, 3364)})
        w.forever_pages = wi.merge({}, self.pages())[0]
        e = Engine(w, dict(SETTINGS))
        v = e.vendors_for(self.MODULATOR)
        self.assertEqual([(x['npc'], x['stock'], x['stock_known'], x['stock_source']) for x in v],
                         [(self.KORGAR, 2, True, 'Wowhead Forever')])            # Wizzle's Forever page lacks it
        self.assertEqual(e.vendor_price(self.MODULATOR)[0], 210)                 # the page's price, not the file's 300
        self.assertIn('vendor_price_wowhead', e.vendor_flags(self.MODULATOR))
        self.assertEqual(e.vendor_stock_cap(self.MODULATOR), 2)
        # Kor'gar's page adds a vendor QuestieDB didn't list; unlimited is known, not a stock
        other = {x['npc']: x for x in e.vendors_for(self.OTHER)}
        self.assertEqual(sorted(other), [3364, self.KORGAR])
        self.assertEqual((other[self.KORGAR]['stock'], other[self.KORGAR]['stock_known']), (None, True))
        self.assertEqual(other[3364]['stock_source'], None)                       # unread: as before
        # sold for a currency or items, not gold: not a vendor to buy from with gold
        self.assertEqual(e.vendors_for(self.SCHEMATIC), [])
        self.assertEqual(e.vendors_for(self.PATTERN), [])
        self.assertIsNone(e.vendor_price(self.SCHEMATIC))

    def test_a_purchase_of_many_is_priced_per_item(self):
        # Jyn Stonehoof, 2026-11-27: Heavy Shot comes 200 a purchase for 45c; a made-up 20 a purchase at 5s, 3 a restock
        from tests.test_engine import SETTINGS, item, make_world
        from wfm.engine import Engine
        from wfm.questie import QuestieDB
        SHOT, BOLTS, JYN = 2519, 9001, 2997
        p = {f'npc={JYN}': {**page('Jyn Stonehoof', {}, url='https://www.wowhead.com/forever/npc=2997'),
                            'sells': [[SHOT, -1, 45, 0, 0, 200], [BOLTS, 3, 500, 0, 0, 20], [self.OTHER, -1, 100, 0, 0, 1]]}}
        data = wi.merge({}, p)[0]
        self.assertEqual(data['npcs'][str(JYN)]['sells'][0], {'id': SHOT, 'stock': -1, 'cost': 45, 'stack': 200})
        self.assertNotIn('stack', data['npcs'][str(JYN)]['sells'][2])               # one a purchase: not kept
        w = make_world({}, [])
        for i in (SHOT, BOLTS):
            w.gamedata.items[i] = item(i, f'Item {i}', buy=9999)
        w.questie = QuestieDB(items={}, npcs={JYN: {'name': 'Jyn Stonehoof', 'friendlyToFaction': 'H', 'zoneID': 1}})
        w.forever_pages = data
        e = Engine(w, dict(SETTINGS))
        self.assertEqual(e.vendor_price(BOLTS)[0], 25)                  # 5s for 20: 25c each, not 5s
        self.assertEqual(e.vendor_stock_cap(BOLTS), 60)                 # 3 purchases a restock = 60 bolts
        self.assertEqual(e.vendors_for(SHOT)[0]['wowhead_cost'], 45 / 200)

    def test_rows_with_no_loots_are_left_out_not_the_page(self):
        # Dark Iron Ore, 2026-11-27: six Dropped by rows read "count -1 of 0" (Wowhead has no Forever loots for them)
        p = page('Dark Iron Ore', {'dropped-by': {'kind': 'npc', 'total': 3, 'classic': 0,
                                                  'rows': [[8905, 217, 2028, 53, 54, [1584], 1, None],
                                                           [12018, -1, 0, 9999, 9999, [2717], 3, None],
                                                           row(9023, -1, 0)]}})
        data, saved, problems = wi.merge({}, {'item=11370': p})
        self.assertEqual((saved, problems), (['item=11370'], []))
        tab = data['items']['11370']['tabs']['dropped-by']
        self.assertEqual(([r['id'] for r in tab['rows']], tab['small']), ([8905], 2))


class EventVendorTests(unittest.TestCase):
    def test_javnir_nashak_comes_only_for_the_harvest_festival(self):
        # checklist A7, 2026-11-27: his Wowhead Forever page's one quest is a Harvest Festival quest
        from tests.test_engine import SETTINGS, item, make_world
        from wfm.engine import Engine
        from wfm.questie import QuestieDB
        FIREWORK, JAVNIR = 9313, 15012
        w = make_world({}, [])
        w.gamedata.items[FIREWORK] = item(FIREWORK, 'Green Firework', buy=20)
        w.questie = QuestieDB(items={FIREWORK: {'vendors': [JAVNIR]}},
                              npcs={JAVNIR: {'name': 'Javnir Nashak', 'friendlyToFaction': 'H', 'zoneID': 14,
                                             'spawns': {14: [[45.0, 10.0]]}}})
        e = Engine(w, dict(SETTINGS))
        self.assertTrue(e.vendors_for(FIREWORK)[0]['event'])
        self.assertIn('event_vendor', e.vendor_flags(FIREWORK) + tuple(e.cheapest(FIREWORK).flags))


class NpcFactsTests(unittest.TestCase):
    """An npc page's Quick Facts are kept for kill speed (2026-11-20): health and level as numbers, checked."""

    def page(self, facts):
        return {'npc=7132': {'name': 'Toxic Horror', 'url': 'https://www.wowhead.com/forever/npc=7132', 'read': '2026-11-20',
                             'tabs': {}, 'facts': facts}}

    def test_kept(self):
        data, saved, problems = wi.merge({}, self.page({'health': [3188, 3292], 'level': [53, 54],
                                                         'classification': 'Normal', 'text': 'Level: 53 - 54'}))
        self.assertEqual((saved, problems), (['npc=7132'], []))
        self.assertEqual(data['npcs']['7132']['facts'], {'health': [3188, 3292], 'level': [53, 54],
                                                         'classification': 'Normal', 'text': 'Level: 53 - 54'})

    def test_bad_numbers_skip_the_page(self):
        for bad in ({'health': '3188'}, {'health': [1, 2, 3]}, {'level': [500]}, 'Health: 3188'):
            data, saved, problems = wi.merge({}, self.page(bad))
            self.assertEqual(saved, [])
            self.assertEqual(len(problems), 1)


if __name__ == '__main__':
    unittest.main()
