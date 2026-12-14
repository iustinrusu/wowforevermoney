"""Everloot drop rates: the parser, and the cross-check against Wowhead Forever counts (hand-worked numbers)."""
import json
import tempfile
import unittest
from pathlib import Path

from wfm import audit, everloot

LINEN, WOOL, COPPER = 2589, 2592, 2770
THUG, BANDIT, VEIN = 100, 101, 1731


def page(rates, offset=0, total=None):
    return {'dataAsOf': '2026-11-15T00:00:14Z', 'offset': offset, 'limit': 500, 'total': total or len(rates),
            'rates': rates}


PAGES = {'items': {
    str(LINEN): {'name': 'Linen Cloth', 'read': '2026-11-14', 'tabs': {
        'dropped-by': {'kind': 'npc', 'rows': [{'id': THUG, 'count': 300, 'outof': 1000},
                                               {'id': BANDIT, 'count': 100, 'outof': 1000}]},
        'skinned-from': {'kind': 'npc', 'rows': [{'id': THUG, 'count': 5, 'outof': 50}]}}},
    str(COPPER): {'name': 'Copper Ore', 'read': '2026-11-14', 'tabs': {
        'mined-from-object': {'kind': 'object', 'rows': [{'id': VEIN, 'count': 965, 'outof': 1000}]},
        'fished-in': {'kind': 'zone', 'rows': [{'id': 40, 'count': 3, 'outof': 900}]}}}}}


class ParserTests(unittest.TestCase):
    def test_pages_are_merged_and_odd_rows_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'drops_1.json').write_text(json.dumps(page([
                {'sourceNpcId': THUG, 'itemId': LINEN, 'kills': 100, 'drops': 31, 'reporters': 4},
                {'sourceObjectId': VEIN, 'itemId': COPPER, 'kills': 181, 'drops': 181, 'reporters': 5},
                {'sourceNpcId': THUG, 'itemId': WOOL, 'kills': 10, 'drops': 11},          # more drops than loots
                {'itemId': WOOL, 'kills': 10, 'drops': 1}], total=5)), encoding='utf-8')  # no source
            Path(d, 'drops_2.json').write_text(json.dumps(page([
                {'sourceNpcId': BANDIT, 'itemId': LINEN, 'kills': 40, 'drops': 4, 'sourceName': 'Bandit'}], 500, 5)),
                encoding='utf-8')
            Path(d, 'other.json').write_text('{}', encoding='utf-8')                       # not a drops page
            ev = everloot.load(Path(d))
        self.assertEqual(len(ev['rates']), 3)
        self.assertEqual(ev['bad'], 2)
        self.assertEqual(ev['files'], ['drops_1.json', 'drops_2.json'])
        self.assertEqual((ev['as_of'], ev['total']), ('2026-11-15', 5))
        self.assertEqual(ev['rates'][('npc', THUG, LINEN)], {'looted': 100, 'count': 31, 'reporters': 4, 'name': ''})
        self.assertEqual(ev['rates'][('object', VEIN, COPPER)]['count'], 181)
        self.assertEqual(ev['rates'][('npc', BANDIT, LINEN)]['name'], 'Bandit')

    def test_no_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(everloot.load(Path(d))['rates'], {})


class CompareTests(unittest.TestCase):
    def test_wowhead_counts_prefer_dropped_by(self):
        wh = everloot.wowhead_counts(PAGES)
        self.assertEqual(wh[('npc', THUG, LINEN)]['tab'], 'dropped-by')     # not the skinned-from row
        self.assertEqual(wh[('npc', THUG, LINEN)]['outof'], 1000)
        self.assertEqual(wh[('object', VEIN, COPPER)]['count'], 965)
        self.assertNotIn(('zone', 40, COPPER), wh)                          # fishing zones are not comparable

    def test_z_score_by_hand(self):
        # 30% of 1000 vs 10% of 1000: pooled 20%, se = sqrt(0.2 x 0.8 x 2/1000) = 0.017889; gap 0.2 -> 11.18
        self.assertAlmostEqual(everloot.z_score(300, 1000, 100, 1000), 0.2 / (0.2 * 0.8 * 2 / 1000) ** 0.5)
        self.assertEqual(everloot.z_score(1, 0, 1, 10), 0.0)

    def test_verdicts(self):
        ev = {'rates': {
            ('npc', THUG, LINEN): {'looted': 100, 'count': 31, 'reporters': 4, 'name': ''},     # 31% vs 30%: agree
            ('npc', BANDIT, LINEN): {'looted': 400, 'count': 120, 'reporters': 9, 'name': ''},  # 30% vs 10%: a gap
            ('object', VEIN, COPPER): {'looted': 20, 'count': 20, 'reporters': 2, 'name': ''},  # 20 loots: too few
            ('npc', 999, WOOL): {'looted': 500, 'count': 50, 'reporters': 3, 'name': ''}}}      # not on Wowhead
        c = everloot.compare(ev, PAGES)
        self.assertEqual(c['counts'], {'agree': 1, 'gap': 1, 'small': 1})
        self.assertEqual(c['pairs'][0]['source'], BANDIT)                    # gaps first
        self.assertEqual(c['pairs'][0]['verdict'], 'gap')
        # a big ratio from a moderate sample is still "agree" when it is within the noise: 45% of 33 vs 30% of 1000
        noisy = {'rates': {('npc', THUG, LINEN): {'looted': 33, 'count': 15, 'reporters': 4, 'name': ''}}}
        self.assertEqual(everloot.compare(noisy, PAGES)['pairs'][0]['verdict'], 'agree')

    def test_data_health_entry(self):
        ev = {'rates': {('npc', BANDIT, LINEN): {'looted': 400, 'count': 120, 'reporters': 9, 'name': ''}},
              'as_of': '2026-11-15'}
        names = {LINEN: 'Linen Cloth'}
        c = audit.everloot_check(ev, PAGES, lambda i: names.get(i, f'item {i}'))
        self.assertEqual(c['status'], 'warn')
        self.assertIn('CC BY-SA 4.0', c['detail'])
        self.assertIn('not used in any number', c['detail'])
        self.assertTrue(c['examples'][0].startswith('Far apart: Linen Cloth from mob 101: Wowhead Forever 10.0% of '
                                                    '1,000 loots (dropped-by), Everloot 30.0% of 400 loot windows'))
        self.assertEqual(audit.everloot_check({}, PAGES, str)['status'], 'info')


class FillTests(unittest.TestCase):
    def test_gaps_only_from_big_samples_and_wowhead_wins(self):
        mobs = {THUG: {'id': THUG, 'name': 'Thug', 'looted': 1000, 'items': {LINEN: 0.3}, 'counts': {LINEN: (300, 1000)},
                       'read': '2026-11-14', 'complete': False, 'small_sample': False}}
        ev = {'rates': {('npc', THUG, LINEN): {'looted': 100, 'count': 90, 'reporters': 3, 'name': ''},   # Wowhead has it
                        ('npc', THUG, WOOL): {'looted': 40, 'count': 10, 'reporters': 3, 'name': ''},     # a gap: filled
                        ('npc', BANDIT, WOOL): {'looted': 29, 'count': 9, 'reporters': 3, 'name': ''},    # too few loots
                        ('npc', 999, WOOL): {'looted': 60, 'count': 6, 'reporters': 3, 'name': 'Ghoul'},  # Everloot only
                        ('object', VEIN, COPPER): {'looted': 99, 'count': 99, 'reporters': 3, 'name': ''}}}
        touched = everloot.fill_mob_gaps(mobs, ev)
        self.assertEqual(touched, {THUG, 999})
        self.assertEqual(mobs[THUG]['items'], {LINEN: 0.3, WOOL: 0.25})
        self.assertEqual(mobs[THUG]['everloot_items'], {WOOL})
        self.assertEqual(mobs[THUG]['looted'], 1000)
        self.assertNotIn(BANDIT, mobs)
        self.assertEqual((mobs[999]['items'], mobs[999]['looted'], mobs[999]['small_sample']), ({WOOL: 0.1}, 60, False))


if __name__ == '__main__':
    unittest.main()


class FetchTests(unittest.TestCase):
    """The refresh (python -m wfm.everloot --update): every page, a key in the header only, never a half refresh."""

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        self.dir = self.tmp / 'everloot'
        self.dir.mkdir()
        (self.dir / 'drops_1.json').write_text('{"rates": []}', encoding='utf-8')     # what was there before
        self.asked, self.logged = [], []

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def opener(self, pages, fail_at=None):
        import io
        import urllib.error
        from email.message import Message

        def open_(req, timeout=None):
            self.asked.append((req.full_url, req.get_header('Authorization'), req.get_header('User-agent')))
            n = len(self.asked)
            if n == fail_at:
                h = Message()
                h['Retry-After'] = '1800'
                raise urllib.error.HTTPError(req.full_url, 429, 'Too Many Requests', h, io.BytesIO(b''))
            return io.BytesIO(json.dumps(pages[n - 1]).encode('utf-8'))
        return open_

    def pages(self, limit):
        rate = lambda i: {'sourceNpcId': 100 + i, 'itemId': 7, 'kills': 50, 'drops': 5}
        nxt = lambda off: f'https://everloot.app/api/rollups/drops?limit={limit}&offset={off}'
        return [{'rates': [rate(0), rate(1)], 'total': 3, 'dataAsOf': '2026-12-14T08:00:00Z', 'next': nxt(2)},
                {'rates': [rate(2)], 'total': 3, 'dataAsOf': '2026-12-14T08:00:00Z', 'next': None}]

    def test_with_a_key_every_page_and_the_key_only_in_the_header(self):
        r = everloot.fetch('evl_secret', self.dir, self.opener(self.pages(5000)), self.logged.append)
        self.assertEqual(r, {'pages': 2, 'rates': 3, 'total': 3, 'as_of': '2026-12-14'})
        self.assertEqual(self.asked[0][0], 'https://everloot.app/api/rollups/drops?limit=5000&offset=0')
        self.assertEqual([a[1] for a in self.asked], ['Bearer evl_secret'] * 2)
        self.assertEqual(self.asked[0][2], 'WoWForeverMoney/0.1 (personal gold tool)')
        self.assertEqual([f.name for f in everloot.files(self.dir)], ['drops_1.json', 'drops_2.json'])
        self.assertEqual(len(everloot.load(self.dir)['rates']), 3)
        self.assertFalse(any('evl_secret' in line for line in self.logged))      # never logged
        self.assertFalse((self.tmp / 'everloot.new').exists())

    def test_without_a_key_smaller_pages_and_no_header(self):
        everloot.fetch('', self.dir, self.opener(self.pages(500)), self.logged.append)
        self.assertEqual(self.asked[0][0], 'https://everloot.app/api/rollups/drops?limit=500&offset=0')
        self.assertEqual([a[1] for a in self.asked], [None, None])

    def test_a_refresh_that_stops_keeps_the_old_files(self):
        with self.assertRaises(everloot.FetchStopped) as c:
            everloot.fetch('', self.dir, self.opener(self.pages(500), fail_at=2), self.logged.append)
        self.assertIn('429', str(c.exception))
        self.assertIn('try again in 1800 s', str(c.exception))
        self.assertIn('a key raises it', str(c.exception))
        self.assertEqual(json.loads((self.dir / 'drops_1.json').read_text(encoding='utf-8')), {'rates': []})
        self.assertEqual(len(everloot.files(self.dir)), 1)
        self.assertFalse((self.tmp / 'everloot.new').exists())

    def test_a_next_link_elsewhere_is_not_followed(self):
        pages = self.pages(500)
        pages[0]['next'] = 'https://example.com/steal'
        with self.assertRaises(everloot.FetchStopped):
            everloot.fetch('evl_secret', self.dir, self.opener(pages), self.logged.append)
        self.assertEqual(len(self.asked), 1)                                     # the key went nowhere else


class SettingsSaveTests(unittest.TestCase):
    def test_every_setting_the_page_saves_is_allowed(self):
        """2026-12-14: busy_farms was on the Settings page but not in the app's allowed list, so it was never saved."""
        import re
        js = (Path(__file__).resolve().parent.parent / 'web' / 'app.js').read_text(encoding='utf-8')
        app_py = (Path(__file__).resolve().parent.parent / 'wfm' / 'app.py').read_text(encoding='utf-8')
        block = js[js.index("$('#save').onclick"):]
        block = block[block.index('const body = {'):block.index("await api('/api/settings'")]
        sent = set(re.findall(r'\b([a-z_]+): ', block)) - {'enabled', 'min_daily_profit_gold', 'realm', 'region'} | {'realm'}
        self.assertIn('busy_farms', sent)
        allowed = set(re.findall(r"'([a-z_]+)'", app_py[app_py.index('allowed = {'):app_py.index('clean = {')]))
        self.assertEqual(sorted(sent - allowed), [])


class AutoRefreshTests(unittest.TestCase):
    """2026-12-14 (the user: "can't we automate the fresh rates on app startup?"): with a key, at most once a day."""

    def setUp(self):
        import threading
        from types import SimpleNamespace
        from wfm import app as app_mod
        self.app_mod = app_mod
        self.saved = (app_mod.everloot_mod.fetch, app_mod.everloot_mod.age_hours, app_mod.log)
        self.calls, self.logged, self.done = [], [], threading.Event()

        def fake_fetch(key, log=None):
            self.calls.append(key)
            self.done.set()
            return {'pages': 3, 'rates': 10014, 'total': 10014, 'as_of': '2026-12-14'}
        app_mod.everloot_mod.fetch = fake_fetch
        app_mod.log = self.logged.append
        self.settings = {'everloot_key': 'evl_k', 'everloot_auto': True}
        self.app = app_mod.App.__new__(app_mod.App)
        self.app.settings = SimpleNamespace(snapshot=lambda: dict(self.settings))

    def tearDown(self):
        m = self.app_mod
        m.everloot_mod.fetch, m.everloot_mod.age_hours, m.log = self.saved

    def age(self, hours):
        self.app_mod.everloot_mod.age_hours = lambda *a, **k: hours

    def test_a_day_old_or_missing_with_a_key_refreshes(self):
        for hours in (25.0, None):
            self.calls.clear(); self.done.clear()
            self.age(hours)
            self.assertTrue(self.app.maybe_refresh_everloot())
            self.assertTrue(self.done.wait(5))
            self.assertEqual(self.calls, ['evl_k'])
        import time
        for _ in range(50):                                  # the thread logs after fetch returns
            if any('refreshed' in l for l in self.logged):
                break
            time.sleep(0.02)
        self.assertTrue(any('10,014 rates' in l for l in self.logged))
        self.assertFalse(any('evl_k' in l for l in self.logged))

    def test_fresh_files_no_key_or_switched_off_do_nothing(self):
        self.age(3.0)
        self.assertFalse(self.app.maybe_refresh_everloot())          # less than a day old
        self.age(30.0)
        self.settings['everloot_auto'] = False
        self.assertFalse(self.app.maybe_refresh_everloot())          # Settings: off
        self.settings.update(everloot_auto=True, everloot_key='')
        self.assertFalse(self.app.maybe_refresh_everloot())          # no key: Everloot's terms ask for one
        self.assertEqual(self.calls, [])

    def test_one_at_a_time(self):
        import threading
        gate = threading.Event()
        started = threading.Event()

        def slow(key, log=None):
            started.set()
            gate.wait(5)
            return {'pages': 1, 'rates': 1, 'total': 1, 'as_of': ''}
        self.app_mod.everloot_mod.fetch = slow
        self.age(30.0)
        self.assertTrue(self.app.maybe_refresh_everloot())
        self.assertTrue(started.wait(5))
        self.assertFalse(self.app.maybe_refresh_everloot())          # still running
        gate.set()

    def test_age_from_the_newest_file(self):
        import os
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertIsNone(everloot.age_hours(tmp))
            f = tmp / 'drops_1.json'
            f.write_text('{}', encoding='utf-8')
            os.utime(f, (1000000.0, 1000000.0))
            self.assertAlmostEqual(everloot.age_hours(tmp, now=1000000.0 + 7200), 2.0)
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
