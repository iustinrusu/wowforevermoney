"""The farm meter (addon Meter.lua) run under Lua 5.1, WoW's Lua, with stand-ins for the game (addon_harness.lua).

Needs the lupa package (pip install lupa); skipped without it. Numbers worked out by hand in the comments.
"""
import unittest
from pathlib import Path

try:
    import lupa.lua51 as lua51
except ImportError:                       # optional: only for checking the addon
    lua51 = None

ROOT = Path(__file__).resolve().parent.parent
ADDON = ROOT / 'addon' / 'ForeverMoneyBridge'


def load_addon(*files):
    """A Lua 5.1 runtime with the harness, then the addon files in .toc order, each given the addon's name and one
    shared table, as WoW does."""
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute((ROOT / 'tests' / 'addon_harness.lua').read_text(encoding='utf-8'))
    run = lua.eval('function(src, name, ns) local f = assert(loadstring(src, name)); f("ForeverMoneyBridge", ns) end')
    ns = lua.table()
    lua.globals().ADDON_NS, lua.globals().RUN_FILE = ns, run        # for a /reload (MeterTests.reload)
    for name in files:
        run((ADDON / name).read_text(encoding='utf-8'), name, ns)
    return lua


@unittest.skipUnless(lua51, 'lupa is not installed (pip install lupa)')
class MeterTests(unittest.TestCase):
    def setUp(self):
        self.lua = load_addon('ForeverMoneyBridge.lua', 'Meter.lua')
        self.g = self.lua.globals()
        self.slash = self.g.SlashCmdList.FOREVERMONEYBRIDGE
        self.events = self.g.frames[2]      # frames[1] is the loot log's
        self.g.frames[1].scripts['OnEvent'](self.g.frames[1], 'ADDON_LOADED', 'ForeverMoneyBridge')   # the log can be saved

    def fire(self, *args):
        self.events.scripts['OnEvent'](self.events, *args)

    def loot(self, iid, name, n=1):
        self.fire('CHAT_MSG_LOOT', f'You receive loot: |cffffffff|Hitem:{iid}::::::::|h[{name}]|h|r'
                                   + (f'x{n}.' if n > 1 else '.'))

    def refresh(self):
        win = self.g.ForeverMoneyBridgeMeter
        win.scripts['OnUpdate'](win, 1.5)
        return win

    def test_every_addon_file_compiles_in_lua_51(self):
        check = self.lua.eval('function(s, n) local f, e = loadstring(s, n); return f ~= nil, e end')
        for f in ADDON.glob('*.lua'):
            ok, err = check(f.read_text(encoding='utf-8'), f.name)
            self.assertTrue(ok, err)

    def test_prices_from_tsm_in_game_or_the_vendor(self):
        self.slash('start')
        self.fire('LOOT_READY')
        self.loot(8150, 'Deeprock Salt', 3)    # TSM 313 - 5% = 297 (vendor 250): 3 x 297 = 891
        self.loot(8171, 'Rugged Hide')         # TSM 520 - 5% = 494 < vendor 500: 500
        self.loot(999, 'Soulbound Thing')      # TSM has none: vendor 77
        self.loot(7973, 'Big-mouth Clam')      # tooltip "<Right Click to Open>": 0 until opened
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf14s|r |cffeda55f68c|r')        # 891 + 500 + 77 = 1,468
        self.assertIn('1 container not opened yet', win.remind.text)
        self.assertIn('TSM in game', win.note.text)
        self.assertIn('2 at vendor price', win.note.text)
        self.g.TSM_API = None                  # without TSM: vendor prices only
        self.slash('stop')
        self.slash('start')
        self.loot(8150, 'Deeprock Salt', 3)
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf7s|r |cffeda55f50c|r')         # 3 x 250
        self.assertIn('TSM is not loaded', win.note.text)

    def test_xp_total_an_hour_and_the_next_level(self):
        g = self.g
        self.slash('start')                                            # 1,000 of 50,000 at level 40
        g.XP = 5000; self.fire('PLAYER_XP_UPDATE', 'player')           # +4,000
        g.XP = 49000; self.fire('PLAYER_XP_UPDATE', 'player')          # +44,000
        g.LEVEL, g.XPMAX, g.XP = 41, 60000, 2500                       # level up: 1,000 to finish 40, 2,500 into 41
        self.fire('PLAYER_LEVEL_UP', 41); self.fire('PLAYER_XP_UPDATE', 'player')
        self.slash('pause'); g.XP = 7500; self.fire('PLAYER_XP_UPDATE', 'player'); self.slash('resume')   # not counted
        g.XP = 8500; self.fire('PLAYER_XP_UPDATE', 'player')           # +1,000
        g.NOW = 1000 + 1800                                            # half an hour
        win = self.refresh()
        self.assertTrue(win.kv[4].text.startswith('52,500'))           # 4,000 + 44,000 + 3,500 + 1,000
        self.assertIn('105,000 an hour', win.kv[4].text)
        self.assertEqual(win.kv[5].text, 'about 29 min at this pace')  # 51,500 left at 105,000 an hour = 29.4 min
        self.slash('stop')
        s = g.ForeverMoneyBridgeDB.meter.sessions[1]
        self.assertEqual((s.xp, s.xpPerHour, s.level), (52500, 105000, 41))

    def test_max_level_shows_no_xp(self):
        self.g.LEVEL = 60
        self.slash('start')
        self.assertIn('max level', self.refresh().kv[4].text)

    def test_auto_uses_the_apps_prices_while_fresh(self):
        # the default: the app's values while under 12 hours old, else TSM in game (decided at /gea start)
        self.g.ForeverMoneyBridge_Prices = self.lua.eval('{made = 1795000000 - 7200, items = {[8150] = 5000}, containers = {}}')
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf50s|r')              # the app's 5,000
        self.assertIn("the app's, from 2.0 h ago", win.note.text)
        self.slash('stop')
        self.g.ForeverMoneyBridge_Prices = self.lua.eval('{made = 1795000000 - 13 * 3600, items = {[8150] = 5000}, containers = {}}')
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf2s|r |cffeda55f97c|r')   # 13 h old: TSM, 313 - 5% = 297
        self.assertIn("the app's are 13 h old", win.note.text)
        self.slash('stop')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.sessions[1].prices, 'tsm')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.sessions[2].prices, 'app')

    def test_fold_to_one_line_and_back(self):
        g = self.g
        self.slash('start')
        win = g.ForeverMoneyBridgeMeter
        self.assertEqual((win.fold.text, win.title.text), ('–', 'Gold Ever After'))
        self.assertEqual(win.title.width, 320 - 164)                      # stops short of Pause, Stop and "–"
        self.loot(8150, 'Deeprock Salt', 40)                               # 40 x 297 = 11,880 = 1g 18s 80c
        g.NOW = 1000 + 1800                                                # half an hour: 23,760 an hour
        win.left, win.top = 812.5, 640.25                                  # where the window is now
        self.slash('min')
        self.assertTrue(g.ForeverMoneyBridgeDB.meter.collapsed)
        self.assertEqual((win.h, win.bounds[2], win.bounds[4]), (34, 34, 34))   # the title bar only
        self.assertEqual([p.shown for p in (win.body, win.pause, win.stop)], [False] * 3)
        self.assertEqual((win.fold.text, win.title.width), ('+', 320 - 46))
        sep = ' |cff777777·|r '
        self.assertEqual(win.title.text, '|cffffd7001g|r |cffc7c7cf18s|r' + sep + '|cffaaaaaa2g 37s an hour|r' + sep
                         + '|cffaaaaaa30 min|r')                           # no copper once there is gold
        # anchored at its top left corner, where it was: folding doesn't move the title bar
        self.assertEqual([win.point[i] for i in (1, 3, 4, 5)], ['TOPLEFT', 'BOTTOMLEFT', 812.5, 640.25])
        pos = g.ForeverMoneyBridgeDB.meter.pos
        self.assertEqual([pos[i] for i in (1, 2, 3, 4)], ['TOPLEFT', 812.5, 640.25, 'BOTTOMLEFT'])
        # folded, it keeps counting; paused shows on the line
        self.loot(8171, 'Rugged Hide')                                     # +500: 12,380 = 1g 23s 80c
        self.slash('pause')
        self.assertEqual(self.refresh().title.text, '|cffffd7001g|r |cffc7c7cf23s|r' + sep
                         + '|cffaaaaaa2g 47s an hour|r' + sep + '|cffaaaaaa30 min, paused|r')   # 24,760 an hour
        self.slash('resume')
        self.slash('min')                                                  # open again, as it was
        self.assertFalse(g.ForeverMoneyBridgeDB.meter.collapsed)
        self.assertEqual((win.h, win.bounds[2], win.bounds[4]), (340, 290, 600))
        self.assertEqual([p.shown for p in (win.body, win.pause, win.stop)], [True] * 3)
        self.assertEqual((win.fold.text, win.title.text), ('–', 'Gold Ever After'))
        self.assertEqual(win.kv[2].text, '|cffffd7001g|r |cffc7c7cf23s|r |cffeda55f80c|r')
        self.slash('pause')
        self.assertEqual(self.refresh().kv[1].text, '30:00  |cffffd100paused|r')
        # remembered: the next session opens the way the last one was left
        self.slash('min')
        self.slash('stop')
        self.slash('start')
        self.assertEqual((win.h, win.body.shown, win.fold.text), (34, False, '+'))
        self.assertEqual(self.refresh().title.text, '|cffeda55f0c|r' + sep + '|cffaaaaaa0 s|r')

    def test_opens_folded_at_the_saved_corner(self):
        g = self.g
        g.ForeverMoneyBridgeDB = self.lua.eval(
            '{meter = {collapsed = true, w = 300, h = 400, pos = {"TOPLEFT", 120, 900, "BOTTOMLEFT"}}}')
        self.slash('start')
        win = g.ForeverMoneyBridgeMeter
        self.assertEqual((win.w, win.h, win.left, win.top, win.body.shown), (300, 34, 120, 900, False))
        self.slash('min')
        self.assertEqual((win.h, g.ForeverMoneyBridgeDB.meter.h), (400, 400))   # the open height is kept

    def test_old_saved_position_moves_to_the_top_left_corner(self):
        # before 1.6.3 the position was whatever WoW anchored the moved window at, e.g. its bottom right corner
        g = self.g
        g.ForeverMoneyBridgeDB = self.lua.eval('{meter = {pos = {"BOTTOMRIGHT", -238, 121}}}')
        self.slash('start')
        win = g.ForeverMoneyBridgeMeter
        first = win.points[1]
        self.assertEqual([first[i] for i in (1, 3, 4, 5)], ['BOTTOMRIGHT', 'BOTTOMRIGHT', -238, 121])
        pos = g.ForeverMoneyBridgeDB.meter.pos
        self.assertEqual([pos[i] for i in (1, 2, 3, 4)], ['TOPLEFT', 500, 700, 'BOTTOMLEFT'])

    def test_hide_and_show_keep_counting(self):
        g = self.g
        self.slash('start')
        win = g.ForeverMoneyBridgeMeter
        self.slash('hide')
        self.assertFalse(win.shown)
        self.loot(8150, 'Deeprock Salt', 3)                                # 3 x 297 = 891, counted while hidden
        self.slash('show')
        self.assertTrue(win.shown)
        self.assertEqual(win.kv[2].text, '|cffc7c7cf8s|r |cffeda55f91c|r')
        self.slash('stop')
        self.slash('show')
        self.assertIn('not running', g.printed[len(g.printed)])
        self.assertFalse(win.shown)

    def test_min_before_start_and_the_help(self):
        g = self.g
        self.slash('min')
        self.assertTrue(g.ForeverMoneyBridgeDB.meter.collapsed)
        self.assertIn('opens folded to one line from now on', g.printed[len(g.printed)])
        self.slash('')
        self.assertIn('/gea min (fold the window to one line and back), /gea hide, /gea show', g.printed[len(g.printed)])

    def test_debug_and_the_help_say_which_version_runs(self):
        toc = (ADDON / 'ForeverMoneyBridge.toc').read_text(encoding='utf-8')
        version = toc.split('## Version:')[1].split()[0]
        self.slash('debug')
        self.assertIn(f'Gold Ever After|r {version} debug on', self.g.printed[len(self.g.printed)])
        self.slash('')
        self.assertIn(f'Gold Ever After|r {version}: /gea start', self.g.printed[len(self.g.printed)])

    def test_price_source_can_be_the_app(self):
        self.g.ForeverMoneyBridge_Prices = self.lua.eval('{made = 1795000000 - 7200, items = {[8150] = 5000}, containers = {}}')
        self.slash('prices app')
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')
        self.loot(8171, 'Rugged Hide')         # not in the app's table: TSM / vendor, 500
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf55s|r')              # 5,000 + 500
        self.assertIn("the app's, from 2.0 h ago", win.note.text)
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.prices, 'app')


    # --- containers opened from your bags (1.6.4: the right-click hook stopped firing with the 25 Nov 2026 patch) ---
    def said(self, text):
        return any(text in line for line in self.g.printed.values())

    def pick_junkbox(self):
        """Pick Pocket a mob, which gives a Heavy Junkbox: it counts nothing until opened."""
        self.fire('UNIT_SPELLCAST_SUCCEEDED', 'player', None, 921)
        self.fire('LOOT_READY')
        self.loot(16885, 'Heavy Junkbox')
        self.fire('LOOT_CLOSED')
        self.g.BAGS[0][3] = self.lua.eval('{id = 16885, guid = "Item-0-0-00000ABC"}')

    def open_junkbox(self, sources, locked=True, has_loot=True, wait=6):
        """Lockpicked, then right-clicked: the box is locked while its window is open. No UseContainerItem call."""
        box = self.g.BAGS[0][3]
        box.locked, box.hasLoot = locked, has_loot
        self.g.LOOT_SOURCES = self.lua.eval('{%s}' % ', '.join(f'[{i + 1}] = "{v}"' for i, v in enumerate(sources) if v))
        self.g.LOOT_SLOTS = self.lua.eval('{{nil, 0}, {"|Hitem:8150::|h", 2}}')     # slot 1: the coins
        self.g.NOW += wait
        self.fire('LOOT_READY')
        self.loot(8150, 'Deeprock Salt', 2)                                          # 2 x 297 = 594
        self.fire('LOOT_CLOSED')

    def test_a_junkbox_opened_is_found_by_the_loot_windows_own_source(self):
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox()
        self.assertIn('1 container not opened yet', self.refresh().remind.text)
        self.open_junkbox([None, 'Item-0-0-00000ABC'])        # no source on the coins slot, the box's GUID on slot 2
        win = self.refresh()
        self.assertEqual(win.remind.text, '')
        self.assertTrue(self.said('loot window: containers from item 16885 (found by source)'))
        self.assertEqual(win.kv[2].text, '|cffc7c7cf5s|r |cffeda55f94c|r')        # the salt inside counts
        self.slash('stop')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.sessions[1]['items'][8150], 2)

    def test_the_box_is_found_by_the_lock_when_the_window_gives_no_source(self):
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox()
        self.open_junkbox([])                                  # no source on any slot
        self.assertEqual(self.refresh().remind.text, '')
        self.assertTrue(self.said('loot window: containers from item 16885 (found by locked)'))

    def test_no_source_and_nothing_openable_locked_is_mob_loot(self):
        # an item you are moving is locked too: without a source, only an openable item counts as the box
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox()
        self.open_junkbox([], has_loot=False)
        self.assertIn('1 container not opened yet', self.refresh().remind.text)
        self.assertTrue(self.said('loot window: mobs'))

    def test_the_old_bag_hook_still_counts_when_it_fires(self):
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox()
        self.g.HOOKS.UseContainerItem(0, 3)                   # right-clicked, and the hook fired
        self.open_junkbox(['Item-0-0-00000FFF'], locked=False, wait=1)   # a GUID no bag slot has: the hook names it
        self.assertEqual(self.refresh().remind.text, '')
        self.assertTrue(self.said('loot window: containers from item 16885 (found by used)'))

    def test_a_hook_older_than_3_seconds_is_not_the_box(self):
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox()
        self.g.HOOKS.UseContainerItem(0, 3)
        self.open_junkbox(['Item-0-0-00000FFF'], locked=False, wait=4)
        self.assertIn('1 container not opened yet', self.refresh().remind.text)
        self.assertTrue(self.said('loot window: containers (which box: not found)'))

    def test_a_box_that_left_your_bags_leaves_the_reminder(self):
        # opened in a way none of the above could tell: once it's gone from your bags it's not "not opened yet"
        self.slash('start')
        self.pick_junkbox()
        self.g.BAGS[0][3] = None
        self.fire('BAG_UPDATE_DELAYED')                        # within 2 s of looting it: the bag may not hold it yet
        self.assertIn('1 container not opened yet', self.refresh().remind.text)
        self.g.NOW += 3
        self.fire('BAG_UPDATE_DELAYED')
        self.assertEqual(self.refresh().remind.text, '')


    # --- a running session through a /reload or logout (1.6.5) ---
    def reload(self, away=20):
        """/reload or log out and in: PLAYER_LOGOUT, Meter.lua runs again (its memory gone, the saved file kept),
        PLAYER_LOGIN. `away` seconds pass in between."""
        self.fire('PLAYER_LOGOUT')
        self.g.NOW += away
        self.g.WALL += away
        self.g.RUN_FILE((ADDON / 'Meter.lua').read_text(encoding='utf-8'), 'Meter.lua', self.g.ADDON_NS)
        self.events = self.g.frames[len(self.g.frames)]
        self.slash = self.g.SlashCmdList.FOREVERMONEYBRIDGE
        self.fire('PLAYER_LOGIN')

    def test_a_session_carries_on_after_a_reload(self):
        self.slash('start')
        self.loot(8150, 'Deeprock Salt', 3)                # 3 x 297 = 891
        self.g.NOW += 600
        self.reload()
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.meter.running['Player-0-00000001'])   # taken back out
        win = self.refresh()
        self.assertTrue(win.shown)
        self.assertEqual(win.kv[1].text, '10:00')           # the 20 s of the reload don't count
        self.assertEqual(win.kv[2].text, '|cffc7c7cf8s|r |cffeda55f91c|r')
        self.assertIn('carried on with your session (10 min so far)', self.g.printed[len(self.g.printed)])
        self.loot(8150, 'Deeprock Salt', 2)                # + 2 x 297 = 1,485 in all
        self.g.NOW += 600
        self.slash('stop')
        s = self.g.ForeverMoneyBridgeDB.meter.sessions[1]
        self.assertEqual((s.minutes, s['items'][8150], s.value), (20, 5, 1485))
        self.assertEqual(len(self.g.ForeverMoneyBridgeDB.meter.sessions), 1)

    def test_a_pause_stays_a_pause_and_a_hidden_window_hidden(self):
        self.slash('start')
        self.g.NOW += 300
        self.slash('pause')
        self.slash('hide')
        self.g.NOW += 1000                                  # paused: not counted
        self.reload()
        win = self.refresh()
        self.assertFalse(win.shown)
        self.assertEqual(win.kv[1].text, '5:00  |cffffd100paused|r')
        self.assertEqual(win.pause.text, 'Resume')
        self.slash('resume')
        self.g.NOW += 60
        self.assertEqual(self.refresh().kv[1].text, '6:00')

    def test_after_more_than_30_minutes_it_is_saved_as_it_stood(self):
        self.slash('start')
        self.loot(8150, 'Deeprock Salt', 3)
        self.g.NOW += 600
        self.reload(away=31 * 60)
        self.assertIn('you logged out 31 min ago with a session running, so it ends there', ''.join(
            self.g.printed.values()))
        s = self.g.ForeverMoneyBridgeDB.meter.sessions[1]
        self.assertEqual((s.minutes, s.value, s.ended), (10, 891, 1795000000))   # ended at the logout
        self.assertIn('not running', (self.slash('show'), self.g.printed[len(self.g.printed)])[1])

    def test_no_session_running_means_nothing_carried_on(self):
        self.slash('start')
        self.slash('stop')
        self.reload()
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.meter.running['Player-0-00000001'])
        self.assertEqual(len(self.g.ForeverMoneyBridgeDB.meter.sessions), 1)

    def test_another_characters_session_waits_for_them(self):
        self.g.ForeverMoneyBridgeDB = self.lua.eval(
            '{meter = {running = {["Player-0-00000002"] = {saved = 1795000000, elapsed = 60, money = 5, items = {}}}}}')
        self.reload()
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.running['Player-0-00000002'].elapsed, 60)
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.meter.sessions)

    # --- the minimap button (1.6.8) ---
    def login(self):
        self.fire('PLAYER_LOGIN')
        return self.g.GoldEverAfterMinimapButton

    def menu_rows(self):
        m = self.g.GoldEverAfterMenu
        return [m.rows[i] for i in range(1, len(m.rows) + 1) if m.rows[i].shown]

    def choose(self, label):
        """Open the minimap menu and click one line of it."""
        button = self.g.GoldEverAfterMinimapButton
        button.scripts['OnClick'](button)
        for r in self.menu_rows():
            if r.label.text == label:
                r.scripts['OnClick'](r)
                return
        self.fail(f'no {label!r} in {[r.label.text for r in self.menu_rows()]}')

    def test_the_minimap_button_lists_every_command(self):
        toc = (ADDON / 'ForeverMoneyBridge.toc').read_text(encoding='utf-8')
        version = toc.split('## Version:')[1].split()[0]
        button = self.login()
        self.assertTrue(button.shown)
        button.scripts['OnClick'](button)
        self.assertTrue(self.g.GoldEverAfterMenu.shown)
        rows = self.menu_rows()
        self.assertEqual([r.label.text for r in rows], [
            f'|cffe8c060Gold Ever After {version}|r', 'Start a session', 'Fold the window to one line',
            '|cffe8c060Prices: how items are valued|r', 'Auto', "Always the app's", 'Always TSM in game',
            '|cffe8c060More|r', 'Debug', 'Show the log in chat', 'List every command in chat',
            'Hide this minimap button'])
        self.assertEqual([r.label.text for r in rows if r.check.shown], ['Auto'])          # the choice now, ticked
        self.assertTrue(all(r.explain for r in rows if r.cmd))                            # each one explained
        self.assertEqual(self.g.GoldEverAfterMenu.point[1], 'TOPLEFT')                    # minimap on the left
        button.scripts['OnClick'](button)                                                  # a second click closes it
        self.assertFalse(self.g.GoldEverAfterMenu.shown)
        button.cx, button.cy = 1800, 950                     # on the right of the screen, as usual:
        button.scripts['OnClick'](button)                    # the list opens to its left, toward the middle
        self.assertEqual(self.g.GoldEverAfterMenu.point[1], 'TOPRIGHT')

    def test_the_menu_runs_the_commands(self):
        self.login()
        self.choose('Start a session')
        self.assertFalse(self.g.GoldEverAfterMenu.shown)
        self.assertTrue(self.refresh().shown)
        self.loot(8150, 'Deeprock Salt')
        self.choose('Pause')
        self.assertIn('paused', self.refresh().kv[1].text)
        self.choose('Resume')
        self.choose('Hide the window')
        self.assertFalse(self.refresh().shown)
        self.choose('Show the window')
        self.choose('Fold the window to one line')
        self.assertTrue(self.g.ForeverMoneyBridgeDB.meter.collapsed)
        self.choose('Open the window in full')
        self.choose('Always TSM in game')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.prices, 'tsm')
        self.choose('Debug')
        self.assertIn('debug on', self.g.printed[len(self.g.printed)])
        self.g.GoldEverAfterMinimapButton.scripts['OnClick'](self.g.GoldEverAfterMinimapButton)
        self.assertEqual([r.label.text for r in self.menu_rows() if r.check.shown], ['Always TSM in game', 'Debug'])
        self.g.GoldEverAfterMenu.Hide(self.g.GoldEverAfterMenu)
        self.choose('List every command in chat')
        self.assertTrue(self.said('/gea minimap|r: hide the minimap button, or bring it back'))
        self.choose('Stop and save')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.sessions[1]['items'][8150], 1)

    def test_the_coin_is_grey_while_nothing_is_counted(self):
        button = self.login()
        tick = lambda: (button.scripts['OnUpdate'](button, 1), button.icon.desaturated)[1]
        self.assertTrue(tick())
        self.slash('start')
        self.assertFalse(tick())
        self.slash('pause')
        self.assertTrue(tick())

    def test_its_place_is_kept_through_a_reload(self):
        """The user: "button position should also be saved if possible and survive relogs and game restarts"."""
        button = self.login()
        button.scripts['OnDragStart'](button)
        self.g.CURSOR = self.lua.eval('{1800, 1050}')         # straight above the minimap's centre
        button.scripts['OnUpdate'](button, 0.1)
        button.scripts['OnDragStop'](button)
        self.assertEqual(self.g.ForeverMoneyBridgeDB.meter.minimap.angle, 90)
        self.reload()                                         # the saved file is kept; the button is made again
        p = self.g.GoldEverAfterMinimapButton.point
        self.assertEqual((p[1], p[3], round(p[4]), round(p[5])), ('CENTER', 'CENTER', 0, 80))

    def test_hide_the_button_and_bring_it_back(self):
        self.login()
        self.choose('Hide this minimap button')
        self.assertFalse(self.g.GoldEverAfterMinimapButton.shown)
        self.assertIn('hidden. /gea minimap brings it back', self.g.printed[len(self.g.printed)])
        self.reload()
        self.assertFalse(self.g.GoldEverAfterMinimapButton.shown)    # still hidden after a reload
        self.slash('minimap')
        self.assertTrue(self.g.GoldEverAfterMinimapButton.shown)

    def test_hovering_the_button_says_how_the_session_stands(self):
        button = self.login()
        button.scripts['OnEnter'](button)
        self.assertIn('Not running.', self.g.TOOLTIP)
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')
        self.g.NOW += 125
        button.scripts['OnEnter'](button)
        self.assertIn('Running, 2 min so far: |cffc7c7cf2s|r |cffeda55f97c|r.', self.g.TOOLTIP)
        self.assertIn('Click: every command in a list.', self.g.TOOLTIP)

    # --- the log (1.6.9, the user: "logging should be explicit so we can catch issues") ---
    def logged(self):
        l = self.g.ForeverMoneyBridgeDB.log
        return [l[i] for i in range(1, len(l) + 1)] if l else []

    def in_log(self, text):
        return any(text in line for line in self.logged())

    def test_the_log_keeps_what_the_meter_did_without_debug(self):
        self.slash('start')
        self.loot(8150, 'Deeprock Salt', 2)
        self.slash('pause')
        self.slash('resume')
        self.slash('stop')
        self.assertTrue(self.in_log('addon: Gold Ever After loaded'))
        self.assertTrue(self.in_log('meter: session started in Tanaris; prices: TSM in game (auto)'))
        self.assertTrue(self.in_log('meter: item: [Deeprock Salt] x2 5s 94c'))            # no colour codes or links
        self.assertTrue(self.in_log('meter: paused') and self.in_log('meter: resumed'))
        self.assertTrue(self.in_log('meter: Gold Ever After stopped: 5s 94c in 0 min. Saved.'))
        self.assertFalse(self.said('item: '))                                              # chat stays quiet

    def test_coin_lines_and_gold_changes_are_explained(self):
        self.slash('start')
        self.coin_loot(315, 'You loot 3 Silver, 15 Copper')
        self.coin_loot(700, 'Brakka loots 7 Silver.')
        self.assertTrue(self.in_log("coins: someone else's, not counted: Brakka loots 7 Silver."))
        self.assertTrue(self.in_log('your gold went up 7s: counted only when a loot line of yours says so'))

    def test_boxes_are_explained(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.open_into_bags([(8923, 2), (5530, 3)])
        self.assertTrue(self.in_log('box: item 16885 left your bags: what comes in within 2 s is what it held'))
        opened = [l for l in self.logged() if 'item 16885 opened into your bags: gave' in l]
        self.assertEqual(len(opened), 1)
        self.assertIn('Essence of Agony x2', opened[0])
        self.assertIn('Blinding Powder x3', opened[0])
        self.bag(3, 16885, has_loot=True)
        self.both('BAG_UPDATE_DELAYED')
        self.both('MERCHANT_SHOW')
        self.bag(3)
        self.both('BAG_UPDATE_DELAYED')
        self.assertTrue(self.in_log('item 16885 left your bags while a merchant window was open: not counted as opened'))

    def test_an_error_is_logged_every_time_but_said_once(self):
        self.slash('start')
        self.g.IsFishingLoot = self.lua.eval('function() error("boom") end')
        self.fire('LOOT_READY')
        self.fire('LOOT_CLOSED')
        self.fire('LOOT_READY')
        errors = [l for l in self.logged() if 'ERROR: farm meter: loot window' in l]
        self.assertEqual(len(errors), 2)
        self.assertIn('boom', errors[0])
        self.assertIn('(2 times so far)', errors[1])
        said = [l for l in self.g.printed.values() if 'an error in farm meter: loot window' in l]
        self.assertEqual(len(said), 1)
        self.assertIn('/gea log shows it', said[0])

    def test_the_log_keeps_the_last_600_lines(self):
        for i in range(650):
            self.g.ADDON_NS.log('test', f'line {i}')
        lines = self.logged()
        self.assertEqual(len(lines), 600)
        self.assertTrue(lines[0].endswith('test: line 50'))

    def test_gea_log_shows_the_last_lines(self):
        for i in range(5):
            self.g.ADDON_NS.log('test', f'line {i}')
        self.slash('log 2')
        printed = [self.g.printed[i] for i in range(len(self.g.printed) - 2, len(self.g.printed) + 1)]
        self.assertIn('log, the last 2 of 6 lines', printed[0])
        self.assertTrue(printed[1].endswith('test: line 3') and printed[2].endswith('test: line 4'))
        self.slash('log clear')
        self.assertEqual(self.logged(), [])

    # --- coins (1.6.7: two loots in quick succession lost the second) ---
    def coin_loot(self, copper, line, gold_first=True, wait=0.0):
        """Coins looted: the chat line and the change in your gold (the client sends them in either order), then
        `wait` seconds pass, running the addon's timers."""
        if not gold_first:
            self.fire('CHAT_MSG_MONEY', line)
        self.g.MONEY += copper
        self.fire('PLAYER_MONEY')
        if gold_first:
            self.fire('CHAT_MSG_MONEY', line)
        self.g.NOW += wait
        self.g.RUN_TIMERS()

    def test_two_coin_loots_in_quick_succession_both_count(self):
        """The user's two pick-pockets in the Alterac Valley mine: 3s 15c, then 1s 29c within 2 s; the meter showed
        3s 15c."""
        self.slash('start')
        self.g.MONEY += 315
        self.fire('PLAYER_MONEY')                                    # the first gold change starts a 2 s timer
        self.fire('CHAT_MSG_MONEY', 'You loot 3 Silver, 15 Copper')
        self.g.NOW += 1.5
        self.g.MONEY += 129
        self.fire('PLAYER_MONEY')                                    # the second, 1.5 s later
        self.g.NOW += 0.6
        self.g.RUN_TIMERS()                                          # the first timer runs out
        self.fire('CHAT_MSG_MONEY', 'You loot 1 Silver, 29 Copper')  # then the second's line
        self.assertEqual(self.refresh().kv[3].text, '|cffc7c7cf4s|r |cffeda55f44c|r')

    def test_gold_loading_in_after_a_login_is_not_loot(self):
        self.slash('start')
        self.reload()
        self.g.MONEY += 1000000                              # your gold arriving after the login: no loot line
        self.fire('PLAYER_MONEY')
        self.g.NOW += 1
        self.fire('CHAT_MSG_MONEY', 'You loot something')    # even with a line the meter can't read just after
        self.g.NOW += 6
        self.fire('CHAT_MSG_MONEY', 'You loot 5 Silver')
        self.g.MONEY += 500
        self.fire('PLAYER_MONEY')
        self.assertEqual(self.refresh().kv[3].text, '|cffc7c7cf5s|r')

    def test_coins_count_from_your_own_lines_only(self):
        self.slash('start')
        self.coin_loot(700, 'Brakka loots 7 Silver.')                     # someone else's (your gold moved too)
        self.coin_loot(210, 'Your share of the loot is 2 Silver, 10 Copper.')
        self.coin_loot(300, 'You loot 3 Silver (15 Copper deposited to guild bank)', gold_first=False)
        self.coin_loot(10203, 'You loot 1 Gold, 2 Silver, 3 Copper', wait=3)
        self.assertEqual(self.refresh().kv[3].text,
                         '|cffffd7001g|r |cffc7c7cf7s|r |cffeda55f13c|r')         # 210 + 300 + 10,203

    def test_a_line_the_meter_cant_read_is_paired_with_the_gold_change(self):
        """The old way, kept for a client whose coin words the meter can't read: quick succession works there too."""
        self.slash('start')
        self.g.MONEY += 315
        self.fire('PLAYER_MONEY')
        self.fire('CHAT_MSG_MONEY', 'You loot some coins')
        self.g.NOW += 1.5
        self.g.MONEY += 129
        self.fire('PLAYER_MONEY')
        self.g.NOW += 0.6
        self.g.RUN_TIMERS()                                  # the first gold change's timer leaves the second alone
        self.fire('CHAT_MSG_MONEY', 'You loot more coins')
        self.assertEqual(self.refresh().kv[3].text, '|cffc7c7cf4s|r |cffeda55f44c|r')

    # --- boxes that open straight into your bags (1.6.7: no loot window since the 25 Nov 2026 patch) ---
    def both(self, *args):
        """An event both the loot log (frames[1], which watches the bags) and the meter get, in that order."""
        self.g.frames[1].scripts['OnEvent'](self.g.frames[1], *args)
        self.fire(*args)

    def bag(self, slot, iid=None, count=1, has_loot=False):
        self.g.BAGS[0][slot] = self.lua.eval('{id = %d, count = %d, hasLoot = %s}' % (iid, count, str(has_loot).lower())) \
            if iid else None

    def loot_both(self, iid, name, n=1):
        self.both('CHAT_MSG_LOOT', f'You receive loot: |cffffffff|Hitem:{iid}::::::::|h[{name}]|h|r'
                                   + (f'x{n}.' if n > 1 else '.'))

    def containers(self):
        return self.g.ForeverMoneyBridgeDB.containers or self.lua.table()

    def pick_junkbox_into_bags(self):
        self.both('BAG_UPDATE_DELAYED')                      # the bags as they were
        self.both('UNIT_SPELLCAST_SUCCEEDED', 'player', None, 921)
        self.both('LOOT_READY')
        self.loot_both(16885, 'Heavy Junkbox')
        self.bag(3, 16885, has_loot=True)
        self.both('BAG_UPDATE_DELAYED')
        self.both('LOOT_CLOSED')
        self.g.NOW += 20

    def open_into_bags(self, gave, then=2.0):
        """Right-click the box: no loot window, the box leaves the bags and what it held comes in."""
        self.bag(3)
        for i, (iid, n) in enumerate(gave):
            self.bag(4 + i, iid, n)
        self.both('BAG_UPDATE_DELAYED')
        self.g.NOW += then
        self.g.RUN_TIMERS()

    def test_a_junkbox_that_opens_into_your_bags_counts_what_it_gave(self):
        """The user's Heavy Junkbox: Essence of Agony x2 and Blinding Powder x3, no loot window."""
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.assertIn('1 container not opened yet', self.refresh().remind.text)
        self.open_into_bags([(8923, 2), (5530, 3)])
        win = self.refresh()
        self.assertEqual(win.remind.text, '')
        self.assertEqual(win.kv[2].text, '|cffc7c7cf8s|r |cffeda55f65c|r')         # 2 x 50 + 3 x 255
        self.assertTrue(self.said('box opened into your bags: item 16885 gave'))
        self.assertEqual(win.loots.text, 'Picked 1  ·  Opened 1')
        log = self.g.ForeverMoneyBridgeDB.containers[16885]
        self.assertEqual((log.opened, log['items'][8923], log['items'][5530]), (1, 2, 3))
        self.slash('stop')
        s = self.g.ForeverMoneyBridgeDB.meter.sessions[1]
        self.assertEqual((s['items'][8923], s['items'][5530]), (2, 3))

    def test_what_comes_in_just_before_the_box_leaves_is_its_too(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.bag(4, 5530, 3)                                 # the contents first,
        self.both('BAG_UPDATE_DELAYED')
        self.g.NOW += 0.5
        self.bag(3)                                          # the box a moment later
        self.both('BAG_UPDATE_DELAYED')
        self.g.NOW += 2
        self.g.RUN_TIMERS()
        self.assertEqual(self.g.ForeverMoneyBridgeDB.containers[16885]['items'][5530], 3)
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf7s|r |cffeda55f65c|r')

    def test_an_empty_box_counts_as_opened(self):
        self.slash('debug')
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.open_into_bags([])
        self.assertTrue(self.said('item 16885 gave no items (empty, or coins only)'))
        self.assertEqual(self.g.ForeverMoneyBridgeDB.containers[16885].opened, 1)
        self.assertEqual(self.refresh().kv[2].text, '|cffeda55f0c|r')
        self.assertIn('Opened 1', self.refresh().loots.text)

    def test_selling_a_box_and_buying_is_not_opening_it(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.both('MERCHANT_SHOW')
        self.open_into_bags([(5530, 3)])                     # sold the box, bought Blinding Powder
        self.both('MERCHANT_CLOSED')
        self.assertIsNone(self.containers()[16885])
        self.assertEqual(self.refresh().kv[2].text, '|cffeda55f0c|r')
        self.assertEqual(self.refresh().remind.text, '')      # it did leave your bags

    def test_mob_loot_is_not_box_contents(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.both('LOOT_READY')                              # a mob's loot window: its salt counts from its line
        self.loot_both(8150, 'Deeprock Salt', 2)
        self.bag(6, 8150, 2)
        self.both('LOOT_CLOSED')
        self.g.NOW += 1.5                                    # its bag update a little late
        self.both('BAG_UPDATE_DELAYED')
        self.open_into_bags([(5530, 3)])                     # and the box straight after
        self.assertIsNone(self.containers()[16885]['items'][8150])
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf13s|r |cffeda55f59c|r')   # 2 x 297 + 3 x 255

    def test_a_box_with_a_loot_window_is_left_to_the_window(self):
        """Boxes that still open a loot window (1.6.4's way): counted once, from the window."""
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.g.BAGS[0][3].guid = 'Item-0-0-00000ABC'
        self.g.LOOT_SOURCES = self.lua.eval('{[2] = "Item-0-0-00000ABC"}')
        self.g.LOOT_SLOTS = self.lua.eval('{{nil, 0}, {"|Hitem:8150::|h", 2}}')
        self.both('LOOT_READY')
        self.both('LOOT_OPENED')
        self.loot_both(8150, 'Deeprock Salt', 2)
        self.both('LOOT_CLOSED')
        self.g.NOW += 3                                      # the bags update well after the window
        self.open_into_bags([(8150, 2)])
        self.assertEqual(self.g.ForeverMoneyBridgeDB.containers[16885].opened, 1)
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf5s|r |cffeda55f94c|r')    # 2 x 297, once

    # --- 1.6.10, the user: "opened heavy junkbox and those in the screenshot did not add to the farm meter"; the log:
    # "left your bags while a loot window was open or had just closed", 20 s after the last Pick Pocket window; the
    # screenshot: "Received 3 Silver, 77 Copper.", "You receive item: [Deathweed]x5", "[Blinding Powder]x2" ---
    def test_a_box_after_a_loot_window_that_never_said_it_closed_still_counts(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.both('LOOT_READY')                              # a Pick Pocket window whose close the game never sent
        self.g.NOW += 20
        self.open_into_bags([(5173, 5), (5530, 2)])
        log = self.g.ForeverMoneyBridgeDB.containers[16885]
        self.assertEqual((log.opened, log['items'][5173], log['items'][5530]), (1, 5, 2))
        self.assertIn('Opened 1', self.refresh().loots.text)

    def test_a_box_opened_right_after_a_loot_window_closes_counts(self):
        """Loot a corpse, open the box straight away: normal while farming (1.6.7 skipped it for 1 s)."""
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.both('LOOT_READY')
        self.both('LOOT_CLOSED')
        self.g.NOW += 0.3
        self.open_into_bags([(5530, 2)])
        self.assertEqual(self.g.ForeverMoneyBridgeDB.containers[16885]['items'][5530], 2)

    def test_the_boxs_coins_count_from_the_gold_change(self):
        """"Received 3 Silver, 77 Copper." is no "You loot" line: the gold change within 2 s of the box is its coins."""
        self.slash('debug')
        self.slash('start')
        self.coin_loot(184, 'You loot 1 Silver, 84 Copper', wait=3)          # coin lines are read from here on
        self.pick_junkbox_into_bags()
        self.g.MONEY += 377
        self.fire('PLAYER_MONEY')                                          # the box's coins, no loot line
        self.open_into_bags([(5530, 2)])
        self.assertTrue(self.said('coins from the box (no loot line, the gold change with it): |cffc7c7cf3s|r'))
        self.assertEqual(self.refresh().kv[3].text, '|cffc7c7cf5s|r |cffeda55f61c|r')   # 184 + 377

    def test_coins_from_a_corpse_line_are_not_given_to_a_box_too(self):
        self.slash('start')
        self.pick_junkbox_into_bags()
        self.coin_loot(200, 'You loot 2 Silver')                           # a corpse's coins, with their line
        self.open_into_bags([(5530, 2)])                                   # and a box straight after, no coins
        self.assertEqual(self.refresh().kv[3].text, '|cffc7c7cf2s|r')

    # 1.6.13, to-do H1: a stand-in price (TSM gave none, or no price at all) is asked again; a real one is kept

    def test_a_price_tsm_did_not_give_in_a_fight_is_asked_again_when_it_ends(self):
        g = self.g
        self.slash('start')
        self.lua.execute('TSM_PRICES[8150] = nil')            # TSM in game answers nothing for Deeprock Salt now
        self.loot(8150, 'Deeprock Salt', 3)                    # the vendor price as a stand-in: 3 x 250 = 750
        self.assertTrue(self.in_log('meter: item: [Deeprock Salt] x3 7s 50c (vendor price, asked again later)'))
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf7s|r |cffeda55f50c|r')
        self.lua.execute('TSM_PRICES[8150] = 313')             # TSM answers again, but nothing has asked yet
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf7s|r |cffeda55f50c|r')
        self.fire('PLAYER_REGEN_ENABLED')                      # out of combat: 313 - 5% = 297, 3 x 297 = 891
        self.assertTrue(self.in_log('meter: price asked again: Deeprock Salt 2s 97c (TSM) instead of 2s 50c (vendor '
                                    'price), 3 looted this session: the total goes up 1s 41c'))   # 3 x 47
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf8s|r |cffeda55f91c|r')
        g.NOW += 60                                            # up once only: TSM's price is kept now
        self.fire('PLAYER_REGEN_ENABLED')
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf8s|r |cffeda55f91c|r')
        self.assertEqual(sum('price asked again' in l for l in self.logged()), 1)
        self.slash('stop')
        self.assertEqual(g.ForeverMoneyBridgeDB.meter.sessions[1].value, 891)

    def test_a_stand_in_is_asked_again_30_seconds_later(self):
        g = self.g
        self.slash('start')
        self.lua.execute('TSM_PRICES[8150] = nil')
        self.loot(8150, 'Deeprock Salt', 2)                    # 2 x 250
        self.lua.execute('TSM_PRICES[8150] = 313')
        g.NOW += 29
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf5s|r')
        g.NOW += 1                                             # 30 s after: 2 x 297 = 594
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf5s|r |cffeda55f94c|r')

    def test_an_item_the_game_had_no_data_for_is_priced_when_the_data_comes(self):
        self.slash('start')
        self.loot(4000, 'Late Item')                           # no item data yet, TSM has none: no price
        self.assertTrue(self.in_log('meter: item: [Late Item] x1 0c (no price, asked again later)'))
        self.assertIn('1 unpriced', self.refresh().note.text)
        self.lua.execute('ITEMS[4000] = { "Late Item", 100 }; TSM_PRICES[4000] = 1000')
        self.fire('GET_ITEM_INFO_RECEIVED', 4000, True)        # 1,000 - 5% = 950
        self.assertTrue(self.in_log('meter: price asked again: Late Item 9s 50c (TSM) instead of 0c (no price), 1 '
                                    'looted this session: the total goes up 9s 50c'))
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf9s|r |cffeda55f50c|r')
        self.assertNotIn('unpriced', win.note.text)

    def test_a_real_price_is_kept_for_the_session(self):
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')                       # TSM: 297, kept
        self.assertTrue(self.in_log('meter: item: [Deeprock Salt] x1 2s 97c (TSM)'))
        self.lua.execute('TSM_PRICES[8150] = 1000')            # TSM's data only changes on a /reload
        self.fire('PLAYER_REGEN_ENABLED')
        self.fire('GET_ITEM_INFO_RECEIVED', 8150, True)
        self.g.NOW += 120
        self.assertEqual(self.refresh().kv[2].text, '|cffc7c7cf2s|r |cffeda55f97c|r')
        self.assertFalse(self.in_log('price asked again'))

    def test_without_tsm_the_vendor_price_is_the_answer(self):
        self.g.TSM_API = None
        self.slash('start')
        self.loot(8150, 'Deeprock Salt')
        self.assertTrue(self.in_log('meter: item: [Deeprock Salt] x1 2s 50c (vendor price)'))
        self.assertFalse(self.in_log('asked again later'))

    def test_a_loot_line_the_game_keeps_secret_is_said_not_an_error(self):
        g = self.g
        self.lua.execute('SECRET = "secret line"; function issecretvalue(v) return v == SECRET end')
        self.slash('start')
        self.fire('CHAT_MSG_LOOT', g.SECRET)
        self.fire('CHAT_MSG_MONEY', g.SECRET)
        self.loot(8150, 'Deeprock Salt')                       # a line it can read still counts: 297
        win = self.refresh()
        self.assertEqual(win.kv[2].text, '|cffc7c7cf2s|r |cffeda55f97c|r')
        self.assertIn('2 loot lines the game hid from addons, not counted', win.note.text)
        self.assertTrue(self.in_log('meter: a loot line the game keeps from addons (a secret value), so it can\'t be '
                                    'read: not counted (1 this session)'))
        self.assertTrue(self.in_log('meter: a coin line the game keeps from addons'))
        self.assertFalse(self.in_log('ERROR'))
        self.reload()                                          # kept through a /reload, then saved with the session
        self.slash('stop')
        self.assertEqual(g.ForeverMoneyBridgeDB.meter.sessions[1].hiddenLines, 2)

    def test_a_secret_loot_window_source_is_mob_loot(self):
        self.lua.execute('SECRET = "Creature-secret"; function issecretvalue(v) return v == SECRET end;'
                         'LOOT_SOURCES = { SECRET }')
        self.slash('start')
        self.fire('LOOT_READY')
        self.assertTrue(self.in_log('meter: loot window: mobs'))
        self.assertFalse(self.in_log('ERROR'))

    def test_an_error_in_any_event_is_logged(self):
        self.slash('start')
        self.g.GetMoney = self.lua.eval('function() error("no gold today") end')
        self.fire('PLAYER_MONEY')
        errors = [l for l in self.logged() if 'ERROR: farm meter: PLAYER_MONEY:' in l]
        self.assertEqual(len(errors), 1)
        self.assertIn('no gold today', errors[0])


@unittest.skipUnless(lua51, 'lupa is not installed (pip install lupa)')
class LootLogTests(unittest.TestCase):
    """The loot log (ForeverMoneyBridge.lua): what each container you open gives, never as mob or fishing loot."""

    def setUp(self):
        self.lua = load_addon('ForeverMoneyBridge.lua')
        self.g = self.lua.globals()
        self.events = self.g.frames[1]
        self.g.BAGS[0][5] = self.lua.eval('{id = 16885, guid = "Item-0-0-00000ABC", locked = true, hasLoot = true}')
        self.g.LOOT_SLOTS = self.lua.eval('{{nil, 0}, {"|Hitem:8150::|h", 2}}')

    def fire(self, *args):
        self.events.scripts['OnEvent'](self.events, *args)

    def test_lines_from_before_the_saved_file_loads_go_in_first(self):
        self.g.ADDON_NS.log('test', 'before')                  # the saved file isn't loaded yet: it waits
        self.assertIsNone(self.g.ForeverMoneyBridgeDB)
        self.fire('ADDON_LOADED', 'ForeverMoneyBridge')
        log = self.g.ForeverMoneyBridgeDB.log
        self.assertTrue(log[1].endswith('test: before'))
        self.assertIn('addon: Gold Ever After loaded', log[2])

    def test_a_junkbox_opened_without_the_bag_hook_is_logged_under_the_box(self):
        self.g.LOOT_SOURCES = self.lua.eval('{[2] = "Item-0-0-00000ABC"}')
        self.fire('LOOT_OPENED')
        box = self.g.ForeverMoneyBridgeDB.containers[16885]
        self.assertEqual((box.opened, box['items'][8150]), (1, 2))
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.activity.Tanaris)          # not mob loot

    def test_a_box_that_opens_into_your_bags_is_logged_under_it(self):
        """Without the meter: the game's own 'can be opened' flag tells a box (Heavy Junkbox in slot 5)."""
        self.fire('BAG_UPDATE_DELAYED')
        self.g.BAGS[0][5] = None
        self.g.BAGS[0][6] = self.lua.eval('{id = 8923, count = 2}')
        self.fire('BAG_UPDATE_DELAYED')
        self.g.NOW += 2
        self.g.RUN_TIMERS()
        box = self.g.ForeverMoneyBridgeDB.containers[16885]
        self.assertEqual((box.opened, box['items'][8923]), (1, 2))

    def test_by_the_lock_when_the_window_gives_no_source(self):
        self.g.LOOT_SOURCES = self.lua.eval('{}')
        self.fire('LOOT_OPENED')
        self.assertEqual(self.g.ForeverMoneyBridgeDB.containers[16885].opened, 1)

    def test_mob_loot_stays_mob_loot(self):
        self.fire('LOOT_OPENED')                                                   # a Creature source
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.containers)
        self.assertEqual(self.g.ForeverMoneyBridgeDB.activity.Tanaris.mobs['items'][8150], 2)

@unittest.skipUnless(lua51, 'lupa is not installed (pip install lupa)')
class AuctionHouseTests(unittest.TestCase):
    """AH deposits and sale mails (ForeverMoneyBridge.lua 1.6.12, checklist B3): what the game says a listing costs,
    measured when the auction house opens, and the deposit and cut on each "Auction successful" mail."""

    def setUp(self):
        self.lua = load_addon('ForeverMoneyBridge.lua')
        self.g = self.lua.globals()
        self.events = self.g.frames[1]
        self.lua.execute('''
            function GetBuildInfo() return "1.60.1", "71346" end
            function UnitGUID(unit) if unit == "npc" then return "Creature-0-1-2-3-8719-0000ABC" end return "Player-0-1" end
            function strsplit(sep, s) local out = {} for part in (s .. sep):gmatch("(.-)%" .. sep) do out[#out + 1] = part end
              return unpack(out) end
            -- the game's answer, made up for the test: 5%, 20%, 60% of the vendor price x quantity, at least 1c
            SHARE = { 0.05, 0.2, 0.6 }
            CALLS = 0
            local function dep(id, duration, qty) CALLS = CALLS + 1
              return math.max(1, math.floor(ITEMS[id][2] * qty * SHARE[duration])) end
            C_AuctionHouse = {
              IsSellItemValid = function(loc) return BAGS[loc.bag][loc.slot].id ~= 999 end,
              CalculateItemDeposit = function(loc, duration, qty) return dep(BAGS[loc.bag][loc.slot].id, duration, qty) end,
              CalculateCommodityDeposit = function(id, duration, qty) return dep(id, duration, qty) end,
            }
            BAGS[0][1] = { id = 8150, count = 5 }     -- Deeprock Salt: a vendor pays 250c
            BAGS[0][2] = { id = 8150, count = 12 }    -- its biggest stack is measured
            BAGS[0][3] = { id = 999 }                  -- soulbound: the game gives no deposit
            BAGS[0][4] = { id = 7973 }                 -- Big-mouth Clam: a vendor pays nothing
        ''')
        self.events.scripts['OnEvent'](self.events, 'ADDON_LOADED', 'ForeverMoneyBridge')

    def fire(self, *args):
        self.events.scripts['OnEvent'](self.events, *args)

    def open_ah(self):
        self.fire('AUCTION_HOUSE_SHOW')
        self.g.NOW += 1
        self.g.RUN_TIMERS()

    def test_deposits_for_one_and_the_biggest_stack_at_each_listing_time(self):
        self.open_ah()
        salt = self.g.ForeverMoneyBridgeDB.ahDeposits[8150]
        # one: 250 x 5% = 12.5 -> 12, x 20% = 50, x 60% = 150; the stack of 12: 150, 600, 1800
        self.assertEqual([salt.d[i] for i in (1, 2, 3)], [12, 50, 150])
        self.assertEqual((salt.n, [salt.dn[i] for i in (1, 2, 3)]), (12, [150, 600, 1800]))
        self.assertEqual((salt.s, salt.v, salt.npc, salt.t), (250, '71346', 8719, self.g.WALL))
        self.assertEqual([self.g.ForeverMoneyBridgeDB.ahDeposits[7973].d[i] for i in (1, 2, 3)], [1, 1, 1])
        self.assertIsNone(self.g.ForeverMoneyBridgeDB.ahDeposits[999])           # soulbound: nothing saved
        log = list(self.g.ForeverMoneyBridgeDB.log.values())[-1]
        self.assertIn('measured 2 kinds of item in your bags, 0 measured in the last 3 days, 1 the game gave no', log)
        self.assertIn('item 8150: a vendor pays 250c, deposit for one at 2/8/24 h 12/50/150c', log)

    def test_measured_items_wait_3_days_or_a_new_game_build(self):
        self.open_ah()
        calls = self.g.CALLS
        self.open_ah()
        self.assertEqual(self.g.CALLS, calls)                                      # nothing asked again
        self.assertIn('0 kinds of item in your bags, 2 measured in the last 3 days',
                      list(self.g.ForeverMoneyBridgeDB.log.values())[-1])
        self.lua.execute('function GetBuildInfo() return "1.60.1", "71400" end')  # a patch: measured again
        self.open_ah()
        self.assertEqual(self.g.ForeverMoneyBridgeDB.ahDeposits[8150].v, '71400')

    def test_sale_mails_keep_the_deposit_back_and_the_cut(self):
        self.lua.execute('''
            MAIL = { { "seller", "Rugged Leather", "Buyer", 3000, 3000, 75, 150, 0, 0, 20 },
                     { "buyer", "Iron Ore", "Seller", 900, 900, 0, 0, 0, 0, 5 } }
            function GetInboxNumItems() return #MAIL end
            function GetInboxInvoiceInfo(i) return unpack(MAIL[i]) end
        ''')
        self.fire('MAIL_INBOX_UPDATE')
        self.fire('MAIL_INBOX_UPDATE')                                             # the same mails again: kept once
        inv = self.g.ForeverMoneyBridgeDB.ahInvoices
        keys = list(inv.keys())
        self.assertEqual(keys, ['Rugged Leather|3000|75|150|20'])
        sale = inv[keys[0]]
        self.assertEqual((sale.bid, sale.dep, sale.cut, sale.n, sale.v), (3000, 75, 150, 20, '71346'))


if __name__ == '__main__':
    unittest.main()
