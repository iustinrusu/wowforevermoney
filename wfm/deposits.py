"""AH deposits on Forever, as your own game client states them (checklist B3; the user's decision of 2026-12-10, "Yes, as
proposed": `docs/plans/uncounted-costs.md`).

What a listing's deposit costs in Forever is in the game's code, not in any file the app can read. Forever's own
AuctionHouse table (wago.tools, build 1.60.1.71346) gives the faction auction houses "deposit rate 5" and a 5% cut. Its
numbers are the same as Classic Era's and retail's, whose listing times differ, so the rate alone doesn't give the
deposit. TSM asks the game each time. So does ForeverMoneyBridge 1.6.12: whenever the auction house opens, it asks
the game for the deposit on each kind of item in your bags at each listing time, along with what a vendor pays for
one, and saves it (ForeverMoneyBridgeDB.ahDeposits). This module turns those measurements into a rule: the deposit as
a share of the vendor price at each listing time, and the least a listing costs. A measured item keeps its own
number. Nothing is assumed: until the game has given a deposit, `fit` returns None and no deposit is counted
anywhere (the page says "not measured yet").

How it is used (pricing.lost_deposits): the deposit comes back when a listing sells and is lost when it expires or
is cancelled. With TSM's sale rate r (the share of listings that sell), a sale takes 1/r listings on average (at
most 5, as in the time estimate). So every sale costs about deposit x (1/r - 1) in deposits lost on the listings
that didn't sell.

ForeverMoneyBridge also saves each "Auction successful" mail (ahInvoices): the sale price, the deposit that came
back and the AH's cut. `invoices` sums them up for Data health. They show whether Forever refunds the deposit on a
sale and what its cut really is.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

HOURS = {1: 2, 2: 8, 3: 24}      # Forever's listing times by the game's duration 1, 2, 3 (TSM's Forever code)
LISTING_HOURS = (2, 8, 24)
DEFAULT_HOURS = 24               # setting ah_listing_hours: the longest, the most likely to sell
MIN_VENDOR = 100                 # vendor prices under 1s are too coarse for a share (deposits are whole coppers)
AGREE = 0.02                     # a measured item agrees with the rule within 2% (or 1c of rounding)


@dataclass
class Rule:
    shares: dict[int, float]     # listing hours -> deposit for one as a share of what a vendor pays for one
    minimum: int                 # copper: the least a listing cost among the measured items (0: none seen)
    items: int                   # items measured at that auction house
    used: int                    # of them, those with a vendor price of 1s or more (the shares rest on them)
    agree: float                 # share of the measured items whose deposit the rule gives within AGREE
    stacks: int                  # stacks measured
    stacks_agree: float | None   # of them, the share where the rule gives the stack's deposit (within AGREE)
    measured: dict[int, dict[int, int]] = field(default_factory=dict)   # item -> hours -> deposit for one
    npc: int | None = None       # the auction house's NPC
    newest: int = 0              # when the newest measurement was made (unix time)
    builds: tuple = ()           # game builds the measurements were made on
    other_houses: dict = field(default_factory=dict)   # npc -> items measured at another auction house
    misses: list = field(default_factory=list)          # (item, hours, the game's deposit, the rule's) that differ

    def deposit(self, iid: int, vendor_each: int, hours: int, qty: float = 1) -> int:
        """What listing qty of the item for `hours` costs: its own measurement when there is one, else the rule."""
        own = (self.measured.get(iid) or {}).get(hours)
        if own is not None:
            return int(round(own * qty))
        share = self.shares.get(hours)
        if share is None:
            return 0
        return max(self.minimum, int(vendor_each * qty * share))

    def to_dict(self) -> dict:
        return {'shares': self.shares, 'minimum': self.minimum, 'items': self.items, 'used': self.used,
                'agree': round(self.agree, 3), 'stacks': self.stacks,
                'stacks_agree': None if self.stacks_agree is None else round(self.stacks_agree, 3),
                'npc': self.npc, 'newest': self.newest, 'builds': list(self.builds),
                'other_houses': {str(k): v for k, v in self.other_houses.items()},
                'misses': [list(m) for m in self.misses]}


def _by_duration(v) -> dict[int, int]:
    """{duration (1-3): copper} from the saved table: a Lua array comes back as a list, one with gaps as a dict."""
    if isinstance(v, list):
        v = {i: x for i, x in enumerate(v, 1)}
    if not isinstance(v, dict):
        return {}
    return {int(k): int(x) for k, x in v.items() if str(k).isdigit() and int(k) in HOURS and isinstance(x, (int, float))}


def _records(saved) -> dict[int, dict]:
    if isinstance(saved, list):
        saved = {i: r for i, r in enumerate(saved, 1)}
    out = {}
    for k, r in (saved or {}).items():
        try:
            iid = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(r, dict) and _by_duration(r.get('d')):
            out[iid] = r
    return out


def _close(predicted: float, actual: int) -> bool:
    return abs(predicted - actual) <= max(1.0, AGREE * actual)


def fit(saved) -> Rule | None:
    """The deposit rule from ForeverMoneyBridgeDB.ahDeposits: per listing time, the median of deposit / vendor price
    over the items a vendor pays 1s or more for, measured at the auction house you measured most at. None when the
    game has given no deposit yet."""
    recs = _records(saved)
    if not recs:
        return None
    houses: dict = {}
    for iid, r in recs.items():
        houses.setdefault(r.get('npc'), {})[iid] = r
    # the auction house with the most measurements (the newest on a tie): Blackwater's rate is 5 times a faction one's
    npc = max(houses, key=lambda h: (len(houses[h]), max(int(r.get('t') or 0) for r in houses[h].values())))
    mine = houses[npc]
    measured = {iid: {HOURS[d]: c for d, c in _by_duration(r.get('d')).items()} for iid, r in mine.items()}
    shares = {}
    for hours in LISTING_HOURS:
        ratios = [m[hours] / int(mine[iid]['s']) for iid, m in measured.items()
                  if hours in m and int(mine[iid].get('s') or 0) >= MIN_VENDOR]
        if ratios:
            shares[hours] = statistics.median(ratios)
    # the least a listing costs: seen only on items the share would charge under a copper (a vendor pays nothing or
    # next to nothing for them); 1c on Forever since 17 Nov 2026 (Icy Veins), but only the game's answer counts here
    minimum = min((c for iid, m in measured.items() for h, c in m.items()
                   if h in shares and int(mine[iid].get('s') or 0) * shares[h] < 1), default=0)
    used = sum(1 for r in mine.values() if int(r.get('s') or 0) >= MIN_VENDOR)
    checks = [(iid, h, m[h], max(minimum, int(r.get('s') or 0) * shares[h]))
              for iid, m in measured.items() for r in [mine[iid]] for h in m if h in shares]
    misses = [(iid, h, actual, int(predicted)) for iid, h, actual, predicted in checks if not _close(predicted, actual)]
    agree = (len(checks) - len(misses)) / len(checks) if checks else 0.0
    # a stack: the rule for the whole stack (not one's rounded deposit x the count) against the game's figure
    stack_checks = []
    for iid, r in mine.items():
        n, each = int(r.get('n') or 0), int(r.get('s') or 0)
        if n > 1 and each >= MIN_VENDOR:
            many = _by_duration(r.get('dn'))
            stack_checks += [_close(max(minimum, each * n * shares[HOURS[d]]), c) for d, c in many.items()
                             if HOURS[d] in shares]
    return Rule(shares=shares, minimum=int(minimum), items=len(mine), used=used, agree=agree,
                stacks=sum(1 for r in mine.values() if int(r.get('n') or 0) > 1),
                stacks_agree=(sum(stack_checks) / len(stack_checks)) if stack_checks else None,
                measured=measured, npc=npc if isinstance(npc, int) else None,
                newest=max(int(r.get('t') or 0) for r in mine.values()),
                builds=tuple(sorted({str(r.get('v')) for r in mine.values() if r.get('v')})),
                other_houses={h: len(v) for h, v in houses.items() if h != npc}, misses=misses[:20])


def invoices(saved, name_to_id: dict[str, int] | None = None, vendor_of=None) -> dict:
    """What the "Auction successful" mails say (ForeverMoneyBridgeDB.ahInvoices): sales seen, how many came with the
    deposit back, and the cut as a share of the sale price (median). vendor_of(item id) gives what a vendor pays for
    one: then also the deposit refunded as a share of the vendor price (the listing time isn't in the mail)."""
    rows = [r for r in (saved.values() if isinstance(saved, dict) else saved or []) if isinstance(r, dict)]
    sales = [r for r in rows if int(r.get('bid') or 0) > 0]
    cuts = [int(r.get('cut') or 0) / int(r['bid']) for r in sales]
    shares = []
    for r in sales:
        iid = (name_to_id or {}).get(r.get('item'))
        each = vendor_of(iid) if (iid and vendor_of) else 0
        if each and int(r.get('dep') or 0) > 0:
            shares.append(int(r['dep']) / (each * max(1, int(r.get('n') or 1))))
    return {'sales': len(sales), 'deposit_back': sum(1 for r in sales if int(r.get('dep') or 0) > 0),
            'cut': round(statistics.median(cuts), 4) if cuts else None,
            'deposit_share': round(statistics.median(shares), 4) if shares else None,
            'newest': max((int(r.get('t') or 0) for r in sales), default=0)}
