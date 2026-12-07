"""TSM's disenchant table: what an item of a kind gives when disenchanted, as TradeSkillMaster estimates it.

The user chose it (2026-12-07, "Tsm") over ForeverRecipes' WoW Classic table for every item whose Wowhead Forever page
has no Disenchanting counts. Read from the user's own TSM install, never copied into this repo (TSM's files are "All
Rights Reserved"), and re-read when TSM updates:

- `TradeSkillMaster/LibTSMData/Destroy/Disenchant.lua`, its `DATA.Forever` section: per material, rows of (armor or
  weapon, quality, item level from-to, chance, min, max, amount a disenchant). TSM picks, for each material, the first
  row matching the item's class, quality and item level (LibTSMService Conversions.GetDisenchantTargetItemSourceInfo)
  and values a disenchant as the sum of amount x price. Checked 2026-12-07 (TSM v4.15.12): the Forever section is
  TSM's Classic (Vanilla) one plus a few rows for blue items of item level 5-19, so it is an estimate, not counted
  results; on 11 green weapons of item level 56-60 Wowhead's Forever counts (315 disenchants) gave about 12% more
  Greater Eternal Essence than it says.
- `TradeSkillMaster/LibTSMData/Item/NonDisenchantable.lua`: items that can't be disenchanted. TSM's other rules
  (ItemInfo.IsDisenchantable): quality green to epic, armour or a weapon, not a shirt or tabard.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

TABLE = ('TradeSkillMaster', 'LibTSMData', 'Destroy', 'Disenchant.lua')
EXCLUDED = ('TradeSkillMaster', 'LibTSMData', 'Item', 'NonDisenchantable.lua')
CLASSES = {'ARMOR': 4, 'WEAPON': 2}           # TSM's ITEM_CLASSES -> item class id (PROFESSION: retail only)
NOT_DE_SLOTS = {4, 19}                        # inventory types: shirt, tabard (TSM: IsInventorySlotDisenchantable)

_MAT = re.compile(r'\["i:(\d+)"\]\s*=\s*\{')
_ROW = re.compile(r'class\s*=\s*Disenchant\.ITEM_CLASSES\.(\w+),\s*quality\s*=\s*(\d+),\s*minItemLevel\s*=\s*(\d+),'
                  r'\s*maxItemLevel\s*=\s*(\d+),\s*matRate\s*=\s*([\d.]+),\s*minAmount\s*=\s*(\d+),\s*maxAmount\s*='
                  r'\s*(\d+),\s*amountOfMats\s*=\s*([\d.]+)')


@dataclass
class TsmDisenchant:
    rows: list = field(default_factory=list)       # (material, class id, quality, min level, max level, chance, min,
    excluded: set = field(default_factory=set)     #  max, amount a disenchant), in TSM's order
    materials: int = 0


def files(addons: Path) -> list[Path]:
    return [addons.joinpath(*TABLE), addons.joinpath(*EXCLUDED)]


def parse(text: str) -> list[tuple]:
    """The rows of the DATA.Forever section (TSM's other sections are other game versions)."""
    start = text.find('DATA.Forever = {')
    if start < 0:
        return []
    end = text.find('\nDATA.', start + 1)
    section = text[start:end if end > 0 else len(text)]
    rows, mat = [], None
    for line in section.splitlines():
        m = _MAT.search(line)
        if m:
            mat = int(m.group(1))
            continue
        m = _ROW.search(line)
        if m and mat and m.group(1) in CLASSES:
            _, q, lo, hi, rate, mn, mx, amount = m.groups()
            rows.append((mat, CLASSES[m.group(1)], int(q), int(lo), int(hi), float(rate), int(mn), int(mx),
                         float(amount)))
    return rows


def parse_excluded(text: str) -> set[int]:
    return {int(i) for i in re.findall(r'\["i:(\d+)"\]\s*=\s*true', text)}


def load(addons: Path) -> TsmDisenchant | None:
    table, excluded = files(addons)
    if not table.exists():
        return None
    rows = parse(table.read_text(encoding='utf-8', errors='replace'))
    if not rows:
        return None
    ex = parse_excluded(excluded.read_text(encoding='utf-8', errors='replace')) if excluded.exists() else set()
    return TsmDisenchant(rows=rows, excluded=ex, materials=len({r[0] for r in rows}))


def disenchantable(td: TsmDisenchant | None, iid: int, class_id: int, quality: int, inventory_type: int | None = None) -> bool:
    """TSM's rules: green to epic armour or weapons, not a shirt or tabard, not on its list of exceptions."""
    return bool(td) and class_id in CLASSES.values() and 2 <= quality <= 4 and iid not in td.excluded \
        and inventory_type not in NOT_DE_SLOTS


def materials(td: TsmDisenchant | None, iid: int, class_id: int, quality: int, item_level: int,
              inventory_type: int | None = None) -> list[tuple]:
    """[(material, chance, min, max, amount a disenchant)] as TSM works it out: for each material, its first row
    matching the item's class, quality and item level. Empty when TSM says the item can't be disenchanted."""
    if not disenchantable(td, iid, class_id, quality, inventory_type):
        return []
    out, seen = [], set()
    for mat, cls, q, lo, hi, rate, mn, mx, amount in td.rows:
        if mat in seen or cls != class_id or q != quality or not lo <= item_level <= hi:
            continue
        seen.add(mat)
        out.append((mat, rate, mn, mx, amount))
    return out
