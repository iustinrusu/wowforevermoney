"""Farm areas ("goldilocks farms", to-do C5; the user's idea of 2026-12-11): places where several mobs worth killing
spawn close together, with the chests and nodes around them. docs/plans/farm-areas.md has the model and the user's
answers; this module is the pure part (no game data), Engine.farm_areas feeds it.

Per open-world zone:
- Where: the Forever spawn points (QuestieDB) of every mob with a Mob farming row. An area is a circle of RADIUS map
  units around a dense spot (map units run 0-100 across the zone's map: 8 is about 300 yards in Eastern
  Plaguelands), and the best circles that don't overlap, at most PER_ZONE a zone, each with MIN_POINTS spawn points
  or more.
- Kills an hour (`allocate`): you kill what is in front of you, so kills are spread over the mobs in proportion to
  their spawn points in the circle. Each kill takes as long as the mob's own row says (the kills-per-hour setting,
  scaled by its health), and no mob gives more kills than its points come back for (points x 60 / its respawn
  minutes: WoW Classic's database, a labelled guide, as no Forever source has respawn times). The time a capped mob
  leaves goes to the others; when every mob is capped, the rest of the hour is waiting for respawns.
- Worth: each mob's value per kill from its row (drops, coins, a skin you can take, Pick Pocket for a rogue) x its
  kills. Ranked by the steady part, as mob rows are (drops you get at least once an hour). Chests and nodes in the
  circle are listed beside it, never counted (the user, 2026-12-11: how many you find an hour is not known).
"""
from __future__ import annotations

RADIUS = 8.0             # map units (0-100 across a zone's map)
PER_ZONE = 3             # at most this many areas a zone
MIN_POINTS = 4           # fewer mob spawn points in a circle is a spot, not an area
TRY_STEP = 1.5           # centres tried: the first spawn point in each square this wide (the best is then moved to
                         # the middle of its spawn points)


def allocate(mobs: list[dict]) -> tuple[list[float], float]:
    """Kills an hour of each mob in an area, and the hours spent killing (1.0 unless every mob is capped).

    mobs: [{'points': spawn points in the area, 'pace': kills an hour of this mob alone, 'cap': most kills an hour
    its points give (None: no cap)}]. Kills go in proportion to points: kills_i = L x points_i, with L set so the
    kills fill the hour (sum of kills_i / pace_i = 1). A mob whose share passes its cap takes its cap; the time it
    leaves goes to the others in the same proportion, and so on until no share passes a cap."""
    kills = [0.0] * len(mobs)
    free = [i for i, m in enumerate(mobs) if m['points'] > 0 and m['pace'] > 0]
    budget = 1.0
    while free:
        weight = sum(mobs[i]['points'] / mobs[i]['pace'] for i in free)
        share = budget / weight
        over = [i for i in free if mobs[i]['cap'] is not None and share * mobs[i]['points'] > mobs[i]['cap']]
        if not over:
            for i in free:
                kills[i] = share * mobs[i]['points']
            budget = 0.0
            break
        for i in over:                       # each takes less time than its share would: the budget stays positive
            kills[i] = mobs[i]['cap']
            budget -= kills[i] / mobs[i]['pace']
            free.remove(i)
    return kills, round(1.0 - max(0.0, budget), 6)


def evaluate(mobs: list[dict], counts: dict[int, int]) -> dict:
    """An area's hour: counts = mob index -> its spawn points in the circle. mobs[i]: 'pace', 'respawn' (minutes,
    None: unknown, no cap), 'value' and 'steady' (copper a kill: all drops, and the steady ones), 'share' (of its spawns
    you get where others farm it too, Engine.busy_share; 1 when absent). A busy mob counts as fewer spawn points
    (points x share), both in how kills are shared and in its respawn limit: the mobs beside it fill the time."""
    idx = sorted(counts)
    eff = {i: counts[i] * mobs[i].get('share', 1.0) for i in idx}
    parts = [{'points': eff[i], 'pace': mobs[i]['pace'],
              'cap': eff[i] * 60 / mobs[i]['respawn'] if mobs[i].get('respawn') else None} for i in idx]
    kills, busy = allocate(parts)
    per = {i: {'points': counts[i], 'kills': k, 'cap': p['cap'], 'capped': p['cap'] is not None and k >= p['cap'] - 1e-9}
           for i, k, p in zip(idx, kills, parts)}
    return {'counts': dict(counts), 'per': per, 'busy': busy,
            'gph': sum(k * mobs[i]['value'] for i, k in zip(idx, kills)),
            'steady': sum(k * mobs[i]['steady'] for i, k in zip(idx, kills)),
            'kills': sum(kills)}


class _Grid:
    """Points bucketed in squares of the radius, so a circle looks at 9 squares, not every point."""

    def __init__(self, points: list[tuple[float, float, int]], radius: float):
        self.r, self.cells = radius, {}
        for p in points:
            self.cells.setdefault((int(p[0] // radius), int(p[1] // radius)), []).append(p)

    def inside(self, cx: float, cy: float) -> list[tuple[float, float, int]]:
        gx, gy, r2, cells = int(cx // self.r), int(cy // self.r), self.r * self.r, self.cells
        out = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for p in cells.get((gx + dx, gy + dy), ()):
                    ex, ey = p[0] - cx, p[1] - cy
                    if ex * ex + ey * ey <= r2:
                        out.append(p)
        return out


def find(mobs: list[dict], radius: float = RADIUS, per_zone: int = PER_ZONE,
         min_points: int = MIN_POINTS) -> list[dict]:
    """The best areas of one zone: mobs[i] has 'points' [(x, y)] in the zone plus what `evaluate` needs. Every spawn
    point is tried as a centre; the best (steady gold an hour, then all of it) is moved to the middle of its spawn
    points when that is no worse, and taken if it doesn't overlap one already taken (centres 2 radii apart), until
    per_zone. Each area: evaluate's dict plus 'centre' (x, y)."""
    pts = [(x, y, i) for i, m in enumerate(mobs) for x, y in m['points']]
    if not pts:
        return []
    grid = _Grid(pts, radius)

    def at(cx, cy):
        inside = grid.inside(cx, cy)
        if len(inside) < min_points:
            return None
        counts: dict[int, int] = {}
        for _, _, i in inside:
            counts[i] = counts.get(i, 0) + 1
        area = evaluate(mobs, counts)
        area['centre'] = (cx, cy)
        area['_inside'] = inside
        return area

    key = lambda a: (round(a['steady']), round(a['gph']))
    seen, tried = set(), []
    for x, y, _ in pts:
        spot = (int(x // TRY_STEP), int(y // TRY_STEP))   # one try a small square: spawn points sit close together
        if spot in seen:
            continue
        seen.add(spot)
        a = at(x, y)
        if a and a['steady'] > 0:
            tried.append(a)
    tried.sort(key=key, reverse=True)
    taken: list[dict] = []
    far = (2 * radius) ** 2
    for a in tried:
        if len(taken) >= per_zone:
            break
        inside = a['_inside']
        mx, my = sum(p[0] for p in inside) / len(inside), sum(p[1] for p in inside) / len(inside)
        moved = at(mx, my)
        if moved and key(moved) >= key(a):
            a = moved
        cx, cy = a['centre']
        if any((cx - t['centre'][0]) ** 2 + (cy - t['centre'][1]) ** 2 < far for t in taken):
            continue
        taken.append(a)
    for a in taken:
        a.pop('_inside', None)
    return taken


def count_inside(points: list, centre: tuple[float, float], radius: float = RADIUS) -> int:
    """How many of points [(x, y)] lie in the circle."""
    cx, cy = centre
    return sum(1 for x, y in points if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius)
