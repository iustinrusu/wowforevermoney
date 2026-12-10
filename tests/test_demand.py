"""Demand trends (demand.py, strategy item 9), worked out by hand."""
import gzip
import json
import tempfile
import time
import unittest
from pathlib import Path

from wfm import demand, investments, market
from wfm.gamedata import Item
from wfm.history import DAY, History

TODAY = 1000                       # day number; the last week is days 994-1000
NOW = range(994, 1001)
PREV = range(987, 994)             # the week before
THEN = range(973, 980)             # 3-4 weeks back


def item(iid, name):
    return Item(id=iid, name=name, quality=1, item_level=10, req_level=0, sell_price=0, buy_price=0, stack=20,
                class_id=7, subclass_id=0, bonding=0)


def weeks(then=None, now=None, prev=None, price_then=10000, price_now=10000):
    """{day: (sold a day, price)} with the same value every day of each week given."""
    out = {}
    for days, sold, price in ((THEN, then, price_then), (PREV, prev, price_now), (NOW, now, price_now)):
        if sold is not None:
            out.update({d: (float(sold), price) for d in days})
    return out


def market_of(extra: dict, typical_then=10, typical_now=12) -> dict:
    """20 typical items that went from 10 to 12 a day (+20%), plus the items given."""
    days_of = {100 + n: weeks(typical_then, typical_now, typical_now) for n in range(20)}
    days_of.update(extra)
    return days_of


class DemandTests(unittest.TestCase):
    def test_per_day_keeps_each_days_last_value(self):
        series = [{'ts': 5 * DAY + 3600, 'sold_per_day': 10, 'region_sale': 500},
                  {'ts': 5 * DAY + 7200, 'sold_per_day': 14, 'region_sale': 510},     # TSM's new value that morning
                  {'ts': 6 * DAY + DAY // 2, 'sold_per_day': 20, 'region_sale': None},  # a daily candle
                  {'ts': 7 * DAY, 'sold_per_day': None, 'region_sale': 600}]            # no sales count: skipped
        self.assertEqual(demand.per_day(series), {5: (14.0, 510), 6: (20.0, None)})

    def test_a_week_is_the_median_of_its_days_and_needs_two(self):
        days = {994: (10.0, 100), 995: (40.0, 300), 999: (12.0, 200), 1000: (11.0, None), 993: (500.0, 1)}
        w = demand.side(days, TODAY, demand.WEEK)          # 993 is outside the week (it ends 7 days back)
        self.assertEqual((w['sold'], w['price'], w['from'], w['to'], w['days']), (11.5, 200, 994, 1000, 4))
        self.assertIsNone(demand.side({1000: (10.0, 1)}, TODAY, demand.WEEK))    # one day: too few

    def test_the_earlier_week_is_3_to_4_weeks_back_else_2_to_3(self):
        self.assertEqual(demand.choose_then({1: weeks(10, 12)}, TODAY), (21, 28))
        short = {1: {d: (1.0, 1) for d in list(range(981, 987)) + list(NOW)}}     # history from day 981 only
        self.assertEqual(demand.choose_then(short, TODAY), (14, 21))
        self.assertIsNone(demand.choose_then({1: {d: (1.0, 1) for d in NOW}}, TODAY))

    def test_the_typical_item_is_the_median_change_of_items_that_sell(self):
        days_of = market_of({1: weeks(100, 400), 2: weeks(1, 3)})    # item 2 sells under 5 a day: left out
        t = demand.typical(days_of, TODAY, (21, 28))
        self.assertEqual((round(t['factor'], 3), t['items'], t['known']), (1.2, 21, True))
        few = demand.typical({1: weeks(10, 30)}, TODAY, (21, 28))
        self.assertEqual((few['factor'], few['items'], few['known']), (1.0, 1, False))    # no market change assumed

    def test_selling_more_against_the_typical_item_and_the_likely_reason(self):
        # the typical item +20%: selling more needs 1.2 x 1.5 = +80% or more; selling less +20% x 2/3 = -20% or less
        days_of = market_of({
            1: weeks(100, 300, 250, price_then=10000, price_now=12000),   # x3, price +20%: more demand
            2: weeks(100, 300, 300, price_then=10000, price_now=8000),    # x3, price -20%: more supply
            3: weeks(100, 300, 300, price_then=10000, price_now=10500),   # x3, price +5%: more demand met
            4: weeks(100, 50, 50, price_then=10000, price_now=15000),     # half, price up: scarcer
            5: weeks(100, 50, 80, price_then=10000, price_now=7000),      # half, price down: less demand
            6: weeks(100, 170, 170),                                      # +70% = 1.42x the typical: in step
            7: weeks(100, 79, 79),                                        # -21% = 0.66x the typical: selling less
            8: weeks(0, 20, 20),                                          # sold none then
            9: weeks(2, 4, 4),                                            # under 5 a day both weeks: no call
        })
        ctx = demand.context(days_of)
        self.assertEqual((ctx['today'], ctx['then']), (TODAY, (21, 28)))
        c = {i: demand.compare(days_of[i], ctx) for i in range(1, 10)}
        self.assertEqual(c[1]['reading'], 'more_demand')
        self.assertAlmostEqual(c[1]['vs_then']['change'], 2.0)
        self.assertAlmostEqual(c[1]['vs_then']['rel'], 2.5)           # x3 / x1.2
        self.assertAlmostEqual(c[1]['price_change'], 0.2)
        # the week before: the typical item sold the same (12 a day both weeks), so +20% is in step
        self.assertEqual(c[1]['vs_prev']['trend'], 'steady')         # 250 -> 300
        self.assertEqual(c[2]['reading'], 'more_supply')
        self.assertEqual(c[2]['vs_prev']['trend'], 'steady')         # 300 -> 300
        self.assertEqual(c[3]['reading'], 'more_demand_met')         # a 5% price move counts as the same price
        self.assertEqual(c[4]['reading'], 'less_supply')
        self.assertEqual(c[5]['reading'], 'less_demand')
        self.assertEqual(c[5]['vs_prev']['trend'], 'down')           # 80 -> 50: 0.63x, still falling
        self.assertEqual((c[6]['vs_then']['trend'], c[6]['reading']), ('steady', 'steady'))
        self.assertEqual(c[7]['vs_then']['trend'], 'down')
        self.assertEqual(c[7]['reading'], 'less')
        self.assertEqual(c[8]['vs_then'], {'change': None, 'rel': None, 'trend': 'up', 'from_nothing': True})
        self.assertIsNone(c[9]['vs_then'])
        # gold a day gained beyond the typical change: 120s x (300 - 100 x 1.2) = 21,600s = 216g
        self.assertEqual(demand.extra_gold(c[1], ctx['typical_then']['factor']), 12000 * 180)
        self.assertEqual(demand.extra_gold(c[5], ctx['typical_then']['factor']), 7000 * (50 - 120))

    def test_lists_in_order_of_gold_with_your_way_in(self):
        days_of = market_of({1: weeks(100, 300, 300, price_now=12000), 2: weeks(10, 100, 100, price_now=50000),
                             3: weeks(100, 50, 50), 4: weeks(100, 20, 20, price_now=100)})
        items = {1: item(1, 'Arcanite Bar'), 2: item(2, 'Flask of Supreme Power'), 3: item(3, 'Wool Cloth')}
        ways = {2: {'ways': [{'kind': 'craft'}], 'yours': True, 'sources': ['made by Alchemy']}}
        rows = demand.build(days_of, demand.context(days_of), items, ways)
        up = demand.page(rows, 'up')
        # Flask: 500s x (100 - 12) = 44,000s; Arcanite: 120s x (300 - 120) = 21,600s
        self.assertEqual([r['name'] for r in up['rows']], ['Flask of Supreme Power', 'Arcanite Bar'])
        self.assertEqual((up['up'], up['down'], up['steady'], up['compared']), (2, 2, 20, 24))
        self.assertTrue(up['rows'][0]['yours'])
        self.assertEqual(up['rows'][0]['sources'], ['made by Alchemy'])
        down = demand.page(rows, 'down')
        # Wool: 100s x (50 - 120) = -7,000s; item 4: 1s x (20 - 120) = -100s, most lost first
        self.assertEqual([r['item_id'] for r in down['rows']], [3, 4])
        self.assertEqual(down['rows'][1]['name'], '4')               # no item data: its id
        self.assertEqual(demand.page(rows, 'up', 'yours')['total'], 1)
        self.assertEqual(demand.build(days_of, None, items, ways), [])

    def test_market_signal(self):
        days_of = market_of({1: weeks(100, 300, 300)})
        ctx = demand.context(days_of)
        s = demand.signal(demand.compare(days_of[1], ctx), ctx)
        self.assertEqual((s['name'], s['score']), ('Demand trend', 1))
        # day 973 = 31 Aug 1972, day 994 = 21 Sep 1972
        self.assertEqual(s['reading'], 'sold a day in the region, the median of each week: 100 (31 Aug-6 Sep) → '
                                       '300 (21 Sep-27 Sep), +200%; the typical item +20%')
        none = demand.signal(None, ctx)
        self.assertIsNone(none['score'])
        self.assertIn('not enough history', none['reading'])

    def test_history_region_days_with_the_starter_history(self):
        today = int(time.time()) // DAY      # recent days: older snapshots are folded, a year back dropped
        with tempfile.TemporaryDirectory() as tmp:
            h = History(Path(tmp) / 'h.db')
            seed = Path(tmp) / 'seed.json.gz'
            with gzip.open(seed, 'wt', encoding='utf-8') as f:
                # [day, open, high, low, close, listings, market, region_market, region_sale, sold_per_day]
                json.dump({'items': {'7': [[today - 2, 1, 1, 1, 1, 3, 1, 1, 900, 55.0],
                                           [today - 1, 1, 1, 1, 1, 3, 1, 1, 900, 66.0],
                                           [today - 60, 1, 1, 1, 1, 3, 1, 1, 900, 77.0]]}}, f)
            h.seed_path = seed
            p = lambda spd, rs: {'minBuyout': 100, 'marketValue': 100, 'regionSoldPerDay': spd, 'regionSale': rs}
            h.record('Realm', (today - 1) * DAY + 3600, {7: p(10.0, 800)})
            h.record('Realm', (today - 1) * DAY + 7200, {7: p(12.0, 810)})
            h.record('Realm', today * DAY + 3600, {7: p(14.0, 820), 8: p(None, 5)})
            got = h.region_days(days=35, now=today * DAY + 7200)
        # own history: the day's last snapshot; the starter fills only days your own history lacks, and only 35 back
        self.assertEqual(got, {7: {today - 2: (55.0, 900), today - 1: (12.0, 810), today: (14.0, 820)}})

    def test_market_and_investments_show_it(self):
        days_of = market_of({1: weeks(100, 300, 300)})
        ctx = demand.context(days_of)
        series = [{'ts': d * DAY + DAY // 2, 'sold_per_day': v[0], 'region_sale': v[1], 'min_buyout': 100}
                  for d, v in sorted(days_of[1].items())]
        m = market.build(1, item(1, 'Arcanite Bar'), {}, series, TODAY * DAY + DAY // 2, demand_ctx=ctx)
        self.assertEqual(m['signals'][-1]['name'], 'Demand trend')
        self.assertEqual(m['demand']['vs_then']['trend'], 'up')
        self.assertNotIn('Demand trend', [s['name'] for s in market.build(1, None, {}, series, 0)['signals']])
        inv = investments.build({'items': [{'id': 1, 'name': 'Arcanite Bar'}]}, {1: item(1, 'Arcanite Bar')}, [],
                                {}, lambda iid: series, [], 0.05, now=TODAY * DAY, demand_ctx=ctx)
        self.assertEqual(inv['items'][0]['demand']['reading'], 'more_demand_met')


if __name__ == '__main__':
    unittest.main()
