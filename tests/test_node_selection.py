"""Which objects are herb and ore nodes (2026-12-07): GatherLite's types first, then the name. Forever's amber chunks in
Teldrassil give Copper Ore (Wowhead Forever: 1,841 of 1,919 and 740 of 786 gathers) but are named like no Classic
node, so the Mining rows missed them. Skill per node: the Classic table, else GatherLite's levels, else unknown.
The amber counts are Wowhead Forever's; the other names, ids and prices are made up. Money in copper."""
import unittest
from unittest import mock

from wfm import gatherlite, nodes, wowhead_items as wi
from wfm.engine import Engine

ORE, PYRITE, MOONPETAL = 2770, 249391, 990001
LARGE_AMBER, AMBER, VEIN, FROSTVEIN, ODDSTONE, MOONPETAL_A, MOONPETAL_B = 656333, 656332, 1731, 990101, 990102, 990201, 990202
TELDRASSIL, ELWYNN, WINTERSPRING, FELWOOD = 141, 12, 618, 361

NODES_LUA = '''InsertObject("ore", { 1731, 2055, 3763, 103713, 103714, 562111 }, "copper_vein", "Ore\\\\copper", { 1, 25, 50, 100 }, { "weak_copper_vein", "poor_copper_vein" })
-- Forever additions: keep distinct names and published minimum skills.
InsertObject("ore", { 656332 }, "chunk_of_amber", "Ore\\\\copper", { 1 })
InsertObject("ore", { 656333 }, "large_chunk_of_amber", "Ore\\\\copper", { 1 })
InsertObject("herb", { 176586, 176640, 180166 }, "mountain_silversage", "Herb\\\\mountain_silversage",
    { 280, 305, 330, 380 })
InsertObject("container", { 2744, 19018, 19017 }, "giant_clam", "Open\\\\Clam", nil)
InsertObject("container", { 626718, 626752 }, "dented_chest", "Open\\\\Chest", nil, nil, 2521)'''


class GatherLiteSkillTests(unittest.TestCase):
    def test_the_first_level_is_the_skill_a_node_needs(self):
        skills = gatherlite.parse_skills(NODES_LUA)
        self.assertEqual(skills[1731], 1)
        self.assertEqual(skills[562111], 1)                   # Poor Copper Vein: one of copper_vein's ids
        self.assertEqual((skills[AMBER], skills[LARGE_AMBER]), (1, 1))   # Forever-only: the minimum alone
        self.assertEqual(skills[180166], 280)                 # levels on the next line
        self.assertNotIn(2744, skills)                        # a chest (nil) needs no skill
        self.assertNotIn(626718, skills)
        # the types are read as before
        self.assertEqual(gatherlite.parse_types(NODES_LUA)[LARGE_AMBER], 'ore')


class NodeKindTests(unittest.TestCase):
    def test_gatherlite_type_first_then_the_name(self):
        herbs = {'Peacebloom'}
        self.assertIsNone(nodes.node_kind('Large Chunk of Amber', herbs))           # the name alone: no node
        self.assertEqual(nodes.node_kind('Large Chunk of Amber', herbs, 'ore'), 'mining')
        self.assertEqual(nodes.node_kind('Hyjal Bloom', herbs, 'herb'), 'herbalism')
        # a chest or a pool type says nothing: the name decides, as before
        self.assertIsNone(nodes.node_kind('Battered Chest', herbs, 'container'))
        self.assertEqual(nodes.node_kind('Copper Vein', herbs, 'container'), 'mining')
        self.assertEqual(nodes.node_kind('Ooze Covered Silver Vein', herbs), 'mining')
        self.assertEqual(nodes.node_kind('Peacebloom', herbs), 'herbalism')

    def test_skill_from_the_classic_table_then_gatherlite(self):
        self.assertEqual(nodes.node_skill_from('Tin Vein', 99), (65, 'classic'))     # the table wins where it knows
        self.assertEqual(nodes.node_skill_from('Ooze Covered Gold Vein'), (155, 'classic'))
        self.assertEqual(nodes.node_skill_from('Large Chunk of Amber', 1), (1, 'gatherlite'))
        self.assertEqual(nodes.node_skill_from('Cold Iron Deposit', 125), (125, 'gatherlite'))
        self.assertEqual(nodes.node_skill_from('Marefoil'), (None, None))              # unknown

    def test_a_spot_says_where_its_lowest_skill_comes_from(self):
        def node(i, skill, source):
            return {'id': i, 'name': f'n{i}', 'kind': 'mining', 'skill': skill, 'skill_source': source, 'value': 10,
                    'zones': {1: 5}}
        sp = nodes.spots([node(1, 125, 'gatherlite'), node(2, 155, 'classic')], str, 50)[0]
        self.assertEqual((sp['skill_needed'], sp['skill_source']), (125, 'gatherlite'))
        self.assertFalse(sp['doable'])
        sp = nodes.spots([node(1, 125, 'gatherlite'), node(2, 125, 'classic')], str, 50)[0]
        self.assertEqual(sp['skill_source'], 'classic')          # a tie: the Classic table
        sp = nodes.spots([node(1, None, None)], str, 1)[0]
        self.assertEqual((sp['skill_needed'], sp['skill_source'], sp['doable']), (None, None, True))


def row(i, count, outof):
    return {'id': i, 'count': count, 'outof': outof}


def mined_from(*rows_):
    return {'mined-from-object': {'kind': 'object', 'rows': list(rows_)}}


def pages():
    data, saved, problems = wi.merge({}, {
        # Wowhead Forever, the Copper Ore and Pyrite pages' "Mined from" tabs
        str(ORE): {'name': 'Copper Ore', 'url': 'https://www.wowhead.com/forever/item=2770', 'read': '2026-12-01',
                   'tabs': mined_from(row(LARGE_AMBER, 1841, 1919), row(AMBER, 740, 786), row(VEIN, 900, 1000))},
        str(PYRITE): {'name': 'Pyrite', 'url': 'https://www.wowhead.com/forever/item=249391', 'read': '2026-12-01',
                      'tabs': mined_from(row(LARGE_AMBER, 64, 1919))},
    })
    assert len(saved) == 2 and not problems, problems
    return data


def world(gatherlite_on=True):
    from tests.test_engine import item, make_world
    w = make_world({})
    gd = w.gamedata
    # vendor prices only (no AH): what an item is worth is its vendor price
    for it in (item(ORE, 'Copper Ore', sell=25, sub=7), item(PYRITE, 'Pyrite', sell=100, sub=7),
               item(MOONPETAL, 'Moonpetal', sell=40, sub=9)):
        gd.items[it.id] = it
    gd.zones.update({TELDRASSIL: 'Teldrassil', ELWYNN: 'Elwynn Forest', WINTERSPRING: 'Winterspring',
                     FELWOOD: 'Felwood'})
    q = w.questie
    # QuestieDB: Pyrite lists the Large Chunk; no item lists the Chunk of Amber (Copper Ore's list misses both)
    q.items.update({ORE: {'objectDrops': [VEIN, FROSTVEIN, ODDSTONE]}, PYRITE: {'objectDrops': [LARGE_AMBER, VEIN]},
                    MOONPETAL: {'objectDrops': [MOONPETAL_A, MOONPETAL_B]}})
    q.objects.update({
        LARGE_AMBER: {'name': 'Large Chunk of Amber', 'spawns': {TELDRASSIL: [[1, 1]] * 59}},
        AMBER: {'name': 'Chunk of Amber', 'spawns': {TELDRASSIL: [[1, 1]] * 24}},
        VEIN: {'name': 'Copper Vein', 'spawns': {ELWYNN: [[1, 1]] * 30}},
        FROSTVEIN: {'name': 'Frostvein Crystal', 'spawns': {WINTERSPRING: [[1, 1]] * 12}},
        ODDSTONE: {'name': 'Oddstone Outcrop', 'spawns': {WINTERSPRING: [[1, 1]] * 3}},
        MOONPETAL_A: {'name': 'Moonpetal', 'spawns': {FELWOOD: [[1, 1]] * 10}},
        MOONPETAL_B: {'name': 'Moonpetal', 'spawns': {FELWOOD: [[1, 1]] * 4}},
    })
    w.gatherlite = {} if not gatherlite_on else {
        'types': {LARGE_AMBER: 'ore', AMBER: 'ore', VEIN: 'ore', FROSTVEIN: 'ore', ODDSTONE: 'ore', MOONPETAL_A: 'herb'},
        'names': {LARGE_AMBER: 'large_chunk_of_amber', AMBER: 'chunk_of_amber', VEIN: 'copper_vein',
                  FROSTVEIN: 'frostvein_crystal', ODDSTONE: 'oddstone_outcrop', MOONPETAL_A: 'moonpetal'},
        # Oddstone Outcrop: typed ore, no levels; Moonpetal B is not in GatherLite (same herb, another id)
        'skills': {LARGE_AMBER: 1, AMBER: 1, VEIN: 1, FROSTVEIN: 125, MOONPETAL_A: 205},
        'nodes': {LARGE_AMBER: {TELDRASSIL: 56}, AMBER: {TELDRASSIL: 20}}}
    w.forever_pages = pages()
    return w


def spots(w, **settings):
    from tests.test_engine import SETTINGS
    e = Engine(w, {**SETTINGS, 'level': 60, 'professions': {'Mining': 50, 'Herbalism': 300}, **settings})
    with mock.patch.object(nodes, 'load_or_build', lambda ids, log=print: {}):     # no Classic node loot
        return {o.key: o for o in e.node_spots({})}


class AmberNodeTests(unittest.TestCase):
    def test_teldrassil_gets_a_mining_row_from_forever_counts(self):
        o = spots(world())['mining:141']
        self.assertEqual(o.kind, 'mine_spot')
        self.assertEqual(o.title, 'Mine in Teldrassil: Large Chunk of Amber, Chunk of Amber')
        d = o.detail
        self.assertEqual(d['node_count'], 59 + 24)                # QuestieDB's spawns (GatherLite has fewer)
        large, small = d['nodes']
        self.assertEqual((large['id'], large['skill'], large['skill_source']), (LARGE_AMBER, 1, 'gatherlite'))
        self.assertEqual((small['id'], small['skill'], small['skill_source']), (AMBER, 1, 'gatherlite'))
        per = {i['item_id']: i for i in large['items']}
        self.assertAlmostEqual(per[ORE]['per_node'], round(1841 / 1919, 2))
        self.assertAlmostEqual(per[PYRITE]['per_node'], round(64 / 1919, 2))
        self.assertEqual({i['source'] for i in large['items'] + small['items']}, {'forever'})
        self.assertEqual(large['gathers_per_node'], 1.0)
        # per node: 1841/1919 x 25c + 64/1919 x 100c = 27.3c; 740/786 x 25c = 23.5c; the zone: (27 x 59 + 23 x 24) / 83
        self.assertEqual((large['value'], small['value']), (27, 23))
        self.assertEqual(o.profit_unit, (27 * 59 + 23 * 24) // 83)
        self.assertEqual(o.gph, o.profit_unit * 40)               # 40 nodes an hour, the setting's default
        self.assertTrue(o.doable)                                  # skill 1, you have Mining 50

    def test_the_row_says_forever_yields_and_gatherlite_skill(self):
        f = spots(world())['mining:141'].flags
        self.assertIn('wowhead_forever', f)
        self.assertNotIn('classic_yields', f)                     # nothing from the Classic tables
        self.assertIn('skill_gatherlite', f)
        self.assertNotIn('skill_classic_rule', f)
        self.assertIn('gathers_unknown', f)                       # new in Forever: one gather a node assumed
        self.assertIn('node_yields_partial', f)                   # the chunks' own pages are not read
        self.assertNotIn('yield_unknown', f)                      # Forever counts, nothing assumed
        self.assertNotIn('skill_unknown', f)

    def test_without_gatherlite_the_names_alone_miss_them(self):
        rows = spots(world(gatherlite_on=False))
        self.assertNotIn('mining:141', rows)
        self.assertIn('mining:12', rows)                          # Copper Vein, by its name

    def test_a_classic_node_keeps_the_classic_rule(self):
        o = spots(world())['mining:12']
        self.assertEqual(o.detail['nodes'][0]['skill_source'], 'classic')
        self.assertIn('skill_classic_rule', o.flags)
        self.assertNotIn('skill_gatherlite', o.flags)

    def test_gatherlite_skill_gates_and_names_its_source(self):
        o = spots(world())['mining:618']                          # Frostvein Crystal 125, Oddstone Outcrop unknown
        self.assertEqual(o.title, 'Mine in Winterspring: Oddstone Outcrop')     # the one you can mine
        self.assertTrue(o.doable)                                 # an unknown skill counts as one anyone can gather
        self.assertIn('skill_gatherlite', o.flags)
        self.assertIn('skill_unknown', o.flags)
        self.assertIn('yield_unknown', o.flags)                   # no table, no count: one Copper Ore assumed
        skills = {n['name']: (n['skill'], n['skill_source'], n['can']) for n in o.detail['nodes']}
        self.assertEqual(skills, {'Frostvein Crystal': (125, 'gatherlite', False),
                                  'Oddstone Outcrop': (None, None, True)})
        w = world()
        del w.gatherlite['types'][ODDSTONE]                      # now only Frostvein Crystal: too high for you
        o = spots(w)['mining:618']
        self.assertFalse(o.doable)
        self.assertEqual(o.needs, 'Mining 125 (you have 50; GatherLite)')

    def test_same_node_name_same_gatherlite_skill(self):
        o = spots(world())['herbalism:361']
        skills = {n['id']: (n['skill'], n['skill_source']) for n in o.detail['nodes']}
        self.assertEqual(skills, {MOONPETAL_A: (205, 'gatherlite'), MOONPETAL_B: (205, 'gatherlite')})


if __name__ == '__main__':
    unittest.main()
