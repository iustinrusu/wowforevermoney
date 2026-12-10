"""Checklist B3 (the user's decision of 2026-12-10, docs/plans/uncounted-costs.md): AH deposits lost on listings that
don't sell, buying several of an ingredient, recipe learning costs. Numbers worked out by hand in the comments; all
money in copper."""
import unittest

from wfm import audit, deposits, levelling, pricing
from wfm.engine import Engine
from wfm.gamedata import Recipe
from wfm.levelling import Option

from tests.test_engine import CHEAP_SNIPE, MAT_AH, MAT_VENDOR, PRODUCT, SETTINGS, make_world

# what the game said (ForeverMoneyBridge 1.6.12), made up for the tests: 5%, 20%, 60% of the vendor price
SAVED = {
    8150: {'s': 250, 'd': [12, 50, 150], 'n': 12, 'dn': [150, 600, 1800], 't': 1796000000, 'v': '71346', 'npc': 8719},
    4234: {'s': 600, 'd': [30, 120, 360], 't': 1796000100, 'v': '71346', 'npc': 8719},
    15062: {'s': 25700, 'd': [1285, 5140, 15420], 't': 1796000200, 'v': '71346', 'npc': 8719},
    2589: {'s': 13, 'd': [1, 2, 7], 't': 1796000300, 'v': '71346', 'npc': 8719},
    7973: {'s': 0, 'd': [1, 1, 1], 't': 1796000400, 'v': '71346', 'npc': 8719},
    2770: {'s': 5, 'd': [1, 1, 3], 't': 1795000000, 'v': '71309', 'npc': 2622},      # another auction house, once
}


class PricingTests(unittest.TestCase):
    def test_listings_a_sale_takes(self):
        self.assertEqual(pricing.listings_per_sale(0.5), 2.0)
        self.assertEqual(pricing.listings_per_sale(0.25), 4.0)
        self.assertEqual(pricing.listings_per_sale(0.1), 5.0)          # at most 5
        self.assertEqual(pricing.listings_per_sale(1.0), 1.0)
        self.assertEqual(pricing.listings_per_sale(None), 2.0)         # no sale rate: 1 in 2, as the time estimate

    def test_deposits_lost_a_sale(self):
        # Devilsaur Leggings at the guides' 24 h rate (the proposal's example): 1g 54s a listing, 30.1% sell:
        # 1 / 0.301 = 3.322 listings, 2.322 expire: 154 x 2.322 = 357.6 -> 358
        self.assertEqual(pricing.lost_deposits(154, 0.301), 358)
        self.assertEqual(pricing.lost_deposits(202, 0.19), 808)        # 5 listings at most: 4 x 202
        self.assertEqual(pricing.lost_deposits(150, 1.0), 0)           # every listing sells: the deposit comes back
        self.assertEqual(pricing.lost_deposits(0, 0.3), 0)
        self.assertEqual(pricing.lost_deposits(None, 0.3), 0)          # not measured: nothing

    def test_buying_several_estimate(self):
        # Warbear Leather: 15.54 a day of 118 listings, lowest 40s, TSM's recent average 46s:
        # f = 15.54 / (0.15 x 118) = 0.878; 4000 + 600 x 0.878 = 4526.8 -> 4527
        b = pricing.bulk_unit(4000, 4600, 118, 15.54)
        self.assertEqual((b['each'], b['deep'], b['share']), (4527, False, 0.878))
        # Devilsaur Leather: 28 a day of 83 listings is past the cheapest 15% (12.45): TSM's average, a floor
        b = pricing.bulk_unit(5000, 5300, 83, 28)
        self.assertEqual((b['each'], b['deep']), (5300, True))
        self.assertEqual(pricing.bulk_unit(190576, 190576, 141, 2)['each'], 190576)   # average at the lowest
        self.assertEqual(pricing.bulk_unit(100, 140, 4, 1)['each'], 100)              # one: the lowest listing
        self.assertEqual(pricing.bulk_unit(100, 0, 4, 10)['each'], 100)               # no recent average: lowest


class DepositRuleTests(unittest.TestCase):
    def test_the_rule_from_what_the_game_said(self):
        rule = deposits.fit(SAVED)
        # items a vendor pays 1s+ for: 12/250 = 0.048, 30/600 = 0.05, 1285/25700 = 0.05 -> median 0.05; 0.2; 0.6
        self.assertEqual(rule.shares, {2: 0.05, 8: 0.2, 24: 0.6})
        self.assertEqual((rule.items, rule.used, rule.npc), (5, 3, 8719))
        self.assertEqual(rule.minimum, 1)                               # items the share charges under a copper
        self.assertEqual(rule.agree, 1.0)                               # 12 vs 12.5, 2 vs 2.6, 7 vs 7.8: within 1c
        self.assertEqual((rule.stacks, rule.stacks_agree), (1, 1.0))   # 250 x 12 x 0.05 = 150: as the game said
        self.assertEqual(rule.other_houses, {2622: 1})                  # Blackwater-like: left out
        self.assertEqual(rule.builds, ('71346',))
        self.assertEqual(rule.newest, 1796000400)

    def test_a_deposit(self):
        rule = deposits.fit(SAVED)
        self.assertEqual(rule.deposit(8150, 250, 24), 150)              # measured: the game's own figure
        self.assertEqual(rule.deposit(999, 1000, 24), 600)              # not measured: 60% of 10s
        self.assertEqual(rule.deposit(999, 1000, 2), 50)
        self.assertEqual(rule.deposit(999, 0, 24), 1)                   # a vendor pays nothing: the least, 1c
        self.assertEqual(rule.deposit(999, 1000, 24, qty=20), 12000)

    def test_nothing_measured_means_no_rule(self):
        self.assertIsNone(deposits.fit({}))
        self.assertIsNone(deposits.fit(None))
        self.assertIsNone(deposits.fit({5: {'s': 10, 'd': []}}))       # the game gave no deposit for it

    def test_a_lua_array_with_a_gap_comes_back_as_a_dict(self):
        rule = deposits.fit({8150: {'s': 250, 'd': {1: 12, 3: 150}, 'npc': 1}})
        self.assertEqual(rule.shares, {2: 0.048, 24: 0.6})
        self.assertEqual(rule.measured[8150], {2: 12, 24: 150})

    def test_a_rule_the_game_disagrees_with_is_reported(self):
        saved = dict(SAVED)
        saved[3000] = {'s': 1000, 'd': [50, 200, 900], 'npc': 8719}    # 24 h: 900 where the rule says 600
        rule = deposits.fit(saved)
        self.assertIn((3000, 24, 900, 600), rule.misses)
        self.assertLess(rule.agree, 1.0)

    def test_sale_mails(self):
        mails = {'a': {'item': 'Rugged Leather', 'bid': 3000, 'dep': 75, 'cut': 150, 'n': 20, 't': 5},
                 'b': {'item': 'Iron Ore', 'bid': 1000, 'dep': 0, 'cut': 50, 'n': 1, 't': 9}}
        inv = deposits.invoices(mails, {'Rugged Leather': 8170}, lambda i: 5)
        # cuts 150/3000 = 5%, 50/1000 = 5%; one with the deposit back: 75 / (5c x 20) = 0.75
        self.assertEqual(inv, {'sales': 2, 'deposit_back': 1, 'cut': 0.05, 'deposit_share': 0.75, 'newest': 9})


def world(prices, recipes, saved=None, known=None, fees=None):
    w = make_world(prices, recipes)
    w.profile = {'ah_deposits': saved or {}, 'active': 'Testchar'}
    w.known_crafts = {'Testchar': set(known or ())}
    w.skillup.thresholds[501] = [100, 140, 160, 180]          # the known recipe is verified too
    if fees:
        w.skillup.trainer_fees = fees
    return w


TASTY = Recipe(spell_id=500, name='Tasty Dish', profession='Cooking', skill_line=185, product_id=PRODUCT,
               product_count=1, reagents=[(MAT_VENDOR, 2), (MAT_AH, 1)], trivial_low=140, trivial_high=180, min_rank=1)
KNOWN = Recipe(spell_id=501, name='Known Dish', profession='Cooking', skill_line=185, product_id=PRODUCT,
               product_count=1, reagents=[(MAT_VENDOR, 1)], trivial_low=140, trivial_high=180, min_rank=1)
PRICES = {MAT_AH: {'numAuctions': 4, 'minBuyout': 100, 'marketValue': 120, 'regionSoldPerDay': 50},
          PRODUCT: {'numAuctions': 6, 'minBuyout': 500, 'marketValue': 600, 'regionSoldPerDay': 10,
                    'regionSalePercent': 0.4}}
# the deposit share from an item a vendor pays 5s for: 25/100/300 = 5%, 20%, 60%
RULE_ONLY = {CHEAP_SNIPE: {'s': 500, 'd': [25, 100, 300], 'npc': 1}}


class EngineTests(unittest.TestCase):
    def test_a_craft_counts_the_deposits_lost(self):
        e = Engine(world(PRICES, [TASTY], RULE_ONLY), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        # Tasty Dish: a vendor pays 20c; 24 h deposit 20 x 0.6 = 12; 40% sell: 2.5 listings, 1.5 expire: 18 lost.
        # 475 after the cut - 18 = 457; - 120 ingredients = 337 (355 before)
        self.assertEqual(o.profit_unit, 337)
        dep = o.detail['deposit']
        self.assertEqual((dep['each'], dep['listings_per_sale'], dep['lost_each'], dep['lost']), (12, 2.5, 18, 18))
        self.assertEqual(e.sell_value(PRODUCT)[:2], (457, 'AH'))

    def test_nothing_measured_counts_no_deposit(self):
        e = Engine(world(PRICES, [TASTY]), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        self.assertEqual(o.profit_unit, 355)                            # as before B3
        self.assertEqual(o.detail['deposit'], {'measured': False, 'hours': 24})
        self.assertFalse(e.deposit_summary()['measured'])

    def test_the_listing_time_setting(self):
        e = Engine(world(PRICES, [TASTY], RULE_ONLY), {**SETTINGS, 'ah_listing_hours': 2})
        # 2 h: 20 x 0.05 = 1 a listing; 1.5 expire: 1.5 -> 2 lost
        self.assertEqual(e.lost_deposits(PRODUCT), 2)
        self.assertEqual(Engine(world(PRICES, [TASTY], RULE_ONLY), {**SETTINGS, 'ah_listing_hours': 5}).listing_hours,
                         24)                                            # not a Forever listing time: 24 h

    def test_lost_deposits_can_make_a_vendor_pay_more(self):
        prices = {CHEAP_SNIPE: {'numAuctions': 3, 'minBuyout': 700, 'marketValue': 700, 'regionSoldPerDay': 5,
                                'regionSalePercent': 0.2}}
        e = Engine(world(prices, [], RULE_ONLY), dict(SETTINGS))
        # Trinket: 700 - 5% = 665 on the AH; its own 24 h deposit is 300 and 1 in 5 sells: 4 x 300 = 1200 lost.
        # 665 - 1200 is less than the 500 a vendor pays
        self.assertEqual(e.sell_value(CHEAP_SNIPE)[:2], (500, 'vendor'))
        self.assertEqual(Engine(world(prices, []), dict(SETTINGS)).sell_value(CHEAP_SNIPE)[:2], (665, 'AH'))

    def test_buying_a_days_worth_of_an_ingredient(self):
        prices = {**PRICES, MAT_AH: {**PRICES[MAT_AH], 'marketValueRecent': 140}}
        o = [r for r in Engine(world(prices, [TASTY]), dict(SETTINGS)).crafts() if r.key == 'craft:500'][0]
        # 2 crafts a day buy 2 Raw Meat of 4 listings: past the cheapest 15% (0.6), so TSM's recent 140 each:
        # +40 a craft. 1 a day would cost 355 a day, 1.5 would earn 1.5 x 315, 2 earn 2 x 315 = 630: still 2
        self.assertEqual((o.cost_unit, o.profit_unit, o.units_day), (160, 315, 2))
        self.assertEqual((o.detail['bulk_extra'], o.detail['cost_lowest']), (40, 120))
        self.assertEqual(o.detail['daily_if_affordable'], 630)
        self.assertIn('bulk_estimate', o.flags)
        self.assertIn('bulk_deep', o.flags)
        meat = [m for m in o.detail['mats'] if m['item_id'] == MAT_AH][0]
        self.assertEqual((meat['bulk']['each'], meat['bulk']['units'], meat['bulk']['listed']), (140, 2.0, 4))

    def test_fewer_crafts_when_buying_more_costs_more_than_it_earns(self):
        prices = {**PRICES, MAT_AH: {**PRICES[MAT_AH], 'marketValueRecent': 600}}
        o = [r for r in Engine(world(prices, [TASTY]), dict(SETTINGS)).crafts() if r.key == 'craft:500'][0]
        # at 600 each past the first: 2 a day earn 2 x (355 - 500) < 0; 1 a day at the lowest listing earns 355
        self.assertEqual((o.units_day, o.profit_unit), (1.0, 355))
        self.assertIn('costs more than it earns', o.detail['limited_by_mat'])

    def test_a_recipe_you_dont_know_yet(self):
        e = Engine(world(PRICES, [TASTY, KNOWN], known={501}, fees={500: [3000, 100]}), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        lp = o.detail['learn_payback']
        # 30s at 355 a craft: 8.45 -> 8.5 crafts; 2 a day: 3000 / 710 = 4.2 days; first week 710 - 3000/7 = 281
        self.assertEqual((lp['known'], lp['cost'], lp['crafts'], lp['pays_back_days'], lp['week_daily']),
                         (False, 3000, 8.5, 4.2, 281))
        self.assertIn('learn_first', o.flags)
        self.assertEqual(e.rank(o)[1]['base'], 281)                     # ranked by the first week's gold
        known = [r for r in e.crafts() if r.key == 'craft:501'][0]
        self.assertNotIn('learn_first', known.flags)

    def test_a_recipe_that_doesnt_pay_back_in_the_first_week_is_no_pick(self):
        # Blue Suede Bracers' case: 30g at 355 a craft, 2 a day: 7 days x 2 x 355 = 4970 < 300000
        e = Engine(world(PRICES, [TASTY, KNOWN], known={501}, fees={500: [300000, 100]}), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        self.assertIn('slow_payback', o.flags)
        self.assertEqual(o.detail['learn_payback']['crafts'], 845.1)
        self.assertNotIn('craft:500', e.top_picks([o])['now'])
        cheap = Engine(world(PRICES, [TASTY, KNOWN], known={501}, fees={500: [3000, 100]}), dict(SETTINGS))
        self.assertNotIn('slow_payback', [r for r in cheap.crafts() if r.key == 'craft:500'][0].flags)

    def test_no_recipe_list_for_the_profession_counts_nothing(self):
        e = Engine(world(PRICES, [TASTY], fees={500: [3000, 100]}), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        self.assertIsNone(o.detail['learn_payback']['known'])           # TSM can't say: not in the ranking
        self.assertNotIn('learn_first', o.flags)
        self.assertEqual(e.rank(o)[1]['base'], 710)

    def test_slow_picks_spread_the_price_over_the_first_sales(self):
        e = Engine(world(PRICES, [TASTY, KNOWN], known={501}, fees={500: [3000, 100]}), dict(SETTINGS))
        o = [r for r in e.crafts() if r.key == 'craft:500'][0]
        o.units_day = 0.2                       # one sale every 5 days: 1.4 sales in a week -> spread over 1.4
        self.assertAlmostEqual(e.first_days_each(o), 355 - 3000 / 1.4)
        o.units_day = 0.05                      # under one sale in a week: the first sale pays it all
        self.assertEqual(e.first_days_each(o), 355 - 3000)

    def test_data_health_line(self):
        e = Engine(world(PRICES, [], SAVED), dict(SETTINGS))
        c = audit.deposit_check(e.deposit_summary())
        self.assertEqual(c['status'], 'pass')
        self.assertIn('2 h 5.0%, 8 h 20.0%, 24 h 60.0% of what a vendor pays', c['detail'])
        self.assertIn('Profits assume 24-hour listings', c['detail'])
        c = audit.deposit_check(Engine(world(PRICES, []), dict(SETTINGS)).deposit_summary())
        self.assertEqual(c['status'], 'warn')
        self.assertIn('Not measured yet', c['detail'])


class LevellingTests(unittest.TestCase):
    def test_the_shopping_list_at_the_bulk_estimate(self):
        # one orange recipe, skill 1 -> 3: 2 crafts of 2 Raw Meat at 50 each (lowest listing)
        o = Option(spell_id=1, name='R1', colors=(1, 50, 60, 70), ingredients=100, ah_value=0, vendor_value=0,
                   ah_cap=0, learn=0, mats=[(MAT_AH, 2, 50, False)])
        out = levelling.plan([o], 1, 3, known={1}, bulk=lambda mid, units: {'each': 60, 'deep': False})
        # 4 bought at about 60: +10 each, 40 in all; the stretch, the materials and the total carry it
        self.assertEqual((out['bulk_total'], out['total'], out['materials_total']), (40, 240, 240))
        self.assertEqual(out['shopping'][0]['bulk_each'], 60)
        self.assertEqual(out['shopping'][0]['total'], 240)
        self.assertEqual((out['steps'][-1]['cumulative'], out['steps'][-1]['bulk_extra']), (240, 40))
        plain = levelling.plan([o], 1, 3, known={1})
        self.assertEqual((plain['bulk_total'], plain['total']), (0, 200))


if __name__ == '__main__':
    unittest.main()
