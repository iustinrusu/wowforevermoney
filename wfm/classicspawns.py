"""How fast open-world mobs come back, from WoW Classic's database (cMaNGOS classic-db 1.12): a labelled guide.

No Forever source gives respawn times. Mob farming rows use them only to cap their pace (the user, 2026-12-11: "Yes,
cap them"): a mob can't be killed more often an hour than its spawn points in the zone x 60 / its respawn minutes. In
Eastern Plaguelands most mobs come back in 5.75 minutes, so the zone's 8 Blighted Horror points give at most 83 kills an
hour standing still. Labelled "WoW Classic" wherever shown, like the kill pace it caps (a guess either way).

Per creature: the median over its open-world spawn points (maps 0 and 1) of the middle of its respawn range
(spawntimesecsmin..max), in minutes; a spawn point that picks one of several creatures (creature_spawn_entry, or a
spawn group's entries: Black Slayer's) counts for each of them. Cached in data/classicdb/respawn.json, built from the
dump once.
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from . import classicdb
from .paths import DATA

CACHE = DATA / 'classicdb' / 'respawn.json'
VERSION = 3
OPEN_WORLD = (0, 1)          # Eastern Kingdoms, Kalimdor


def build_from_lines(lines) -> dict[str, float]:
    """{creature id: median respawn minutes over its open-world spawn points} from a dump's lines."""
    cols: list[str] = []
    reading = False
    times: dict[int, list[float]] = {}
    shared: dict[int, float] = {}            # spawn point (guid) of no single creature -> its respawn minutes
    group_type: dict[int, int] = {}          # spawn group -> 0 creatures, 1 objects
    group_entries: dict[int, list[int]] = {}
    group_guids: dict[int, list[int]] = {}
    for line in lines:
        if line.startswith('CREATE TABLE `creature` ('):
            reading, cols = True, []
            continue
        if reading:
            s = line.strip()
            if s.startswith('`'):
                cols.append(s.split('`')[1])
                continue
            if s.startswith(')'):
                reading = False
            continue
        if line.startswith('INSERT INTO `creature_spawn_entry` '):
            m = classicdb._INSERT.match(line)
            for guid, entry in (classicdb.parse_tuples(line, m.end()) if m else ()):
                if int(guid) in shared:
                    times.setdefault(int(entry), []).append(shared[int(guid)])
            continue
        for table, rows in (('spawn_group', group_type), ('spawn_group_entry', group_entries),
                            ('spawn_group_spawn', group_guids)):
            if line.startswith(f'INSERT INTO `{table}` '):
                m = classicdb._INSERT.match(line)
                for row in (classicdb.parse_tuples(line, m.end()) if m else ()):
                    if table == 'spawn_group':
                        rows[int(row[0])] = int(row[2])                    # Id, Name, Type
                    else:
                        rows.setdefault(int(row[0]), []).append(int(row[1]))   # Id, Entry / Id, Guid
                break
        if not line.startswith('INSERT INTO `creature` '):
            continue
        m = classicdb._INSERT.match(line)
        if not m:
            continue
        for row in classicdb.parse_tuples(line, m.end()):
            r = dict(zip(cols, row))
            cid, mp = int(r.get('id') or 0), int(r.get('map') or 0)
            if mp not in OPEN_WORLD:
                continue
            lo = float(r.get('spawntimesecsmin') or 0)
            hi = float(r.get('spawntimesecsmax') or lo)
            if hi <= 0:
                continue
            if cid:
                times.setdefault(cid, []).append((lo + hi) / 2 / 60)
            else:
                shared[int(r.get('guid') or 0)] = (lo + hi) / 2 / 60
    for gid, guids in group_guids.items():
        if group_type.get(gid, 0) != 0:
            continue                                  # a group of objects, not creatures
        for guid in guids:
            if guid in shared:
                for entry in group_entries.get(gid) or []:
                    times.setdefault(entry, []).append(shared[guid])
    out = {}
    for cid, v in times.items():
        v.sort()
        out[str(cid)] = round(v[len(v) // 2], 2)
    return out


def build(dump: Path) -> dict[str, float]:
    opener = gzip.open if str(dump).endswith('.gz') else open
    with opener(dump, 'rt', encoding='utf-8', errors='replace') as fh:
        return build_from_lines(fh)


def load_or_build(log=print) -> dict[str, float]:
    """The cached table, rebuilt from the downloaded dump when missing or older than this code; {} without a dump."""
    dump = classicdb.latest_dump()
    if CACHE.exists():
        try:
            d = json.loads(CACHE.read_text(encoding='utf-8'))
            if d.get('version') == VERSION and (not dump or d.get('dump') == dump.name):
                return d['respawn']
        except (OSError, ValueError, KeyError):
            pass
    if not dump:
        return {}
    log(f'Reading WoW Classic respawn times from {dump.name} (caps mob farming paces, labelled)')
    data = build(dump)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix('.part')
    tmp.write_text(json.dumps({'version': VERSION, 'dump': dump.name, 'respawn': data}), encoding='utf-8')
    tmp.replace(CACHE)
    return data


def typical(data: dict[str, float]) -> float | None:
    """The median respawn over every open-world mob: for a mob WoW Classic doesn't have (new in Forever)."""
    v = sorted(data.values())
    return v[len(v) // 2] if v else None
