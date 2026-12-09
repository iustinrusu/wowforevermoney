"""Forever item data the client's own tables don't ship: the client's hotfix cache (Cache/ADB/<locale>/DBCache.bin).

WoW: Forever streams many item records from the server instead of shipping them in the client's DB2 files: the
client table has 19,326 of 32,008 items, and the server sent ~6,200 more plus ~1,500 updates to shipped items
(price changes and other fixes). The client stores what it received in DBCache.bin. That is exact Forever data,
straight from Blizzard, so it beats every other source for the items it covers.

File format (version 9): header "XFTH", version, build, 32-byte hash; then entries:
"XFTH", push id, unique id, ?, table hash, record id, data size, status (1 = valid), data.

The record layout (which bytes are which column, and how wide) isn't in the file. It's inferred from the records
that are in both the cache and the client table (wago.tools CSV): every column must reproduce the known values,
so a wrong layout can't pass. The layout is checked on every load (fit()): the records in both must decode to exactly
their length and nearly all their fields to the client table's values. A new client build first tries this build's
saved layout, then earlier builds' and the seed in the repository (hotfix_layout.json), and infers only if none fits;
inference gives up after a fixed number of steps (2026-12-09: on build 71346 the server raised RequiredLevel on 105
Craftsman's Writs, no width fitted that column, and the search backtracked for hours, freezing the app's watcher).
"""
from __future__ import annotations

import csv
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

MAGIC = b'XFTH'
SEED_LAYOUT = Path(__file__).with_name('hotfix_layout.json')    # a layout known to fit (ItemSparse, build 71309)
TABLE_HASH = {'ItemSparse': 0x919BE54E, 'Item': 0x50238EC2}
VALID = 1
_INT = {1: '<b', 2: '<h', 4: '<i', 8: '<q'}
_UINT = {1: '<B', 2: '<H', 4: '<I', 8: '<Q'}


@dataclass
class Cache:
    build: int = 0
    version: int = 0
    tables: dict[int, dict[int, tuple[int, bytes]]] = field(default_factory=dict)   # hash -> record id -> (status, data)


def read_cache_build(path: Path) -> int:
    with open(path, 'rb') as fh:
        head = fh.read(12)
    return struct.unpack_from('<I', head, 8)[0] if head[:4] == MAGIC else 0


def read_cache(path: Path) -> Cache:
    b = Path(path).read_bytes()
    if b[:4] != MAGIC:
        raise ValueError('not a DBCache.bin file')
    c = Cache(version=struct.unpack_from('<I', b, 4)[0], build=struct.unpack_from('<I', b, 8)[0])
    pos = 44 if c.version >= 9 else 12
    while pos + 32 <= len(b) and b[pos:pos + 4] == MAGIC:
        _push, _uniq, _x, thash, rid, size, status = struct.unpack_from('<iIIIIII', b, pos + 4)
        c.tables.setdefault(thash, {})[rid] = (status, b[pos + 32:pos + 32 + size])   # later entries win
        pos += 32 + size
    return c


# ---------- layout inference ----------
def _is_string_col(name: str) -> bool:
    return name.endswith('_lang') or name in ('Name', 'Description')


def _matches(raw, text: str) -> bool:
    if isinstance(raw, str):
        return raw == text
    try:
        want = float(text)
    except ValueError:
        return False
    if isinstance(raw, float):
        return math.isclose(raw, want, rel_tol=1e-5, abs_tol=1e-6)
    return raw == want


def _read(blob: bytes, pos: int, kind: str, size: int):
    if kind == 'str':
        end = blob.find(b'\0', pos)
        if end < 0:
            return None, pos
        return blob[pos:end].decode('utf-8', 'replace'), end + 1
    if pos + size > len(blob):
        return None, pos
    fmt = {'int': _INT, 'uint': _UINT, 'float': {4: '<f'}}[kind][size]
    return struct.unpack_from(fmt, blob, pos)[0], pos + size


CANDIDATES = [('int', 4), ('uint', 4), ('float', 4), ('int', 2), ('uint', 2), ('int', 1), ('uint', 1),
              ('int', 8), ('uint', 8)]


class _GiveUp(Exception):
    pass


def infer_layout(columns: list[str], samples: list[tuple[bytes, dict]], min_agree: float = 0.97,
                 max_steps: int | None = None) -> list[tuple]:
    """Find (column, kind, size) for every column but ID, so that decoding the sample blobs reproduces the CSV.

    Depth-first over columns in table order. At each column every width that agrees with >= min_agree of the
    samples is a candidate; a column that is 0 in almost every record fits several widths, so candidates are
    ranked by agreement on the records where the value isn't 0, then by the usual 4-byte width. The layout
    must end exactly at the end of the blobs. Fields that still disagree where they're non-zero (the binary
    order can differ from the table's, e.g. PageID/LockID) are reported as unreliable by field_reliability().

    A right layout is found in about one step per column. When a late column fits no width (the server changed it on
    more than 1 - min_agree of the records), the search would try every combination of the many columns before it
    that fit several widths: practically forever. So it gives up after max_steps (default 10 per column) and raises.
    """
    cols = [c for c in columns if c != 'ID']
    n = len(samples)
    limit = max_steps if max_steps is not None else 10 * len(cols) + 100
    steps = 0

    def solve(i: int, offsets: list[int]):
        nonlocal steps
        steps += 1
        if steps > limit:
            raise _GiveUp
        if i == len(cols):
            ok = sum(1 for (blob, _), off in zip(samples, offsets) if off == len(blob))
            return [] if ok >= min_agree * n else None
        col = cols[i]
        cands = [('str', 0)] if _is_string_col(col) else CANDIDATES
        scored = []
        for rank, (kind, size) in enumerate(cands):
            new_offsets, agree, agree_nz, nz = [], 0, 0, 0
            for (blob, row), off in zip(samples, offsets):
                raw, nxt = _read(blob, off, kind, size)
                new_offsets.append(nxt)
                text = row.get(col, '')
                hit = raw is not None and _matches(raw, text)
                agree += hit
                if _nonzero(text):
                    nz += 1
                    agree_nz += hit
            if agree >= min_agree * n:
                scored.append((-(agree_nz / nz if nz else 1.0), -agree, rank, kind, size, new_offsets))
        for *_, kind, size, new_offsets in sorted(scored, key=lambda t: t[:3]):
            rest = solve(i + 1, new_offsets)
            if rest is not None:
                return [(col, kind, size)] + rest
        return None

    import sys
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, len(cols) * 4 + 100))
    try:
        layout = solve(0, [0] * n)
    except _GiveUp:
        raise ValueError(f'could not infer a record layout that reproduces the client table within {limit} steps '
                         f'(a column the server changed on many items, or a new record format)') from None
    finally:
        sys.setrecursionlimit(old)
    if layout is None:
        raise ValueError('could not infer a record layout that reproduces the client table')
    return layout


def _nonzero(text: str) -> bool:
    try:
        return float(text) != 0
    except ValueError:
        return bool(text)


def decode(blob: bytes, layout: list[tuple]) -> dict | None:
    out, pos = {}, 0
    for col, kind, size in layout:
        raw, pos = _read(blob, pos, kind, size)
        if raw is None:
            return None
        out[col] = raw
    return out if pos == len(blob) else None


FIT_WHOLE = 0.97     # share of the records in both that must decode to exactly their length
FIT_FIELDS = 0.98    # share of their fields that must decode to the client table's value (build 71346: 99.9%; a
                     # misplaced field turns every field after it into other bytes)


@dataclass
class Fit:
    whole: float = 0.0      # records in both that decode to exactly their length
    exact: float = 0.0      # records in both whose every field equals the client table (the server changes the rest)
    fields: float = 0.0     # fields of those records that equal the client table

    @property
    def ok(self) -> bool:
        """A layout fits by structure and by field. Not by whole records: the server may change one field on many
        items (build 71346: RequiredLevel on 105 of 1,906), which says nothing about where the fields are."""
        return self.whole >= FIT_WHOLE and self.fields >= FIT_FIELDS


def fit(layout: list[tuple], overlap: list[tuple[bytes, dict]]) -> Fit:
    whole = exact = same = cells = 0
    for blob, row in overlap:
        dec = decode(blob, layout)
        cells += len(layout)
        if dec is None:
            continue
        whole += 1
        ok = sum(1 for c, raw in dec.items() if _matches(raw, row.get(c, '')))
        same += ok
        exact += ok == len(dec)
    n = len(overlap)
    return Fit(whole / n, exact / n, same / cells) if n and cells else Fit()


def table_rows(csv_path: Path) -> tuple[list[str], dict[int, dict]]:
    with open(csv_path, encoding='utf-8', newline='') as fh:
        r = csv.DictReader(fh)
        rows = {int(row['ID']): row for row in r}
        return list(r.fieldnames or []), rows


def field_reliability(layout, overlap: list[tuple[bytes, dict]]) -> dict[str, tuple[int, int]]:
    """column -> (records where the client value isn't 0, of those how many decode to it)."""
    stats = {c: [0, 0] for c, _, _ in layout}
    for blob, row in overlap:
        dec = decode(blob, layout)
        if dec is None:
            continue
        for c, raw in dec.items():
            if _nonzero(row.get(c, '')):
                stats[c][0] += 1
                stats[c][1] += _matches(raw, row.get(c, ''))
    return {c: (nz, ok) for c, (nz, ok) in stats.items()}


@dataclass
class HotfixItems:
    rows: dict[int, dict] = field(default_factory=dict)      # item id -> decoded ItemSparse columns (reliable only)
    layout: list = field(default_factory=list)
    agreement: float = 0.0          # share of overlapping records whose decode reproduces the client table exactly
    field_agreement: float = 0.0    # share of the overlapping records' fields that do
    fits: bool = False              # the layout fits (Fit.ok): every check on the page relies on it
    shared: int = 0                 # records in both the cache and the client table
    layout_source: str = ''         # where the layout came from, in words
    new_items: int = 0
    updated_items: int = 0
    changed_fields: dict[str, int] = field(default_factory=dict)   # column -> how many shipped items the server changed
    unreliable: list[str] = field(default_factory=list)              # columns not trusted (left out of rows)
    cache_build: int = 0
    inferred: bool = False          # True if the layout was inferred on this load (else the saved one was verified)


UNRELIABLE_NZ = 0.9


def _saved_layout(path) -> tuple[list[tuple] | None, int | None]:
    try:
        saved = json.loads(Path(path).read_text(encoding='utf-8'))
        return [tuple(x) for x in saved.get('layout', [])] or None, saved.get('build')
    except (OSError, ValueError, TypeError, AttributeError):
        return None, None


def load_item_hotfixes(cache_path: Path, csv_path: Path, layout_file: Path | None = None,
                       sample_size: int = 2000, earlier_layouts=()) -> HotfixItems:
    """earlier_layouts: other layout files to try, in order (earlier builds' newest first, then SEED_LAYOUT), before
    inferring one: the record format rarely changes between builds, and inferring is the slow, fragile part."""
    cache = read_cache(cache_path)
    recs = {rid: data for rid, (status, data) in cache.tables.get(TABLE_HASH['ItemSparse'], {}).items()
            if status == VALID and data}
    columns, client = table_rows(csv_path)
    overlap_ids = sorted(i for i in recs if i in client)
    overlap = [(recs[i], client[i]) for i in overlap_ids]
    out = HotfixItems(cache_build=cache.build, shared=len(overlap))
    layout = checked = None
    tried = ([(layout_file, None)] if layout_file else []) + [(p, 'carried') for p in earlier_layouts if p]
    for path, how in tried:
        lay, build = _saved_layout(path)
        if not lay or [c for c, _, _ in lay] != [c for c in columns if c != 'ID']:
            continue                    # missing, damaged, or for other columns
        f = fit(lay, overlap)
        if f.ok:
            layout, checked = lay, f
            out.layout_source = ('saved for this build' if how is None else
                                 f'carried over from client build {build}' if build else 'the seed in the repository')
            break
    if layout is None:                  # nothing saved fits (the record format changed): infer one
        step = max(1, len(overlap) // sample_size)
        layout = infer_layout(columns, overlap[::step])
        checked, out.inferred, out.layout_source = fit(layout, overlap), True, 'inferred from this cache'
    if layout_file and out.layout_source != 'saved for this build':
        Path(layout_file).write_text(json.dumps({'layout': layout, 'build': cache.build,
                                                 'source': out.layout_source}), encoding='utf-8')
    out.layout = layout
    out.agreement, out.field_agreement, out.fits = checked.exact, checked.fields, checked.ok
    rel = field_reliability(layout, overlap)
    changed = {}
    for blob, row in overlap:
        dec = decode(blob, layout)
        for c, raw in (dec or {}).items():
            if not _matches(raw, row.get(c, '')):
                changed[c] = changed.get(c, 0) + 1
    # Unreliable: wrong where the client value isn't 0, or "changed" on more records than it is ever non-zero
    # (a mostly-zero field reading other bytes, e.g. LockID on letters, rather than real server changes).
    out.unreliable = sorted(c for c, (nz, ok) in rel.items()
                            if (nz >= 3 and ok / nz < UNRELIABLE_NZ) or changed.get(c, 0) >= max(5, nz + 1))
    out.changed_fields = {c: k for c, k in sorted(changed.items(), key=lambda kv: -kv[1]) if c not in out.unreliable}
    for i, blob in recs.items():
        dec = decode(blob, layout)
        if dec is not None:
            out.rows[i] = {c: v for c, v in dec.items() if c not in out.unreliable}
    out.new_items = sum(1 for i in out.rows if i not in client)
    out.updated_items = sum(1 for i in out.rows if i in client)
    return out
