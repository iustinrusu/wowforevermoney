"""A read-only copy of the app on another port (8797), for checking a change in the browser while the real app keeps
running on 8765 (only one real copy runs at a time; this one doesn't take the lock).

It loads the same data and works everything out once with the code as it is now, then only serves the page. It never
writes: no price table or item checks for the addon, no events or alerts, no server stage, no starter price history,
no shared pack, and no watcher (it doesn't follow TSM syncs or addon saves). Settings changed in its page are not kept.

    python tools/preview.py [--port 8797]
"""
import argparse
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wfm import app as app_mod, datapack as datapack_mod  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8797)
    port = ap.parse_args().port
    datapack_mod.unpack = lambda *a, **k: 'skipped (preview)'
    app_mod.fetch_seed = lambda *a, **k: 'skipped (preview)'
    app = app_mod.App()
    app._write_prices = app._write_item_checks = lambda *a, **k: None
    app._mark_progression = lambda *a, **k: []
    app._mark_demand = lambda *a, **k: []
    app.events.add = lambda *a, **k: None
    app.settings.update = lambda *a, **k: app.settings.snapshot()      # settings changed in its page are not kept
    app.world.load_all()
    app.recompute('preview')
    server = ThreadingHTTPServer(('127.0.0.1', port), app_mod.make_handler(app))
    server.daemon_threads = True
    app_mod.log(f'Read-only preview at http://127.0.0.1:{port}/ (Ctrl+C to stop)')
    server.serve_forever()


if __name__ == '__main__':
    main()
