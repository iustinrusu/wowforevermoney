"""Price helpers: what an item costs to buy and what it realistically sells for. All values in copper.

TSM field meanings (support.tradeskillmaster.com price-source docs):
  minBuyout          lowest listing on the realm at the last scan
  numAuctions        listings on the realm at the last scan (missing = none listed)
  marketValue        realm 14-day weighted average of *listings* (not sales)
  marketValueRecent  realm market value from the latest scan only
  historical         realm 60-day average of marketValue
  regionMarketValue  average of marketValue over every realm in the region
  regionHistorical   60-day average of regionMarketValue
  regionSale         average *sale* price in the region, from TSM users' accounting data
  regionSoldPerDay   units sold per day in the region, TSM-tracked (relative liquidity, not an exact count)
  regionSalePercent  share of listings that sell, 0..1
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Quote:
    value: int            # copper per unit
    source: str           # where the number came from
    flags: tuple = ()


def listed(p: dict | None) -> bool:
    return bool(p) and p.get('numAuctions', 0) > 0 and p.get('minBuyout', 0) > 0


def ah_buy(p: dict | None) -> Quote | None:
    """What buying one unit on your realm's AH costs."""
    if not p:
        return None
    if listed(p):
        return Quote(int(p['minBuyout']), 'lowest listing')
    if p.get('marketValue'):
        return Quote(int(p['marketValue']), 'market value (none listed now)', ('none_listed',))
    if p.get('regionMarketValue'):
        return Quote(int(p['regionMarketValue']), 'region market value', ('no_realm_data',))
    return None


SALE_BASES = ('realm', 'lower', 'min_buyout', 'actual_sales')
ODD_LISTINGS, ODD_LOW, ODD_HIGH = 3, 0.5, 2.0    # few listings outside half..double the recent average: looks off
WALL = 3.0       # lowest listing over 3x the region's average sale price: nobody pays it, value at actual sales
SALE_OUTLIER = 3.0   # nothing listed and the region's sale average over 3x its listing average: freak sales


def usual_sale(p: dict | None) -> int:
    """The region's average sale price, or 0 when it is freak sales: over SALE_OUTLIER x the region listing average
    (sales normally average below listings: median 0.66x, 99% under 1.6x on 2026-11-14). Every use of TSM's
    regionSale goes through here."""
    sale = int((p or {}).get('regionSale') or 0)
    listing_avg = max(int((p or {}).get('regionMarketValue') or 0), int((p or {}).get('regionHistorical') or 0))
    return 0 if sale and listing_avg and sale > SALE_OUTLIER * listing_avg else sale


def ah_sell(p: dict | None, basis: str = 'min_buyout') -> Quote | None:
    """The price you'd sell one unit for on your realm's AH (before the AH cut).

    basis 'realm' (the default, the user's choice 2026-11-15: "I play on a realm, not on the region"): your realm's
    lowest listing, what you'd list at. Region data only says how fast it sells: a listing far above what sells in the
    region keeps its price but is flagged (listed_far_above_sales, sells_lower) and kept out of Top picks. Nothing
    listed: the realm's listing average first, then the region's sale and listing averages.
    basis 'lower' (the user's choice 2026-11-14 until 2026-11-15): the lower of the current lowest buyout and the item's
    usual sale price (region average): what you can count on. List above the lowest listing and you are undercut;
    count on more than buyers usually pay and 119 of 703 crafts and flips "made a profit" that was a loss.
    basis 'min_buyout': the current lowest buyout, which is what you'd list at (the user's choice until 2026-11-14).
    basis 'actual_sales' (most conservative): never above the realm's usual listing price or the region's
    average *sale* price, since listings can sit unsold (Raw Winter Squid: lowest 3.80s, sells for ~2.50s).

    Nothing listed: there's no lowest buyout to match, so the average sale price is used, never the realm's
    listing average alone (a Hand Axe "worth" 2.5g by listings really sells for ~6.65s).
    """
    if not p:
        return None
    flags = []
    sale = usual_sale(p)
    freak = bool(p.get('regionSale')) and not sale
    if listed(p):
        value, source = int(p['minBuyout']), 'lowest listing'
        mv = int(p.get('marketValue') or 0)
        if mv and p.get('numAuctions', 0) <= ODD_LISTINGS and not (ODD_LOW * mv <= value <= ODD_HIGH * mv):
            # one or two odd listings (a cheap dump that will be bought out, or a greedy price) aren't the market:
            # use the realm's recent average until more listings confirm the new price
            value, source = mv, 'realm market value (lowest listing looks off)'
            flags.append('price_looks_off')
        if basis == 'actual_sales' and mv and mv < value:
            value, source = mv, 'realm market value'
        if sale and value > WALL * sale and basis == 'realm':
            flags.append('listed_far_above_sales')      # realm prices: a warning, not a different price
        elif sale and value > WALL * sale:
            # A wall of listings far above anything that sells is not a price (Short Staff: 10 listings at 10g,
            # sells for 1s 90c, which made a 9g "flip"). The lowest listing is only a sale price if things sell near it.
            value, source = sale, 'average sale price (region): every listing is far above what it sells for'
            flags.append('listed_far_above_sales')
        if basis == 'lower' and sale and sale < value:
            value, source = sale, 'usual sale price (region average): below the lowest listing'
    else:
        flags.append('none_listed')
        # A sale average far above every listing is a few freak sales on a rarely traded item (Masterwork Target
        # Dummy: 642g sale average, listed at 11g 25s, which made a 608g "craft"): usual_sale() drops it, and the item
        # is valued at what it is listed for.
        options = [(int(v), s) for v, s in ((sale, 'average sale price (region, actual sales)'),
                                            (p.get('marketValue'), 'realm market value'),
                                            (p.get('regionMarketValue'), 'region market value')) if v]
        if not options:
            return None
        if not sale and not p.get('marketValue'):
            flags.append('no_realm_data')
        if freak:
            flags.append('sale_price_outlier')
        if basis == 'realm' and p.get('marketValue'):
            value, source = int(p['marketValue']), 'realm market value (none listed now)'
        else:
            value, source = options[0] if sale else min(options)
    if sale and sale < 0.7 * value:
        flags.append('sells_lower')       # listed well above what it actually sells for: it may sit unsold
    if basis == 'actual_sales' and sale and sale < value:
        value, source = sale, 'average sale price (region, actual sales)'
    if not p.get('regionSoldPerDay'):
        flags.append('no_sales_data')
    region = p.get('regionMarketValue', 0)
    if listed(p) and region and p['minBuyout'] > 2.5 * region:
        flags.append('above_region')
    return Quote(value, source, tuple(flags))


def proceeds(quote: Quote | None, ah_cut: float) -> int:
    return int(quote.value * (1 - ah_cut)) if quote else 0


def sold_per_day(p: dict | None) -> float:
    return float(p.get('regionSoldPerDay', 0)) if p else 0.0


def sale_rate(p: dict | None) -> float:
    return float(p.get('regionSalePercent', 0)) if p else 0.0


# How easily something sells on the AH. TSM gives region-wide sales (all Forever EU realms), the share of listings
# that sell, and how many are listed on your realm. Your realm sells at most the region's volume, so
# "days of supply" = realm listings / region sold per day is a floor on how long the stock already listed takes to go.
HARD_SOLD_PER_DAY = 1.0     # under 1 sold a day in the whole region
HARD_SALE_RATE = 0.10       # under 1 in 10 listings sells (Poached Sunscale Salmon: 6%)
HARD_DAYS = 10.0            # over 10 days of the region's sales already listed on your realm (Turtle Scale Breastplate: 12)
SLOW_SALE_RATE = 0.25       # under 1 in 4 listings sells: expect to relist and pay deposits again
CROWDED_DAYS = 3.0          # over 3 days of the region's sales listed on your realm: expect undercutting and waiting


def liquidity(p: dict | None, min_sold_per_day: float = 0.0) -> dict:
    """How well an item sells: region sold/day, sale rate, realm listings, days of supply, and flags.

    'hard_to_sell' (kept out of suggestions), 'slow_to_sell' and 'crowded' (ranked lower), 'no_sales_data'.
    """
    p = p or {}
    spd = float(p.get('regionSoldPerDay') or 0)
    rate = p.get('regionSalePercent')
    listed_now = int(p.get('numAuctions') or 0)
    days = listed_now / spd if spd > 0 else None
    flags, why = [], []
    if spd <= 0:
        flags.append('no_sales_data')
        why.append('no recorded sales')
    else:
        if spd < max(HARD_SOLD_PER_DAY, min_sold_per_day):
            why.append(f'only {spd:.1f} sold a day in the whole region')
        if rate is not None and rate < HARD_SALE_RATE:
            why.append(f'only {rate:.0%} of listings sell')
        if days is not None and days > HARD_DAYS:
            why.append(f'{listed_now} listed on your realm, {days:.0f} days of the region\'s sales')
        if why:
            flags.append('hard_to_sell')
        else:
            if rate is not None and rate < SLOW_SALE_RATE:
                flags.append('slow_to_sell')
                why.append(f'{rate:.0%} of listings sell')
            if days is not None and days > CROWDED_DAYS:
                flags.append('crowded')
                why.append(f'{listed_now} listed on your realm, {days:.1f} days of the region\'s sales')
    return {'sold_per_day': spd, 'sale_rate': rate, 'listed': listed_now, 'days_of_supply': days,
            'flags': flags, 'why': '; '.join(why)}


MAX_LISTINGS_PER_SALE = 5.0     # at most 5 listings a sale (a sale rate of 20% or less); under 10% is "hard to sell"
NO_RATE = 0.5                   # no sale rate recorded: taken as 1 in 2 (as the time estimate does)


def listings_per_sale(rate) -> float:
    """How many times you list an item, on average, until it sells: 1 / TSM's sale rate (the share of listings that
    sell), at most 5. Used for the time a craft takes (reposts) and the deposits lost on listings that don't sell."""
    rate = rate if rate else NO_RATE
    return min(MAX_LISTINGS_PER_SALE, 1 / max(1 / MAX_LISTINGS_PER_SALE, float(rate)))


def lost_deposits(deposit_each: int, rate) -> int:
    """Copper lost to deposits for each one sold on the AH (checklist B3, the user's decision of 2026-12-10). A deposit
    comes back when its listing sells and is lost when it expires or is cancelled, so a sale costs the deposits of
    the listings before it that didn't sell: deposit x (listings a sale - 1)."""
    if not deposit_each:
        return 0
    return int(round(deposit_each * (listings_per_sale(rate) - 1)))


BULK_CHEAP = 0.15   # TSM's market value is the average of the cheapest 15-30% of listings; 15% = the steeper end


def bulk_unit(lowest: int, recent_avg: int, listed: int, units: float) -> dict:
    """The average price of `units` bought on the AH at once (checklist B3, an estimate; the user's decision of
    2026-12-10). TSM gives only the lowest listing, how many listings there are (not units: a listing can be a stack)
    and its market value from the last scan, the average of the cheapest 15-30% of the listings. Taken as prices
    rising in a straight line through the cheapest 15% of the listings, which then average exactly TSM's number:
    buying a share f of that stretch costs lowest + (average - lowest) x f on average. Each listing is taken as one
    unit, the steep end: real listings are often stacks, so the true cost lies between the lowest listing and this.
    Beyond the cheapest 15% (deep: True) the price is unknown, and TSM's average is a floor."""
    if units <= 1 or not lowest or not listed or not recent_avg or recent_avg <= lowest:
        return {'each': int(lowest or 0), 'deep': False, 'share': 0.0}
    f = units / (BULK_CHEAP * listed)
    return {'each': int(round(lowest + (recent_avg - lowest) * min(1.0, f))), 'deep': f > 1, 'share': round(f, 3)}


def roi(profit, cost) -> float | None:
    """Return on investment (the user, 2026-11-27): profit (after the AH cut) as a share of the gold put in up front.
    0.5 = 50%: every 1g you put in comes back as 1g 50s. None when nothing is paid up front (no return to measure).
    Counted, as in the profits (checklist B3, 2026-12-10): deposits lost on listings that don't sell (once the game has
    told us the deposit) and buying several of an ingredient (an estimate). Not counted: a recipe's own price (a
    one-off: the row says when it pays back), a tool you keep (a Salt Shaker), and how long a sale takes (a row's
    "sales a day" says that)."""
    if profit is None or cost is None or cost <= 0:
        return None
    return round(profit / cost, 4)


def fmt_money(copper: float) -> str:
    sign = '-' if copper < 0 else ''
    c = int(round(abs(copper)))
    g, s, c = c // 10000, (c // 100) % 100, c % 100
    parts = []
    if g:
        parts.append(f'{g}g')
    if s or g:
        parts.append(f'{s}s')
    parts.append(f'{c}c')
    return sign + ' '.join(parts)
