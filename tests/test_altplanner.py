"""Alt planner (strategy item 7): what a profession adds to your characters a week, given who already has it, from
hand-made rows. The character names are made up."""
import unittest
from types import SimpleNamespace

from wfm import altplanner

HERB, BAR, SALT, SHAKER, STONE, SPANNER = 2447, 12359, 15409, 15846, 9149, 6219


def row(kind, title, prof=None, daily=0, gph=None, flags=(), profit=0, units=1.0, skill=0, cd=None, group=None,
        market=None, mats=(), tools=(), tool=None, limited=None):
    detail = {'daily_if_affordable': daily, 'good_day': daily, 'skill_required': skill, 'mats': list(mats),
              'tools': list(tools), 'tool': tool, 'limited_by_mat': limited}
    if cd:
        detail.update(cooldown_hours=cd, cooldown_group=group, market_crafts_day=market)
    return SimpleNamespace(kind=kind, title=title, key=title, item_id=0, gph=gph, daily=daily, profession=prof,
                           doable=True, needs='', flags=list(flags), profit_unit=profit, units_day=units, detail=detail)


OPPS = [
    # Tailoring: none of the characters has it
    row('craft', 'Craft Robe', 'Tailoring', daily=3000, skill=250),
    row('craft', 'Craft Gloves', 'Tailoring', daily=2000, skill=275),
    row('craft', 'Craft Mooncloth', 'Tailoring', daily=1000, profit=4000, skill=250, cd=96.0, market=0.5),
    row('craft', 'Craft Junk', 'Tailoring', daily=50000, flags=['hard_to_sell']),
    row('craft', 'Craft Robe and disenchant it', 'Tailoring', daily=99999, flags=['classic_disenchant']),
    # Alchemy: the alt Zuni has it at 150
    row('craft', 'Craft Elemental Fire', 'Alchemy', daily=9000, profit=300, skill=200, cd=0.17, group='T', market=30),
    row('craft', 'Craft Arcanite Bar', 'Alchemy', daily=4000, profit=8000, skill=275, cd=48.0, group='T', market=5,
        mats=[{'item_id': BAR, 'name': 'Thorium Bar'}],
        tools=[{'name': "Philosopher's Stone", 'item_id': STONE, 'cost': None, 'have': False}]),
    row('craft', 'Craft Transmute Gold', 'Alchemy', daily=500, profit=50, skill=225, cd=1.0, market=100),
    row('craft', 'Craft Flask', 'Alchemy', daily=2000, skill=290, mats=[{'item_id': HERB, 'name': 'Peacebloom'}],
        limited='Peacebloom'),
    # Leatherworking: Brakka (you) has it at 300, with the Salt Shaker
    row('craft', 'Craft Boots', 'Leatherworking', daily=5000, skill=300),
    row('craft', 'Salt Shaker: make Salt', 'Leatherworking', daily=3000, profit=9000, skill=250, cd=72.0, market=0.4,
        tool={'item_id': SHAKER, 'name': 'Salt Shaker', 'owned': True}),
    row('craft', 'Craft Scope', 'Engineering', daily=1000, skill=200,
        tools=[{'name': 'Arclight Spanner', 'item_id': SPANNER, 'cost': 500, 'have': False}]),
    row('craft', 'Craft Enchanted Leather', 'Enchanting', daily=700, skill=1),
    row('skin_spot', 'Skin in the Hills', 'Skinning', gph=20000),
    row('herb_spot', 'Herbs in the Wood', 'Herbalism', gph=30000),
    row('mine_spot', 'Mine in the Peaks', 'Mining', gph=50000, flags=['classic_yields']),
]

CHARS = {
    'Brakka': {'faction': 'Horde', 'level': 60, 'professions': {
        'Leatherworking': {'rank': 300, 'max': 300}, 'Skinning': {'rank': 300, 'max': 300},
        'Cooking': {'rank': 200, 'max': 225}}},
    'Zuni': {'faction': 'Horde', 'level': 10, 'professions': {
        'Alchemy': {'rank': 150, 'max': 150}, 'Herbalism': {'rank': 6, 'max': 75}}},
    'Morg': {'faction': 'Horde', 'level': 1, 'professions': {'Enchanting': {'rank': 40, 'max': 75}}},
    'Gorm': {'faction': 'Alliance', 'level': 60, 'professions': {'Tailoring': {'rank': 300, 'max': 300}}},
}


class FakeLevelling:
    """The levelling planner's path: 100 copper a skill point from the start, every point a step."""

    def __init__(self, stuck=None):
        self.calls, self.stuck = [], stuck or {}

    def __call__(self, prof, skill, gathers, caps, known):
        self.calls.append((prof, skill, gathers))
        end = self.stuck.get(prof, 300)
        return {'steps': [{'to': s + 1, 'cumulative': (s + 1 - skill) * 100} for s in range(skill, end)],
                'reached': end, 'stuck_at': end if end < 300 else None, 'to_find': [], 'own_materials': sorted(gathers)}


def tool_cost(iid):
    return {SHAKER: 2400}.get(iid)


def build(hours=7, levelling=None, chars=CHARS, opps=OPPS, gathered=None):
    roster = altplanner.roster(chars, 'Brakka')
    return altplanner.build(roster, opps, hours, levelling or FakeLevelling(), tool_cost,
                            gathered or {HERB: {'Herbalism'}, BAR: {'Mining'}}, {})


def by_name(out):
    return {c['name']: c for c in out['characters']}


def part(option, prof):
    return next(x for x in option['parts'] if x['profession'] == prof)


def pair(out, *profs):
    return next(o for o in out['new_alt'] if o['professions'] == sorted(profs, key=altplanner.PRIMARY.index))


class RosterTests(unittest.TestCase):
    def test_one_faction_primaries_only_you_first(self):
        r = altplanner.roster(CHARS, 'Zuni')
        self.assertEqual([c['name'] for c in r], ['Zuni', 'Brakka', 'Morg'])      # Gorm is Alliance: no mail
        brakka = r[1]
        self.assertEqual(brakka['professions'], {'Leatherworking': 300, 'Skinning': 300})   # no Cooking
        self.assertEqual(brakka['caps'], {'Leatherworking': 300, 'Skinning': 300})

    def test_your_manual_professions_count_for_you(self):
        r = altplanner.roster(CHARS, 'Brakka', {'Leatherworking': 280, 'Mining': 100, 'Fishing': 150})
        self.assertEqual(r[0]['professions'], {'Leatherworking': 280, 'Mining': 100})

    def test_a_character_not_detected_yet(self):
        r = altplanner.roster(CHARS, 'Newbie', {'Tailoring': 50})
        self.assertIn({'name': 'Newbie', 'level': None, 'professions': {'Tailoring': 50}, 'caps': {}, 'me': True}, r)


class WhatAProfessionAddsTests(unittest.TestCase):
    def setUp(self):
        self.lev = FakeLevelling()
        self.out = build(levelling=self.lev)
        self.chars = by_name(self.out)

    def test_new_crafts_are_the_three_best_at_full_skill(self):
        t = part(pair(self.out, 'Tailoring', 'Alchemy'), 'Tailoring')
        self.assertEqual(t['role'], 'new')
        self.assertEqual(t['weekly'], (3000 + 2000 + 1000) * 7)        # not the hard-to-sell one, nor the Classic
        self.assertEqual(t['skill_needed'], 275)                         # disenchanting one

    def test_a_second_alchemist_adds_only_a_daily_cooldown(self):
        a = part(pair(self.out, 'Tailoring', 'Alchemy'), 'Alchemy')
        self.assertEqual(a['role'], 'second')
        self.assertEqual(a['holder']['name'], 'Zuni')
        # Zuni's transmute goes to Elemental Fire (the best of the shared cooldown); Arcanite every 48 hours is left
        # for the second one, at 0.5 a day. Elemental Fire (10 minutes) and Gold (an hour) are paced by your time.
        self.assertEqual([c['title'] for c in a['crafts']], ['Craft Arcanite Bar'])
        self.assertEqual(a['daily'], 4000)
        self.assertEqual(a['weekly'], 28000)
        self.assertEqual(a['skill_needed'], 275)
        self.assertIn('Zuni already has Alchemy (150, level it there first)', a['note'])

    def test_how_often_only_where_the_cooldown_sets_the_pace(self):
        fire = next(c for c in part(self.chars['Zuni'], 'Alchemy')['crafts'] if c['title'] == 'Craft Elemental Fire')
        self.assertIsNone(fire['every_hours'])              # 10 minutes: the market sets its pace, not the cooldown
        a = part(pair(self.out, 'Tailoring', 'Alchemy'), 'Alchemy')
        self.assertEqual(a['crafts'][0]['every_hours'], 48.0)

    def test_money_in_a_sentence(self):
        self.assertEqual(altplanner.gold(2076039), '207g 60s')
        self.assertEqual(altplanner.gold(5050), '50s 50c')
        self.assertEqual(altplanner.gold(-25000), '-2g 50s')

    def test_a_second_cooldown_only_as_far_as_the_market_takes_more(self):
        lw = part(pair(self.out, 'Tailoring', 'Leatherworking'), 'Leatherworking')
        # the Salt Shaker every 72 hours: Brakka makes 1/3 a day, the market takes 0.4, so 0.067 a day more
        self.assertEqual(lw['crafts'][0]['crafts_day'], 0.07)
        self.assertEqual(lw['daily'], int((0.4 - 1 / 3) * 9000))
        self.assertTrue(lw['crafts'][0]['again'])

    def test_gathering_none_of_them_has_counts_your_farming_hours(self):
        out = build(hours=3, chars={'Brakka': CHARS['Brakka']})
        h = part(pair(out, 'Herbalism', 'Tailoring'), 'Herbalism')
        self.assertEqual(h['role'], 'gather')
        self.assertEqual(h['weekly'], 30000 * 3)

    def test_farming_hours_are_at_most_an_hour_a_day(self):
        out = build(hours=40, chars={'Brakka': CHARS['Brakka']})
        self.assertEqual(out['hours'], 7)
        self.assertEqual(part(pair(out, 'Herbalism', 'Tailoring'), 'Herbalism')['weekly'], 30000 * 7)

    def test_a_second_gatherer_adds_nothing_new(self):
        p = altplanner.Planner(altplanner.roster(CHARS, 'Brakka'), OPPS, 7, FakeLevelling())
        alt = {'name': '', 'professions': {}, 'caps': {}}
        o = p.option(alt, ['Herbalism', 'Tailoring'])
        self.assertEqual(part(o, 'Herbalism')['role'], 'elsewhere')
        self.assertEqual(part(o, 'Herbalism')['weekly'], 0)
        self.assertEqual(o['weekly'], 6000 * 7)

    def test_classic_yields_are_shown_never_counted(self):
        p = altplanner.Planner(altplanner.roster(CHARS, 'Brakka'), OPPS, 7, FakeLevelling())
        m = part(p.option({'name': '', 'professions': {}, 'caps': {}}, ['Mining', 'Tailoring']), 'Mining')
        self.assertEqual((m['role'], m['weekly'], m['classic_weekly']), ('classic', 0, 50000 * 7))
        self.assertEqual(self.out['classic_spots'][0]['profession'], 'Mining')
        self.assertIsNone(self.out['classic_spots'][0]['forever'])

    def test_a_low_forever_spot_counts_a_better_classic_one_is_shown(self):
        # 2026-12-07: Mining's only Forever-backed spot is the amber in Teldrassil, far below Mount Hyjal by Classic yields
        opps = OPPS + [row('mine_spot', 'Mine amber in Teldrassil', 'Mining', gph=11500)]
        out = build(opps=opps, chars={'Brakka': CHARS['Brakka']})
        p = altplanner.Planner(altplanner.roster({'Brakka': CHARS['Brakka']}, 'Brakka'), opps, 7, FakeLevelling())
        m = part(p.option({'name': '', 'professions': {}, 'caps': {}}, ['Mining', 'Tailoring']), 'Mining')
        self.assertEqual((m['role'], m['weekly']), ('gather', 11500 * 7))         # the Forever-backed spot counts
        self.assertEqual(m['classic_spot']['title'], 'Mine in the Peaks')          # the Classic one is shown
        self.assertEqual(m['classic_weekly'], 50000 * 7)
        self.assertIn('a spot by WoW Classic yields earns more (shown, never counted)', m['note'])
        self.assertEqual(out['classic_spots'][0]['forever'], {'title': 'Mine amber in Teldrassil', 'gph': 11500})

    def test_a_forever_spot_that_earns_more_needs_no_classic_line(self):
        opps = OPPS + [row('mine_spot', 'Mine in the Deeps', 'Mining', gph=60000)]
        p = altplanner.Planner(altplanner.roster({'Brakka': CHARS['Brakka']}, 'Brakka'), opps, 7, FakeLevelling())
        m = part(p.option({'name': '', 'professions': {}, 'caps': {}}, ['Mining', 'Tailoring']), 'Mining')
        self.assertNotIn('classic_spot', m)
        self.assertEqual(build(opps=opps)['classic_spots'], [])

    def test_two_gathering_professions_count_once(self):
        opps = [o for o in OPPS if o.kind != 'mine_spot'] + [row('mine_spot', 'Mine in the Peaks', 'Mining', gph=50000)]
        p = altplanner.Planner(altplanner.roster({'Brakka': CHARS['Brakka']}, 'Brakka'), opps, 7, FakeLevelling())
        o = p.option({'name': '', 'professions': {}, 'caps': {}}, ['Herbalism', 'Mining'])
        self.assertEqual(o['weekly'], 50000 * 7)                         # the better route
        self.assertEqual(part(o, 'Herbalism')['counted_weekly'], 30000 * 7)
        self.assertEqual(part(o, 'Herbalism')['weekly'], 0)


class CostTests(unittest.TestCase):
    def setUp(self):
        self.lev = FakeLevelling(stuck={'Engineering': 150})
        self.out = build(levelling=self.lev)

    def test_levelling_to_the_skill_the_crafts_need(self):
        t = part(pair(self.out, 'Tailoring', 'Alchemy'), 'Tailoring')
        self.assertEqual(t['levelling']['total'], (275 - 1) * 100)      # the path's cumulative cost at 275
        self.assertEqual(t['cost'], 27400)

    def test_the_gathering_it_or_your_characters_have_counts_in_the_path(self):
        self.assertIn(('Tailoring', 1, frozenset({'Skinning'})), self.lev.calls)       # Brakka skins at 300: mailed
        out = build(levelling=self.lev, chars={'Brakka': CHARS['Brakka']})
        self.assertIsNotNone(pair(out, 'Herbalism', 'Alchemy'))
        self.assertIn(('Alchemy', 1, frozenset({'Herbalism', 'Skinning'})), self.lev.calls)

    def test_tools_with_a_price_are_added(self):
        lw = part(pair(self.out, 'Tailoring', 'Leatherworking'), 'Leatherworking')
        self.assertEqual(lw['tools'], [{'name': 'Salt Shaker', 'item_id': SHAKER, 'cost': 2400}])
        self.assertEqual(lw['cost'], (250 - 1) * 100 + 2400)
        a = part(pair(self.out, 'Tailoring', 'Alchemy'), 'Alchemy')
        self.assertEqual(a['tools'][0]['cost'], None)                    # no price: listed, not in the cost
        self.assertEqual(a['cost'], (275 - 1) * 100)

    def test_a_path_that_stops_before_the_skill_needed(self):
        e = part(pair(self.out, 'Tailoring', 'Engineering'), 'Engineering')
        self.assertIsNone(e['levelling']['total'])
        self.assertEqual(e['levelling']['stuck_at'], 150)
        self.assertEqual(e['cost'], 500)                                 # the spanner only

    def test_enchanting_and_gathering_cost_no_levelling(self):
        morg = by_name(self.out)['Morg']
        self.assertEqual(morg['parts'][0]['levelling']['planned'], False)
        self.assertEqual(morg['cost'], 0)
        self.assertEqual(part(by_name(self.out)['Zuni'], 'Herbalism')['cost'], 0)

    def test_payback(self):
        o = pair(self.out, 'Tailoring', 'Alchemy')
        self.assertEqual(o['cost'], 27400 + 27400)
        self.assertEqual(o['payback_weeks'], round(54800 / (42000 + 28000), 1))
        self.assertIn('back in under a week', o['summary'])


class CharactersTests(unittest.TestCase):
    def setUp(self):
        self.out = build()
        self.chars = by_name(self.out)

    def test_who_has_what(self):
        self.assertEqual(self.out['missing'], ['Blacksmithing', 'Engineering', 'Mining', 'Tailoring'])
        self.assertIn({'profession': 'Alchemy', 'name': 'Zuni', 'skill': 150, 'me': False}, self.out['covered'])

    def test_each_character_at_full_skill(self):
        b, z = self.chars['Brakka'], self.chars['Zuni']
        self.assertEqual(part(b, 'Leatherworking')['weekly'], (5000 + 3000) * 7)
        self.assertEqual(part(b, 'Skinning')['weekly'], 20000 * 7)
        self.assertEqual(part(z, 'Alchemy')['role'], 'new')               # the first alchemist counts its crafts
        self.assertEqual(part(z, 'Alchemy')['weekly'], (9000 + 2000 + 500) * 7)
        self.assertEqual(part(z, 'Alchemy')['cost'], (290 - 150) * 100)   # levelling from its 150 to the flask's 290
        self.assertEqual(z['weekly'], 11500 * 7 + 30000 * 7)
        self.assertEqual(b['free'], 0)
        self.assertNotIn('suggest', b)

    def test_the_lower_skill_of_two_counts_second(self):
        chars = dict(CHARS, Kesh={'faction': 'Horde', 'level': 30, 'professions': {'Alchemy': {'rank': 80}}})
        kesh = by_name(build(chars=chars))['Kesh']
        self.assertEqual(part(kesh, 'Alchemy')['role'], 'second')
        self.assertEqual(part(kesh, 'Alchemy')['holder']['name'], 'Zuni')

    def test_a_free_slot_gets_the_best_profession(self):
        sug = self.chars['Morg']['suggest']
        self.assertEqual([o['professions'] for o in sug], [['Tailoring'], ['Alchemy'], ['Engineering']])
        self.assertTrue(sug[0]['summary'].startswith('Adds about 4g 20s a week: Tailoring 4g 20s (new crafts).'))

    def test_a_new_character_best_pairs_each_profession_adding(self):
        best = self.out['new_alt'][0]
        self.assertEqual(best['professions'], ['Alchemy', 'Tailoring'])
        self.assertEqual(best['weekly'], 42000 + 28000)
        for o in self.out['new_alt']:                    # no pair where one profession adds nothing (Herbalism: Zuni)
            self.assertTrue(all(x['weekly'] > 0 for x in o['parts']), o['professions'])


class FeedsTests(unittest.TestCase):
    def test_what_it_gathers_goes_into_your_crafts(self):
        out = build(chars={'Brakka': CHARS['Brakka']})
        o = pair(out, 'Herbalism', 'Alchemy')
        flask = [f for f in o['feeds'] if f['craft'] == 'Craft Flask']
        self.assertEqual(flask[0]['material'], 'Peacebloom')
        self.assertTrue(flask[0]['held_back'])           # the AH's Peacebloom holds the flasks back
        self.assertEqual(o['weekly'], 30000 * 7 + 11500 * 7)               # said, not added

    def test_mining_feeds_a_second_alchemists_transmute(self):
        # Zuni's transmute goes to Elemental Fire, so a second alchemist counts Arcanite: its Thorium Bar is mined
        p = altplanner.Planner(altplanner.roster(CHARS, 'Brakka'), OPPS, 7, FakeLevelling(), gathered={BAR: {'Mining'}})
        o = p.option({'name': '', 'professions': {}, 'caps': {}}, ['Alchemy', 'Mining'])
        self.assertIn(('Craft Arcanite Bar', 'Thorium Bar'), [(f['craft'], f['material']) for f in o['feeds']])

    def test_no_gathering_no_feeds(self):
        out = build()
        self.assertEqual(pair(out, 'Tailoring', 'Alchemy')['feeds'], [])


if __name__ == '__main__':
    unittest.main()
