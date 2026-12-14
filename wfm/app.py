"""The running app: watches every data source, recomputes, keeps history, and serves the web page."""
from __future__ import annotations

import json
import queue
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import anomalies, audit, classicmobs, coverage
from . import advisor as advisor_mod
from . import altplanner as altplanner_mod
from . import demand as demand_mod
from . import everloot as everloot_mod
from . import progression as progression_mod
from . import recipefinder as recipefinder_mod
from . import done as done_mod
from . import niches as niches_mod
from . import sniper as sniper_mod
from . import investments as investments_mod
from . import market as market_mod
from . import markets as markets_mod
from . import profile as profile_mod
from .alerts import EventLog, desktop_notify, diff_runs
from .engine import MOB_KINDS, Engine, box_contents
from .history import KEEP_DAYS, History, fetch_seed
from .paths import DATA, ROOT, WEB, GamePaths, find_wow_dir
from .pricing import ah_sell, fmt_money, proceeds
from .settings import Settings
from .world import World

POLL_SECONDS = 15
WOWHEAD = 'https://www.wowhead.com/forever/item={}'


def log(msg: str):
    line = f'[{time.strftime("%H:%M:%S")}] {msg}'
    print(line, flush=True)
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(DATA / 'app.log', 'a', encoding='utf-8') as fh:
            fh.write(line + '\n')
    except OSError:
        pass


# Settings only the page reads: saving one doesn't recalculate. 'motion' (Settings "Motion", the Night watch look):
# 'system' follows the system's reduce-motion setting (Windows: "Animation effects"), 'on' or 'off' decide outright.
PAGE_ONLY_SETTINGS = {'motion'}
MOTION_CHOICES = ('system', 'on', 'off')


class App:
    def __init__(self):
        self.settings = Settings()
        wow = find_wow_dir(self.settings.snapshot().get('wow_dir'))
        if not wow:
            raise SystemExit('Could not find your World of Warcraft folder with _forever_ in it. '
                             'Set "wow_dir" in data/settings.json.')
        self.world = World(GamePaths(wow), self.settings, log)
        self.history = History()
        # starter price history for the Market charts of a new install (from the git branch market-data, daily)
        threading.Thread(target=lambda: log(f'Starter price history: {fetch_seed()}'), daemon=True).start()
        self.events = EventLog()
        self.result: dict | None = None
        self.generated_at = 0
        self.audit: list[dict] = []
        self.listeners: list[queue.Queue] = []
        self.lock = threading.RLock()
        self._settings_dirty = threading.Event()
        self._force = threading.Event()
        self.tips = self._load_tips()
        self.swings: dict[int, dict] = {}       # values that swing, the last 24 hours (anomalies.swings)
        self._values_prev: dict | None = None   # the last price update's values, to compare with
        self._alts_lock = threading.Lock()      # the alt planner's levelling paths, worked out once per recalculation
        self._alts_for = None
        self._demand_lock = threading.Lock()    # demand trends: read again after each new TSM scan (demand.py)
        self._phases_prev: dict | None = None   # each item's peak-and-fade phase at the last recalculation

    # ---------- compute ----------
    def _load_tips(self) -> dict:
        p = DATA / 'tips.json'
        try:
            return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
        except ValueError:
            return {}

    def effective_settings(self) -> tuple[dict, dict]:
        """Manual settings with detected character data (level, gold, faction, professions) applied on top, plus
        what you ticked as done for today (done.py) for the character the app plans for."""
        eff, det = profile_mod.apply(self.settings.snapshot(), self.world.profile)
        eff['done_today'] = done_mod.today(self.character())
        return eff, det

    def character(self) -> str:
        return self.settings.snapshot().get('character') or (self.world.profile or {}).get('active') or ''

    def mark_done(self, body: dict) -> dict:
        items = done_mod.mark(self.character(), str(body.get('key') or ''), body.get('done') or 0, body.get('of') or 0,
                              str(body.get('title') or ''), bool(body.get('undo')))
        self._settings_dirty.set()          # recalculate: the next best takes the freed place
        return {'done_today': items}

    def recompute(self, reason: str):
        with self.lock:
            t = time.time()
            settings, _ = self.effective_settings()
            result = Engine(self.world, settings).run()
            result['prices'] = self.world.prices
            result['by_key'] = {o.key: o for o in result['opportunities']}
            # Only market/data changes produce "what changed" events; changing your settings shouldn't spam alerts.
            events = diff_runs(self.result, result, settings, self.name) if reason.startswith('data changed') else []
            # what you see: Top picks and the plan; a new price-check finding there becomes an alert
            shown = {k for keys in (result.get('top') or {}).values() for k in keys} | \
                {a.get('key') for a in ((result.get('plan') or {}).get('actions') or [])}
            events += anomalies.new_events((self.result or {}).get('anomalies'), result.get('anomalies') or {}, shown)
            try:
                events += self._mark_progression()        # before _mark_demand: it compares with the last phases
            except Exception:
                log('Server phase:\n' + traceback.format_exc())
            try:
                events += self._mark_demand(result, settings, shown)
            except Exception:
                log('Demand trends:\n' + traceback.format_exc())
            self.result, self.generated_at = result, int(time.time())
            self._track_swings(result, settings)
            self.reading_queue = self._reading_queue(result, settings)
            self.audit = audit.run(self.world, Engine(self.world, settings)) + [
                anomalies.audit_check(result), anomalies.value_rule_check(result), anomalies.swing_check(self.swings),
                coverage.queue_check(self.reading_queue, float(settings.get('kills_per_hour', 60) or 60))]
            self._write_item_checks(result)
            self._write_prices(result, settings)
            self.tips = self._load_tips()
        log(f'Recomputed ({reason}) in {time.time() - t:.1f}s: {len(result["opportunities"])} opportunities')
        threading.Thread(target=self._warm_alts, daemon=True, name='alt planner').start()
        if events:
            self.events.add(events)
            alerts = settings.get('alerts') or {}
            important = [e for e in events if e.get('important')]
            if alerts.get('enabled') and alerts.get('desktop') and important:
                body = '\n'.join(e['text'] for e in important[:3])
                desktop_notify(f'WoW Forever Money: {len(important)} new', body)
        self.broadcast('update', {'version': self.world.version, 'generated_at': self.generated_at,
                                  'events': events[:10]})

    def record_history(self):
        pd = self.world.price_data
        if not pd:
            return
        realm = self.settings.snapshot().get('realm')
        times = [d.download_time for d in pd.datasets if d.scope == realm and d.kind == 'AUCTIONDB_NON_COMMODITY_DATA']
        if times and self.history.record(realm, max(times), self.world.prices):
            log(f'Saved price history for scan at {time.strftime("%Y-%m-%d %H:%M", time.localtime(max(times)))}')

    def watch_loop(self):
        while True:
            try:
                if self._force.is_set():
                    self._force.clear()
                    self._settings_dirty.clear()
                    log('Manual refresh: re-reading every source')
                    self.world.wago_checked = 0
                    self.world.load_all()
                    self.record_history()
                    self.recompute('data changed: manual refresh')
                    self._settings_dirty.wait(POLL_SECONDS)
                    continue
                changed = self.world.poll()
                if changed:
                    log(f'Reloaded: {", ".join(changed)}')
                    if 'tsm' in changed:
                        self.record_history()
                    self.recompute('data changed: ' + ', '.join(changed))
                elif self._settings_dirty.is_set():
                    self._settings_dirty.clear()
                    self.recompute('settings changed')
                else:
                    self.broadcast('tick', {'freshness': self.world.freshness()})
                if time.time() - getattr(self, '_everloot_checked', 0) > 3600:     # once an hour: due again?
                    self._everloot_checked = time.time()
                    self.maybe_refresh_everloot()
            except Exception:
                log('Watcher error:\n' + traceback.format_exc())
            self._settings_dirty.wait(POLL_SECONDS)

    def _reading_queue(self, result, settings) -> list[dict]:
        """What to read next on Wowhead Forever, items and mobs, by gold a day the app can't see yet (coverage.py)."""
        try:
            if getattr(self, '_classic_mobs', None) is None:
                self._classic_mobs = classicmobs.load_or_build(log)
            eng = Engine(self.world, settings)
            read = getattr(self.world, 'forever_pages', None) or {}
            from . import wowhead_items
            items = audit.material_coverage(self.world)['queue']
            return coverage.reading_queue(eng, result.get('opportunities') or [], self._classic_mobs,
                                          result.get('best_use') or {}, wowhead_items.page_ids(read, 'npcs'), items,
                                          eng.share)
        except Exception as e:      # a guide: never let it break a recompute
            log(f'Reading queue not worked out: {e}')
            return []

    def _scan_time(self) -> int:
        """When your realm's newest TSM scan was taken (0 if none): values are compared between scans."""
        pd = self.world.price_data
        realm = self.settings.snapshot().get('realm')
        return max((d.download_time for d in (pd.datasets if pd else []) if d.scope == realm), default=0)

    def _track_swings(self, result, settings):
        """Values that swing (anomalies.swings): compare this run's values with the last scan's, with the same
        settings (a skill-up or a new setting changes values on purpose), and list them for 24 hours."""
        try:
            values = result.get('item_values') or {}
            prices = self.world.prices or {}
            key = json.dumps({k: v for k, v in settings.items() if k != 'done_today'}, sort_keys=True, default=str)
            cur = {'scan': self._scan_time(), 'key': key,
                   'values': {i: (v, anomalies.own_price(prices.get(i))) for i, v in values.items() if v > 0}}
            prev = getattr(self, '_values_prev', None)
            found = getattr(self, 'swings', None)
            if found is None:
                found = self.swings = {}
            now = int(time.time())
            if prev and prev['key'] == key and cur['scan'] and prev['scan'] and cur['scan'] != prev['scan']:
                moved = anomalies.swings(prev['values'], cur['values'])
                valuer = Engine(self.world, settings).valuer(result.get('best_use') or {}) if moved else None
                for iid in moved:
                    (before, own_b), (after, own_a) = prev['values'][iid], cur['values'][iid]
                    found[iid] = {'ts': now, 'item_id': iid,
                                  'text': f"{self.name(iid)}: {fmt_money(before)} -> {fmt_money(after)} at "
                                          f"{time.strftime('%H:%M', time.localtime(cur['scan']))}, while its own price "
                                          f"went {fmt_money(own_b)} -> {fmt_money(own_a)}. Valued by: "
                                          f"{valuer.value(iid).how}"}
            for iid in [i for i, f in found.items() if now - f['ts'] > anomalies.SWING_KEEP]:
                del found[iid]
            if cur['scan']:
                self._values_prev = cur
        except Exception as e:      # a monitor: never let it break a recompute
            log(f'Value swing check failed: {e}')

    def _write_prices(self, result, settings):
        """The farm meter's prices (ForeverMoneyBridge Prices.lua): the app's value of every item that has a price,
        so the meter in game and the app never disagree (Engine.item_values, worked out in the run)."""
        try:
            gd = self.world.gamedata
            if not gd or not self.world.paths:
                return
            values = result.get('item_values')
            if values is None:
                eng = Engine(self.world, settings)
                values = eng.item_values(eng.valuer(result.get('best_use') or {}))
            containers = {i for i, it in gd.items.items() if it.openable}       # count as 0 until opened
            if profile_mod.write_prices(self.world.paths.addons, values, int(time.time()), containers):
                log(f'Farm meter prices updated ({sum(1 for v in values.values() if v > 0):,} items)')
        except Exception as e:      # never let the meter's file break a recompute
            log(f'Farm meter prices not written: {e}')

    def _write_item_checks(self, result):
        """Ask the addon to verify, in game, the items behind the current recommendations (and disagreements)."""
        try:
            important = set()
            by = {o.key: o for o in result['opportunities']}
            for keys in result['top'].values():
                for k in keys:
                    o = by.get(k)
                    if not o:
                        continue
                    important.add(o.item_id)
                    important.update(m['item_id'] for m in o.detail.get('mats', []))
                    important.update(f['item_id'] for f in o.detail.get('fish', [])[:15])
            for c in (self.world.forever_containers or {}).values():
                important.update(int(r[0]) for r in c.get('items', [])[:10])
            ids = self.world.item_checks_wanted(important)
            if profile_mod.write_item_checks(self.world.paths.addons, ids):
                log(f'Asked ForeverMoneyBridge to verify {len(ids)} items in game (on your next login or /reload)')
            self.checks_requested = len(ids)
        except Exception as e:      # never let this break a recompute
            log(f'Could not write item checks: {e}')

    def start(self):
        try:
            profile_mod.install_addon(ROOT / 'addon' / profile_mod.ADDON_NAME, self.world.paths.addons, log)
        except OSError as e:
            log(f'Could not install the ForeverMoneyBridge addon: {e}')
        log('Loading data...')
        self.world.load_all()
        self.record_history()
        self.recompute('startup')
        threading.Thread(target=self.watch_loop, daemon=True, name='watcher').start()
        self.maybe_refresh_everloot()            # in the background; the watcher picks up the new files

    def maybe_refresh_everloot(self) -> bool:
        """Refresh Everloot's drop rates in the background when the app starts and then once a day while it runs
        (the user, 2026-12-14: "can't we automate the fresh rates on app startup?"): only with the user's own key
        (Settings, everloot_key; Everloot's terms ask for one to copy its data in bulk), only when Settings
        everloot_auto is on, and only when the newest file is at least a day old. A refresh that stops keeps the old
        files (everloot.fetch). Returns True when one was started."""
        s = self.settings.snapshot()
        key = str(s.get('everloot_key') or '').strip()
        if not key or s.get('everloot_auto') is False:
            return False
        age = everloot_mod.age_hours()
        if age is not None and age < everloot_mod.REFRESH_HOURS:
            return False
        lock = self.__dict__.setdefault('_everloot_lock', threading.Lock())
        if not lock.acquire(blocking=False):
            return False                         # one is running already

        def run():
            try:
                r = everloot_mod.fetch(key, log=lambda m: None)
                log(f"Everloot: drop rates refreshed, {r['rates']:,} rates in {r['pages']} page(s), data as of {r['as_of']}")
            except everloot_mod.FetchStopped as e:
                log(f'Everloot refresh stopped: {e}. The files from before are kept.')
            except Exception as e:               # never let it break the app
                log(f'Everloot refresh failed: {e}. The files from before are kept.')
            finally:
                lock.release()
        threading.Thread(target=run, daemon=True, name='everloot refresh').start()
        return True

    # ---------- views ----------
    def name(self, iid: int) -> str:
        it = self.world.gamedata.items.get(iid) if self.world.gamedata else None
        return it.name if it else f'Item {iid}'

    def opp_view(self, o) -> dict:
        d = o.to_dict()
        it = self.world.gamedata.items.get(o.item_id)
        d['name'] = it.name if it else ''
        d['quality'] = it.quality if it else 1
        d['wowhead'] = WOWHEAD.format(o.item_id)
        d['tip'] = (self.tips.get(str(o.item_id)) or {}).get('summary')
        d['sells'] = (o.detail.get('liquidity') or {}).get('sold_per_day')
        return d

    def plan_view(self, plan: dict | None) -> dict | None:
        """The plan with each step's item name and quality, so the page can link the name in its title to Wowhead."""
        if not plan:
            return plan
        gd = self.world.gamedata

        def step(a):
            it = gd.items.get(a.get('item_id')) if gd and a and a.get('item_id') else None
            return {**a, 'item_name': it.name, 'quality': it.quality} if it else a
        return {**plan, 'actions': [step(a) for a in plan.get('actions') or []],
                'goal': step(plan['goal']) if plan.get('goal') else plan.get('goal')}

    def state(self) -> dict:
        r = self.result or {'top': {}, 'opportunities': []}
        by = r.get('by_key', {})
        counts = {}
        for o in r['opportunities']:
            counts[o.kind] = counts.get(o.kind, 0) + 1
        pd = self.world.price_data
        effective, detected = self.effective_settings()
        chars = {n: {k: c.get(k) for k in ('name', 'faction', 'level', 'money', 'professions', 'source')}
                 for n, c in (self.world.profile.get('characters') or {}).items()}
        return {
            'generated_at': self.generated_at, 'version': self.world.version,
            'freshness': self.world.freshness(), 'settings': self.settings.snapshot(),
            'effective': effective, 'detected': detected, 'characters': chars,
            'active_character': self.settings.snapshot().get('character') or self.world.profile.get('active'),
            'last_played': self.world.profile.get('active'),
            'pack_status': getattr(self.world, 'pack_status', ''),
            'done_today': done_mod.today(self.character()),
            'day_starts': done_mod.DAY_STARTS,
            'realms': pd.realms() if pd else [], 'client_build': self.world.client_build,
            'counts': counts, 'audit_summary': audit.summary(self.audit),
            'top': {sec: [self.opp_view(by[k]) for k in keys if k in by] for sec, keys in r['top'].items()},
            'plan': self.plan_view(r.get('plan')), 'time_value_source': r.get('time_value_source'),
            'deposits': r.get('deposits'),         # AH deposits as your game states them (checklist B3)
            'events': self.events.recent(20),
            'professions_available': sorted({rc.profession for rc in self.world.gamedata.recipes}) if self.world.gamedata else [],
        }

    def opps(self, qs: dict) -> list[dict]:
        r = self.result or {'opportunities': []}
        kinds = set(filter(None, (qs.get('kind', [''])[0]).split(',')))
        text = qs.get('q', [''])[0].lower()
        prof = qs.get('profession', [''])[0]
        doable = qs.get('doable', [''])[0] == '1'
        hide_flags = set(filter(None, qs.get('hide', [''])[0].split(',')))
        key = qs.get('key', [''])[0]                       # one row by its key (a farm area's mobs and chests)
        out = []
        for o in r['opportunities']:
            if key and o.key != key:
                continue
            if kinds and o.kind not in kinds:
                continue
            if prof and o.profession != prof:
                continue
            if doable and not o.doable:
                continue
            if hide_flags and hide_flags & set(o.flags):
                continue
            if text and text not in o.title.lower():
                continue
            out.append(o)
        sort = qs.get('sort', ['score'])[0]
        out.sort(key=lambda o: (getattr(o, sort, 0) or 0), reverse=True)
        limit = int(qs.get('limit', ['400'])[0])
        return [self.opp_view(o) for o in out[:limit]]

    def search(self, text: str, limit=60) -> list[dict]:
        text = text.lower().strip()
        gd = self.world.gamedata
        if not text or not gd:
            return []
        hits = []
        for it in gd.items.values():
            if text in it.name.lower() or text == str(it.id):
                p = self.world.prices.get(it.id) or {}
                hits.append({'id': it.id, 'name': it.name, 'quality': it.quality, 'category': it.category,
                             'min_buyout': p.get('minBuyout'), 'market': p.get('marketValue'),
                             'listings': p.get('numAuctions', 0), 'sold_per_day': p.get('regionSoldPerDay'),
                             'vendor_sell': it.sell_price, 'has_price': bool(p)})
        hits.sort(key=lambda h: (not h['has_price'], -(h['sold_per_day'] or 0), h['name']))
        return hits[:limit]

    def item(self, iid: int) -> dict:
        w = self.world
        gd = w.gamedata
        it = gd.items.get(iid)
        eng = Engine(w, self.effective_settings()[0])
        qi = (w.questie.items.get(iid) if w.questie else None) or {}
        drops = []
        rates = w.drop_rates.get(iid, {})
        for npc_id in (qi.get('npcDrops') or [])[:40]:
            npc = w.questie.npcs.get(npc_id, {})
            drops.append({'npc': npc_id, 'name': npc.get('name', f'NPC {npc_id}'), 'zone': gd.zones.get(npc.get('zoneID'), ''),
                          'level': f"{npc.get('minLevel', '?')}-{npc.get('maxLevel', '?')}", 'rate': rates.get(npc_id)})
        drops.sort(key=lambda d: -(d['rate'] or 0))
        objects = []
        for oid in (qi.get('objectDrops') or [])[:20]:
            ob = w.questie.objects.get(oid, {})
            objects.append({'id': oid, 'name': ob.get('name', f'Object {oid}'), 'zone': gd.zones.get(ob.get('zoneID'), '')})
        made_by = [{'spell': r.spell_id, 'name': r.name, 'profession': r.profession, 'count': r.product_count,
                    'mats': [{'item_id': m, 'name': self.name(m), 'count': c} for m, c in r.reagents],
                    'thresholds': w.skillup.thresholds.get(r.spell_id)}
                   for r in gd.recipes if r.product_id == iid]
        used_in = [{'spell': r.spell_id, 'name': r.name, 'profession': r.profession, 'product_id': r.product_id,
                    'product': self.name(r.product_id), 'count': c}
                   for r in gd.recipes for m, c in r.reagents if m == iid][:60]
        r = self.result or {'opportunities': [], 'best_use': {}}
        fished_in = []
        for o in r['opportunities']:
            if o.kind != 'fishing_spot':
                continue
            f = next((x for x in o.detail.get('fish', []) if x['item_id'] == iid), None)
            if f and f['share'] > 0:
                fished_in.append({'key': o.key, 'title': o.title, 'share': f['share'], 'classic_share': f['classic_share'],
                                  'observed_share': f['observed_share'], 'count': f['count'],
                                  'zone_skill': o.detail.get('zone_skill'), 'flags': o.flags, 'pools': f['pools']})
        fished_in.sort(key=lambda x: ('classic_unconfirmed' in x['flags'], -x['share']))     # Forever data first
        q = ah_sell(w.prices.get(iid), self.effective_settings()[0].get('sale_price_basis', 'realm'))
        v = eng.valuer(r.get('best_use') or {}).value(iid)
        value = {'value': v.value, 'channel': v.channel, 'how': v.how, 'flags': list(v.flags), 'channels': v.channels,
                 'contents': v.contents, 'contents_source': v.contents_source, 'coins': v.coins,
                 'lock_skill': v.lock_skill, 'quests': v.quests, 'openable': bool(it and it.openable)}
        return {
            'id': iid, 'name': it.name if it else self.name(iid), 'quality': it.quality if it else 1,
            'category': it.category if it else '', 'item_level': it.item_level if it else None,
            'req_level': it.req_level if it else None, 'vendor_sell': it.sell_price if it else 0,
            'bonding': it.bonding if it else 0, 'wowhead': WOWHEAD.format(iid),
            'prices': w.prices.get(iid) or {}, 'ah_sell': q.value if q else None, 'ah_sell_source': q.source if q else None,
            'ah_sell_flags': list(q.flags) if q else [],
            'history': self.history.series(iid), 'vendors': eng.vendors_for(iid),
            'vendor_price': (eng.vendor_price(iid) or (None,))[0], 'drops': drops, 'objects': objects,
            'fished_in': fished_in[:25],
            'made_by': made_by, 'used_in': used_in, 'best_use': r.get('best_use', {}).get(iid),
            'disenchant': eng.disenchant(iid), 'value': value,
            'opportunities': [self.opp_view(o) for o in r['opportunities'] if o.item_id == iid],
            'tip': self.tips.get(str(iid)),
        }

    CRAFTING = ('Alchemy', 'Blacksmithing', 'Cooking', 'Enchanting', 'Engineering', 'First Aid', 'Leatherworking', 'Poisons',
                'Tailoring')

    def _known_crafts(self) -> set:
        """Recipes the character you play knows (TSM's crafting data)."""
        active = self.settings.snapshot().get('character') or ((self.world.profile or {}).get('active') or '')
        return profile_mod.known_for(getattr(self.world, 'known_crafts', None), active)

    NICHE_KINDS = {'craft': 'craft it', 'vendor_flip': 'buy it from a vendor', 'gather': 'gather it'}
    NICHE_BAD = {'unverified_recipe', 'price_check_fails', 'event_vendor', 'black_market', 'not_worth_time'}

    def niches(self) -> dict:
        """Steady demand, low supply (niches.py): items that sell every day, are thinly listed, and you can supply."""
        s = self.effective_settings()[0]
        supply: dict[int, list] = {}
        for o in (self.result or {}).get('opportunities', []):
            if o.kind in self.NICHE_KINDS and not (self.NICHE_BAD & set(o.flags)):
                supply.setdefault(o.item_id, []).append({'kind': self.NICHE_KINDS[o.kind], 'title': o.title,
                                                         'key': o.key, 'profit_unit': o.profit_unit, 'daily': o.daily,
                                                         'roi': o.roi, 'doable': o.doable, 'needs': o.needs})
        stats = niches_mod.sold_out_stats(self.history.sold_out())
        eng = Engine(self.world, s)
        rows = niches_mod.build(self.world.prices, supply, float(s.get('market_share', 0.2)), stats, names=eng.name)
        return {'rows': rows[:60], 'scans': len(self.history.scans(10000)), 'solid_scans': niches_mod.SOLID_SCANS}

    def sniper(self) -> dict:
        """Items worth adding to TSM's Sniper, from our own snapshots (sniper.py)."""
        w, eng = self.world, Engine(self.world, self.effective_settings()[0])
        gd = w.gamedata
        vendor = {i: it.sell_price for i, it in gd.items.items()
                  if it.sell_price and 'sell_price' not in getattr(it, 'untrusted', ())} if gd else {}
        rows = sniper_mod.build(self.history.listing_rows(), w.prices, vendor, eng.name, cut=eng.cut)
        return {'rows': rows[:60], 'scans': len(self.history.scans(10000)),
                'tsm_items': ','.join(f"i:{r['item_id']}" for r in rows[:60])}

    def recipes(self, qs=None) -> dict:
        """Recipe finder (strategy item 6, recipefinder.py): every recipe you have to learn, where it comes from, its
        cheapest price, what its craft earns, and whether to get it before the next phase. Built once per recompute.
        ?profession=mine|all|<name>&learn=unknown|all&how=all|gold|drop|quest|currency&ahead=1&sort=worth|cheap|payback|skill
        &offset=&limit=."""
        qs = qs or {}
        arg = lambda k, d: (qs.get(k) or [d])[0] or d
        s = self.effective_settings()[0]
        gd = self.world.gamedata
        if not gd:
            return {'rows': [], 'total': 0, 'all': 0, 'ahead': 0, 'professions': []}
        days_of, ctx, phases = self._demand_data()
        res = self.result
        built = getattr(self, '_recipes_for', None)
        if not built or built[0] != self._demand_key or built[1] is not res:
            curated, _ = progression_mod.load(investments_mod.load_list(), gd.items)
            est = progression_mod.estimate(curated, self.world.prices, days_of, gd.items, ctx)
            nxt = next((p for p in curated if p['key'] == est['next']), None)
            next_items = {e['id']: est['next_name'] for e in (nxt or {}).get('items', [])}
            self._recipe_rows = recipefinder_mod.build(
                Engine(self.world, s), (res or {}).get('opportunities', []), phases, next_items,
                getattr(self.world, 'forever_pages', None) or {}, bool(s.get('include_unverified_recipes')))
            self._recipe_next = est['next_name']
            self._recipes_for = (self._demand_key, res)
        mine = [p for p in recipefinder_mod.CRAFTING if p in (s.get('professions') or {})]
        prof = arg('profession', 'mine' if mine else 'all')
        rows = [r for r in self._recipe_rows if r['profession'] in mine] if prof == 'mine' else self._recipe_rows
        out = recipefinder_mod.page(rows, 'all' if prof == 'mine' else prof, arg('learn', 'unknown'), arg('how', 'all'),
                                    arg('ahead', '') == '1', arg('sort', 'worth'), max(0, int(arg('offset', '0'))),
                                    min(500, max(1, int(arg('limit', '50')))))
        out.update(profession=prof, mine=mine, next_name=self._recipe_next,
                   professions=sorted({r['profession'] for r in self._recipe_rows}),
                   known_listed=sorted({r['profession'] for r in self._recipe_rows if r['known'] is not None}),
                   settings={'world_mobs': recipefinder_mod.WORLD_MOBS, 'world_chance': recipefinder_mod.WORLD_CHANCE})
        return out

    def professions(self) -> dict:
        """Profession advisor: every primary profession now and at full skill, and the cost of getting there."""
        s = self.effective_settings()[0]
        out = advisor_mod.build(Engine(self.world, s), (self.result or {}).get('opportunities', []),
                                s.get('professions') or {}, self._known_crafts())
        # each listed craft's item, so the page can link its name to Wowhead (the user, 2026-11-20)
        by = (self.result or {}).get('by_key') or {}
        for r in out.get('rows') or []:
            c = r.get('craft') or {}
            for x in (c.get('now') or []) + (c.get('full') or []) + (c.get('big_sales') or []):
                o = by.get(x.get('key'))
                if o:
                    x.update(self._item_ref(o.item_id))
        return out

    def alts(self, qs=None) -> dict:
        """Alt planner (strategy item 7, altplanner.py): which primary professions another character should take to
        add to what your characters already make, with the gold a week it adds and the cost to get there. The levelling
        paths behind the costs are worked out once per recalculation (a few seconds) and kept."""
        qs = qs or {}
        s = self.effective_settings()[0]
        try:
            hours = float((qs.get('hours') or [''])[0] or altplanner_mod.MAX_HOURS)
        except ValueError:
            hours = altplanner_mod.MAX_HOURS
        w = self.world
        with self._alts_lock:
            res = self.result or {}
            eng = Engine(w, s)
            if self._alts_for is not res:
                items = w.gamedata.items if w.gamedata else {}
                # what each gathering profession gives (Forever data); cloth, meat and elementals come from mobs
                gathered = {i: ps for i, ps in eng.gathered().items()
                            if not ((it := items.get(i)) and it.class_id == 7 and it.subclass_id in MOB_KINDS)}
                uses: dict[str, set] = {}
                for r in (w.gamedata.recipes if w.gamedata else []):
                    uses.setdefault(r.profession, set()).update(m for m, _ in r.reagents)
                self._alts_for, self._alts_lev, self._alts_gathered, self._alts_uses = res, {}, gathered, uses
            cache, gathered, uses = self._alts_lev, self._alts_gathered, self._alts_uses

            def levelling(prof, skill, gathers, caps, known):
                # only the gathering that gives one of the profession's materials can change its path
                gathers = frozenset(g for g in gathers if any(g in gathered.get(m, ()) for m in uses.get(prof, ())))
                k = (prof, skill, gathers, caps, known)
                if k not in cache:
                    e = Engine(w, {**s, 'professions': {g: 300 for g in gathers}, 'level': 60,
                                   'profession_caps': dict(caps)})
                    cache[k] = e.levelling(prof, skill, known=set(known), crafts=[], use_de=False)
                return cache[k]

            def tool_cost(iid):
                q = eng.cheapest(iid) if iid else None
                return q.value if q else None
            kc = getattr(w, 'known_crafts', None) or {}
            chars = altplanner_mod.roster((w.profile or {}).get('characters') or {}, self.character(),
                                          s.get('professions') or {})
            known = {c['name']: kc.get(c['name']) or next(
                (v for k, v in kc.items() if c['name'] and k.split(' ')[0] == c['name'].split(' ')[0]), set())
                for c in chars}
            out = altplanner_mod.build(chars, res.get('opportunities', []), hours, levelling, tool_cost, gathered, known)
        # each craft's and material's item, so the page can link their names to Wowhead
        options = out['new_alt'] + [o for c in out['characters'] for o in c.get('suggest') or []]
        parts = [x for o in options for x in o['parts']] + [x for c in out['characters'] for x in c['parts']]
        for x in parts:
            for c in x['crafts']:
                c.update(self._item_ref(c.get('item_id')))
        out['faction'] = ((w.profile or {}).get('characters') or {}).get(self.character(), {}).get('faction')
        return out

    def _warm_alts(self):
        """Work out the alt planner's levelling paths after a recalculation, so the Professions tab opens at once."""
        try:
            self.alts()
        except Exception:
            log('Alt planner:\n' + traceback.format_exc())

    def _item_ref(self, iid: int) -> dict:
        """An item's id, name and quality, for a link to its Wowhead page on the page."""
        it = self.world.gamedata.items.get(iid) if self.world.gamedata and iid else None
        return {'item_id': iid, 'name': it.name, 'quality': it.quality} if it else {}

    def levelling(self, qs) -> dict:
        """The cheapest way from one skill to another (300 by default) in a crafting profession, for the character
        you play (Engine.levelling)."""
        s = self.effective_settings()[0]
        profs = s.get('professions') or {}
        mine = [p for p in self.CRAFTING if p in profs]
        prof = (qs.get('profession') or [''])[0] or (mine[0] if mine else 'Leatherworking')
        if prof not in self.CRAFTING:
            return {'error': f'Not a crafting profession: {prof}'}
        try:
            skill = int((qs.get('skill') or [''])[0] or profs.get(prof) or 1)
        except ValueError:
            skill = int(profs.get(prof) or 1)
        skill = max(1, min(skill, 299))
        try:
            target = int((qs.get('target') or [''])[0] or 300)
        except ValueError:
            target = 300
        target = max(skill + 1, min(target, 300))
        known = self._known_crafts()         # no learning cost for recipes you know
        crafts = [o for o in (self.result or {}).get('opportunities', []) if o.kind == 'craft']
        use_de = (qs.get('de') or ['1'])[0] != '0'          # count disenchanting (Forever counts or an estimate) where you can
        out = Engine(self.world, s).levelling(prof, skill, known=known, crafts=crafts, target=target, use_de=use_de)
        out['professions'] = list(self.CRAFTING)
        out['yours'] = {p: profs[p] for p in mine}
        out['known_source'] = 'TSM crafting data' if known else 'none found (TSM records the recipes a character knows)'
        return out

    def investments(self) -> dict:
        s = self.effective_settings()[0]
        gd = self.world.gamedata
        curated = investments_mod.load_list()
        days_of, ctx, _ = self._demand_data()
        out = investments_mod.build(
            curated, gd.items if gd else {}, gd.recipes if gd else [], self.world.prices,
            lambda iid: self.history.series(iid, days=KEEP_DAYS), s.get('watchlist'), float(s.get('ah_cut', 0.05)),
            s.get('sale_price_basis', 'realm'), demand_ctx=ctx)
        out['server'] = progression_mod.build(curated, gd.items if gd else {}, self.world.prices, days_of, ctx,
                                              self._markets_by_item()) if gd else None
        return out

    def markets(self, qs=None) -> dict:
        """Biggest markets (markets.py): every item that sells, ranked by price and market size, with the app's ways
        into each. Built once per recompute; ?sort=score|gold|price&filter=all|yours|way|noway&offset=&limit=."""
        qs = qs or {}
        arg = lambda k, d: (qs.get(k) or [d])[0] or d
        res = self.result
        if getattr(self, '_markets_for', None) is not res or res is None:
            self._markets_rows, self._markets_for = self._build_markets(), res
        out = markets_mod.page(self._markets_rows, arg('sort', 'score'), arg('filter', 'all'),
                               max(0, int(arg('offset', '0'))), min(500, max(1, int(arg('limit', '100')))))
        out['share'] = self.effective_settings()[0].get('market_share', 0.2)
        return out

    def _build_markets(self) -> list[dict]:
        s = self.effective_settings()[0]
        w, gd = self.world, self.world.gamedata
        if not gd:
            return []
        eng = Engine(w, s)
        made_by: dict[int, list] = {}
        for r in gd.recipes:
            made_by.setdefault(r.product_id, []).append(r.profession)
        inside = {cid for c in box_contents(w).values() for cid in c["per_open"]}
        rows_for: dict[int, list] = {}
        for o in (self.result or {}).get('opportunities', []):
            if o.kind in markets_mod.KIND_TEXT:
                rows_for.setdefault(o.item_id, []).append(o)
                # mob farming rows supply each item they drop, object rows each item an opening gives
                for d in (o.detail.get('drops') or o.detail.get('contents') or []):
                    if d.get('item_id'):
                        rows_for.setdefault(d['item_id'], []).append(o)
        return markets_mod.build(w.prices, gd.items, made_by, eng.sold_by_vendor,
                                 (w.questie.items if w.questie else {}), inside, rows_for)

    def market(self, iid: int) -> dict:
        gd = self.world.gamedata
        return market_mod.build(iid, gd.items.get(iid) if gd else None, self.world.prices.get(iid),
                                self.history.series(iid, days=KEEP_DAYS), time.time(), demand_ctx=self._demand_data()[1])

    def _demand_data(self) -> tuple[dict, dict | None, dict]:
        """Demand trends' inputs (demand.py): every item's region sold a day and sale price by day, what all
        comparisons share (the weeks compared, the typical item's change, the market index) and each item's
        peak-and-fade phase. Read again only after a new TSM scan is saved (region sold a day changes once a day)."""
        with self._demand_lock:
            last = self.history.scans(1)
            key = (last[0]['ts'] if last else None, (self.history.seed() or {}).get('made'))
            if getattr(self, '_demand_key', 'unset') != key:
                days_of = self.history.region_days()
                ctx = demand_mod.context(days_of)
                self._demand_days, self._demand_ctx = days_of, ctx
                self._demand_phases = demand_mod.phases(days_of, ctx)
                self._demand_key, self._demand_rows_for = key, None
            return self._demand_days, self._demand_ctx, self._demand_phases

    DEMAND_KINDS = {'craft', 'vendor_flip', 'realm_dip', 'gather'}     # rows that sell their item on the AH

    def _mark_progression(self) -> list[dict]:
        """Server phase tracker (strategy item 4): alert when the server moves to another stage (the last one seen is
        kept in data/progression_state.json) or when an item the next phase used in Classic starts rising."""
        gd = self.world.gamedata
        if not gd:
            return []
        days_of, ctx, phases = self._demand_data()
        curated, _ = progression_mod.load(investments_mod.load_list(), gd.items)
        est = progression_mod.estimate(curated, self.world.prices, days_of, gd.items, ctx)
        nxt = next((p for p in curated if p['key'] == est['next']), None)
        events = progression_mod.events(progression_mod.load_state().get('stage'), est,
                                        {e['id'] for e in (nxt or {}).get('items', [])}, self._phases_prev, phases,
                                        self.name, int(time.time()))
        progression_mod.save_state(est['stage'])
        return events

    def _markets_by_item(self) -> dict:
        """Biggest markets' rows by item (how each is obtained, the app's way in), built once per recompute."""
        res = self.result
        if getattr(self, '_markets_for', None) is not res or res is None:
            self._markets_rows, self._markets_for = self._build_markets(), res
        return {r['item_id']: r for r in self._markets_rows}

    def _mark_demand(self, result: dict, settings: dict, shown: set) -> list[dict]:
        """Peak and fade (strategy item 5): flag every craft, flip and material row whose item is rising, at its
        peak, turning down or faded, and alert when an item you watch, hold or see in Top picks or the plan turns down."""
        _, _, phases = self._demand_data()
        for o in result['opportunities']:
            ph = phases.get(o.item_id) if o.kind in self.DEMAND_KINDS else None
            if ph:
                o.flags = list(o.flags) + [demand_mod.FLAGS[ph['phase']]]
        by = result['by_key']
        seen = {by[k].item_id for k in shown if k in by}
        held = {i for counts in (self.world.inventory or {}).values() for i in counts}
        watch = {int(x) for x in settings.get('watchlist') or []}
        events = demand_mod.turn_events(self._phases_prev, phases, watch, held, seen, self.name, int(time.time()))
        self._phases_prev = {i: p['phase'] for i, p in phases.items()}
        return events

    def demand(self, qs=None) -> dict:
        """Demand trends (strategy item 9): items selling more, or less, than 2-4 weeks ago against the typical item.
        Also peak and fade (strategy item 5): ?dir=peak lists items past their peak.
        ?dir=up|down|peak&filter=all|yours|way&offset=&limit=."""
        qs = qs or {}
        arg = lambda k, d: (qs.get(k) or [d])[0] or d
        days_of, ctx, _ = self._demand_data()
        res = self.result
        built = getattr(self, '_demand_rows_for', None)
        if not built or built[0] != self._demand_key or built[1] is not res:
            if getattr(self, '_markets_for', None) is not res or res is None:
                self._markets_rows, self._markets_for = self._build_markets(), res
            gd = self.world.gamedata
            self._demand_rows = demand_mod.build(days_of, ctx, gd.items if gd else {},
                                                 {r['item_id']: r for r in self._markets_rows})
            self._demand_rows_for = (self._demand_key, res)
        out = demand_mod.page(self._demand_rows, arg('dir', 'up'), arg('filter', 'all'),
                              max(0, int(arg('offset', '0'))), min(500, max(1, int(arg('limit', '25')))))
        out['settings'] = {'rise': demand_mod.RISE, 'min_sold': demand_mod.MIN_SOLD, 'min_days': demand_mod.MIN_DAYS,
                           'price_move': demand_mod.PRICE_MOVE, 'peak_min': demand_mod.PEAK_MIN,
                           'peak_days': demand_mod.PEAK_DAYS, 'near_peak': demand_mod.NEAR_PEAK,
                           'faded': demand_mod.FADED, 'still_rising': demand_mod.STILL_RISING,
                           'turn_days': demand_mod.TURN_DAYS}
        out['context'] = {k: v for k, v in (ctx or {}).items() if k not in ('ends', 'index')} if ctx else None
        return out

    def purse(self) -> dict:
        """Your gold now, plus what your bags, bank, mail and current auctions are worth at today's prices."""
        w = self.world
        s = self.effective_settings()[0]
        eng = Engine(w, s)
        valuer = eng.valuer((self.result or {}).get('best_use') or {})
        now = time.time()
        syn = getattr(w, 'syndicator', {}) or {}
        prof = w.profile or {}
        active = s.get('character') or prof.get('active') or ''
        key = next((k for k, c in syn.items() if c['name'] == active.split('-')[0]), None)

        def worth(counts: dict[int, int]) -> int:
            # a stack of something worth more crafted: crafted worth only for what the recipe can use a day
            return sum(valuer.worth_for(i, n) for i, n in counts.items() if i in w.gamedata.items)

        def listed(auctions) -> tuple[int, int, int]:
            value = n = expired = 0
            for a in auctions:
                if a['expires'] and a['expires'] < now:
                    expired += 1            # expired: back in the mailbox, which Syndicator records as mail
                    continue
                q = ah_sell(w.prices.get(a['item']), s.get('sale_price_basis', 'realm'))
                value += proceeds(q, eng.cut) * a['count'] or valuer.worth_for(a['item'], a['count'])
                n += 1
            return value, n, expired

        def one(k):
            c = syn.get(k) or {}
            money = c.get('money', 0)
            # Syndicator's own figure (the addon's could be 0 after a logout: see World._merge_money)
            bags = worth(w.inventory.get(k, {}))
            mail = worth(c.get('mail') or {})
            ah, n, expired = listed(c.get('auctions') or [])
            return {'money': money, 'bags_bank': bags, 'mail': mail, 'auctions': ah, 'auction_count': n,
                    'expired_auctions': expired, 'total': money + bags + mail + ah}

        me = one(key) if key else None
        faction = (syn.get(key) or {}).get('faction') if key else None
        others = [k for k, c in syn.items() if not faction or c.get('faction') == faction]
        everyone = [one(k) for k in others]
        return {'character': active or None, 'found': bool(key), 'me': me,
                'all': {'characters': len(everyone), 'money': sum(x['money'] for x in everyone),
                        'total': sum(x['total'] for x in everyone)},
                'note': 'Bags, bank and mail at their best value today; auctions at what they would sell for now '
                        '(your listing prices are not recorded by Syndicator). Updates on /reload or logout.'}

    def inventory(self) -> list[dict]:
        w = self.world
        r = self.result or {'best_use': {}}
        eng = Engine(w, self.effective_settings()[0])
        valuer = eng.valuer(r.get('best_use') or {})
        phases = self._demand_data()[2]
        out = []
        for char, counts in w.inventory.items():
            rows, total = [], 0
            for iid, n in counts.items():
                it = w.gamedata.items.get(iid)
                if not it:
                    continue
                v = valuer.value(iid)
                _, _, q = eng.sell_value(iid)
                action = v.how[:1].upper() + v.how[1:]
                if v.channel == 'open' and v.contents:
                    action += ': ' + ', '.join(c['name'] for c in v.contents[:3]) + (', and more' if len(v.contents) > 3 else '')
                if v.disenchant and 'disenchant_more' in v.flags:
                    d = v.disenchant
                    action += (f"; or disenchant it: about {fmt_money(d['value'])} each ("
                               + (f"Wowhead Forever, disenchanted {d['times']:,} times" if d.get('forever')
                                  else 'TSM estimate' if d.get('source_kind') == 'tsm' else 'Classic table, estimate')
                               + ('' if d['can'] else f", needs Enchanting {d['skill']}") + ')')
                if v.coins:
                    action += f'; coins inside not counted (WoW Classic: {fmt_money(v.coins[0])}-{fmt_money(v.coins[1])})'
                if v.quests and not v.value:
                    action = 'Quest item, worth nothing sold: ' + '; '.join(quest_text(x) for x in v.quests[:2])
                worth = valuer.worth_for(iid, n)      # a capped craft: crafted worth only for what a day takes
                total += worth
                rows.append({'item_id': iid, 'name': it.name, 'quality': it.quality, 'count': n, 'action': action,
                             'unit_value': int(worth / n) if n else v.value, 'total': worth,
                             'flags': list(q.flags if q and v.channel == 'AH' else ()) + list(v.flags)
                             + ([demand_mod.FLAGS[phases[iid]['phase']]] if iid in phases else [])})
            rows.sort(key=lambda x: -x['total'])
            out.append({'character': char, 'total': total, 'items': rows})
        return out

    def tsm_export(self, keys: list[str]) -> str:
        by = (self.result or {}).get('by_key', {})
        ids = []
        for k in keys:
            o = by.get(k)
            if not o:
                continue
            if o.kind == 'craft':
                ids.extend(m['item_id'] for m in o.detail.get('mats', []) if m['source'] != 'vendor')
            ids.append(o.item_id)
        seen, out = set(), []
        for i in ids:
            if i and i not in seen:
                seen.add(i)
                out.append(f'i:{i}')
        return ','.join(out)

    # ---------- push ----------
    def broadcast(self, event: str, data: dict):
        msg = f'event: {event}\ndata: {json.dumps(data, default=str)}\n\n'
        for q in list(self.listeners):
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass

    def update_settings(self, changes: dict) -> dict:
        allowed = {'auto_detect', 'character', 'gold_scope', 'realm', 'faction', 'gold', 'level', 'professions', 'preferred', 'switch_bonus', 'ah_cut',
                   'market_share', 'min_sold_per_day', 'levelling_ah_days', 'show_other_professions', 'include_unverified_recipes',
                   'farm_rates', 'watchlist', 'alerts', 'stale_hours', 'casts_per_hour', 'fishing_skill_bonus', 'kills_per_hour', 'farm_target_gold', 'time_value_gold', 'herb_nodes_per_hour', 'ore_nodes_per_hour', 'objects_per_hour',
                   'own_logs_for_rates', 'fishing_pools', 'sale_price_basis', 'data_key', 'auto_update', 'motion',
                   'busy_farms', 'everloot_key', 'everloot_auto', 'ah_listing_hours', 'learn_payback_days'}
        clean = {k: v for k, v in changes.items() if k in allowed}
        if clean.get('motion', 'system') not in MOTION_CHOICES:
            clean.pop('motion')
        new = self.settings.update(clean)
        if 'data_key' in clean:             # a new key: unlock the shared Wowhead data now
            with self.world.lock:
                self.world._load_checks()
        if 'realm' in clean:
            with self.world.lock:
                self.world._load_tsm()
                self.world.refresh_freshness()
        if set(clean) - PAGE_ONLY_SETTINGS:     # the page's own settings change nothing the engine works out
            self._settings_dirty.set()
        return new


def quest_text(x: dict) -> str:
    """One quest an item is for, in a line: what it asks, what it pays (WoW Classic rewards, once)."""
    pays = [fmt_money(x['money'])] if x['money'] else []
    if x['max_level_money']:
        pays.append(f"{fmt_money(x['max_level_money'])} more at level 60")
    pays += [f"{i['count']}x {i['name']}" if i['count'] > 1 else i['name'] for i in x['items']]
    if x['choice']:
        pays.append('one of ' + ', '.join(i['name'] for i in x['choice']))
    asks = 'starts it' if x['starts'] and not x['needs'] else f"needs {x['needs']}"
    return (f"{x['name']} ({asks}) pays {', '.join(pays) or 'no gold or items'}"
            f"{', can be repeated' if x['repeatable'] else ', once'} (WoW Classic rewards)")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'WoWForeverMoney/0.1'

        def log_message(self, fmt, *args):
            pass

        def _json(self, obj, status=200):
            body = json.dumps(obj, default=str).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _static(self, rel: str):
            path = (WEB / rel).resolve()
            if WEB.resolve() not in path.parents and path != WEB.resolve() or not path.is_file():
                self.send_error(404)
                return
            ctype = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css',
                     '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2', '.txt': 'text/plain'}.get(path.suffix, 'application/octet-stream')
            body = path.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', ctype + ('; charset=utf-8' if ctype.startswith('text') else ''))
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            qs = parse_qs(url.query)
            try:
                if url.path in ('/', '/index.html'):
                    return self._static('index.html')
                if url.path.startswith('/static/'):
                    return self._static(url.path[len('/static/'):])
                if url.path == '/api/state':
                    return self._json(app.state())
                if url.path == '/api/opps':
                    return self._json(app.opps(qs))
                if url.path == '/api/search':
                    return self._json(app.search(qs.get('q', [''])[0], min(60, int(qs.get('limit', ['60'])[0]))))
                if url.path == '/api/item':
                    return self._json(app.item(int(qs.get('id', ['0'])[0])))
                if url.path == '/api/purse':
                    return self._json(app.purse())
                if url.path == '/api/market':
                    return self._json(app.market(int(qs.get('id', ['0'])[0])))
                if url.path == '/api/markets':
                    return self._json(app.markets(qs))
                if url.path == '/api/demand':
                    return self._json(app.demand(qs))
                if url.path == '/api/niches':
                    return self._json(app.niches())
                if url.path == '/api/sniper':
                    return self._json(app.sniper())
                if url.path == '/api/professions':
                    return self._json(app.professions())
                if url.path == '/api/levelling':
                    return self._json(app.levelling(qs))
                if url.path == '/api/recipes':
                    return self._json(app.recipes(qs))
                if url.path == '/api/alts':
                    return self._json(app.alts(qs))
                if url.path == '/api/investments':
                    return self._json(app.investments())
                if url.path == '/api/inventory':
                    return self._json(app.inventory())
                if url.path == '/api/events':
                    return self._json([{**e, 'item_name': app._item_ref(e.get('item_id')).get('name', ''),
                                        'quality': app._item_ref(e.get('item_id')).get('quality', 1)}
                                       if e.get('item_id') else e for e in app.events.recent(200)])
                if url.path == '/api/audit':
                    return self._json(app.audit)
                if url.path == '/api/scans':
                    return self._json(app.history.scans())
                if url.path == '/api/export':
                    keys = [k for k in qs.get('keys', [''])[0].split('|') if k]
                    return self._json({'tsm': app.tsm_export(keys)})
                if url.path == '/api/stream':
                    return self._stream()
                if url.path == '/api/characters':
                    return self._json(app.world.profile)
                self.send_error(404)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                log('Request error:\n' + traceback.format_exc())
                self._json({'error': str(e)}, 500)

        def _trusted(self) -> bool:
            """Only this page may change settings: reject other websites (Origin) and DNS-rebinding (Host)."""
            host = (self.headers.get('Host') or '').split(':')[0]
            origin = self.headers.get('Origin')
            ctype = self.headers.get('Content-Type') or ''
            if host not in ('127.0.0.1', 'localhost'):
                return False
            if origin and urlparse(origin).hostname not in ('127.0.0.1', 'localhost'):
                return False
            return ctype.startswith('application/json')

        def do_POST(self):
            url = urlparse(self.path)
            if not self._trusted():
                return self._json({'error': 'forbidden'}, 403)
            length = int(self.headers.get('Content-Length') or 0)
            try:
                body = json.loads(self.rfile.read(length) or b'{}')
                if url.path == '/api/settings':
                    return self._json(app.update_settings(body))
                if url.path == '/api/done':
                    return self._json(app.mark_done(body))
                if url.path == '/api/refresh':
                    app._force.set()
                    app._settings_dirty.set()   # wakes the watcher immediately
                    return self._json({'ok': True})
                self.send_error(404)
            except Exception as e:
                log('Request error:\n' + traceback.format_exc())
                self._json({'error': str(e)}, 500)

        def _stream(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            q: queue.Queue = queue.Queue(maxsize=50)
            app.listeners.append(q)
            try:
                self.wfile.write(b'event: hello\ndata: {}\n\n')
                self.wfile.flush()
                while True:
                    try:
                        msg = q.get(timeout=25)
                    except queue.Empty:
                        msg = ': keepalive\n\n'
                    self.wfile.write(msg.encode('utf-8'))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                if q in app.listeners:
                    app.listeners.remove(q)

    return Handler


_INSTANCE_LOCK_PORT = 47651
_instance_socket = None


def _single_instance() -> bool:
    """Hold a local socket as a mutex so two copies never run (two copies would each poll and fetch)."""
    global _instance_socket
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(('127.0.0.1', _INSTANCE_LOCK_PORT))
    except OSError:
        s.close()
        return False
    _instance_socket = s
    return True


PID_FILE = DATA / 'app.pid'


def _python_pids_on_port(port: int) -> set[int]:
    """PIDs of python processes listening on the app's port (Windows netstat + tasklist; nothing else is touched)."""
    import subprocess
    pids = set()
    try:
        out = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True, timeout=10).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f':{port}') and parts[3] == 'LISTENING':
                pids.add(int(parts[4]))
    except (OSError, ValueError, subprocess.SubprocessError):
        return set()
    return {p for p in pids if _is_python(p)}


def _is_python(pid: int) -> bool:
    """Is this PID a python process? tasklist can't see some processes (e.g. ones started by another app's
    session), so PowerShell's process list is asked too."""
    import subprocess
    for cmd in (['tasklist', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH'],
                ['powershell', '-NoProfile', '-Command', f'(Get-Process -Id {pid} -ErrorAction SilentlyContinue).ProcessName']):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        if 'python' in out.lower():
            return True
    return False


def _take_over(port: int) -> bool:
    """Stop any earlier copy (even one you can't see, e.g. a hidden window), then take the single-instance lock."""
    import os
    import signal
    targets = set()
    try:
        old = int(PID_FILE.read_text().strip())
        if old != os.getpid() and _is_python(old):
            targets.add(old)
    except (OSError, ValueError):
        pass
    targets |= _python_pids_on_port(port)
    targets.discard(os.getpid())
    for pid in targets:
        try:
            os.kill(pid, signal.SIGTERM)          # on Windows this terminates the process
            log(f'Stopped an earlier copy of the app (process {pid}).')
        except OSError:
            pass
    for _ in range(50):                            # wait up to 5 s for the old copy to let go of the lock
        if _single_instance():
            return True
        time.sleep(0.1)
    return False


def main(port: int = 8765, open_browser: bool = True):
    import os
    if not _single_instance() and not _take_over(port):
        log('Another copy of WoW Forever Money is running and could not be stopped. Close it (or restart Windows) '
            'and start again.')
        return
    try:
        PID_FILE.parent.mkdir(parents=True, exist_ok=True)
        PID_FILE.write_text(str(os.getpid()))
    except OSError:
        pass
    app = App()
    app.start()
    server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(app))
    server.daemon_threads = True
    url = f'http://127.0.0.1:{port}/'
    log(f'WoW Forever Money is running at {url}  (Ctrl+C to stop)')
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log('Stopped.')
