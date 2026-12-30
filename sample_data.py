"""Made-up companies for the public demo, with the same functions as data.py. No network.

Every figure comes from fixed random seeds, so all visitors see the same companies and past
prices stay the same as new days are added. Profits, prices and P/E agree with each other.
"""
import datetime as dt
import functools
import zlib
from typing import NamedTuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SOURCE = "The sample data"
INDEX_SYMBOL, INDEX_NAME = "MARKET.DEMO", "sample market index"
DEFAULT_COMPANY = "KITE.DEMO"
START = pd.Timestamp("2012-01-02")
ANCHOR = pd.Timestamp("2026-01-01")  # the date that the figures below describe
CRORE = 1e7


class Company(NamedTuple):
    name: str
    symbol: str
    eps: float      # yearly earnings per share; a loss is negative
    pe: float       # usual P/E; for a loss, the price divided by the size of the loss
    growth: float   # yearly profit growth, %
    sales: float    # yearly revenue growth, %
    margin: float   # net profit as % of revenue
    roe: float      # %
    debt: float     # % of equity
    payout: float   # share of profit paid as dividends
    shares: float   # crore


INDUSTRIES = {
    ("Financial Services", "Banks"): [
        Company("Paper Lantern Bank", "LANTERN.DEMO", 62, 17, 15, 13, 24, 17, 0, .2, 210),
        Company("Seven Bridges Bank", "BRIDGES.DEMO", 41, 12, 9, 11, 19, 13, 0, .25, 160),
        Company("Clay Pot Finance", "CLAYPOT.DEMO", 88, 26, 21, 19, 27, 20, 0, .1, 62),
        Company("Old Banyan Bank", "BANYAN.DEMO", 18, 8, 4, 7, 12, 9, 0, .3, 340),
        Company("Morning Ferry Finance", "FERRY.DEMO", 27, 19, 16, 15, 22, 16, 0, .15, 75)],
    ("Technology", "Software"): [
        Company("Blue Kite Software", "KITE.DEMO", 54, 27, 14, 12, 21, 29, 6, .4, 145),
        Company("Quiet Robot Systems", "ROBOT.DEMO", 23, 44, 23, 24, 15, 22, 2, .1, 58),
        Company("Long Table Digital", "TABLE.DEMO", 71, 21, 8, 7, 17, 25, 10, .5, 96),
        Company("Copper Fox Networks", "FOX.DEMO", -9, 38, 5, 18, 8, -11, 64, 0, 40),
        Company("Tiny Harbour Tech", "HARBOUR.DEMO", 36, 24, 11, 13, 14, 19, 18, .3, 33)],
    ("Consumer Defensive", "Packaged Foods"): [
        Company("Tin Kettle Foods", "KETTLE.DEMO", 33, 48, 11, 10, 16, 31, 8, .6, 88),
        Company("Purple Mango Foods", "MANGO.DEMO", 19, 35, 13, 14, 9, 21, 32, .3, 52),
        Company("Slow Spoon Kitchen", "SPOON.DEMO", 8, 29, 3, 6, 5, 11, 71, .2, 47),
        Company("Seventh Biscuit", "BISCUIT.DEMO", 96, 52, 12, 11, 14, 38, 22, .7, 24),
        Company("Rain Barrel Drinks", "BARREL.DEMO", 14, 41, 18, 20, 11, 23, 41, .1, 66)],
    ("Healthcare", "Drug Manufacturers"): [
        Company("Green Thermometer Pharma", "THERMO.DEMO", 58, 28, 15, 11, 18, 19, 14, .2, 70),
        Company("Silver Moth Labs", "MOTH.DEMO", 31, 22, 7, 8, 13, 14, 38, .25, 44),
        Company("Second Opinion Pharma", "OPINION.DEMO", 104, 33, 17, 14, 20, 24, 9, .2, 27),
        Company("Glass Beaker Medicines", "BEAKER.DEMO", 12, 18, 2, 5, 7, 8, 96, .1, 81),
        Company("Daybreak Remedies", "DAYBREAK.DEMO", 45, 25, 12, 12, 15, 18, 27, .3, 36)],
    ("Industrials", "Machinery"): [
        Company("Iron Pigeon Works", "PIGEON.DEMO", 77, 31, 19, 16, 12, 21, 24, .25, 54),
        Company("Red Lever Machines", "LEVER.DEMO", 29, 20, 10, 9, 8, 15, 58, .3, 63),
        Company("Third Gear Tools", "GEAR.DEMO", 16, 14, 1, 4, 6, 9, 132, .2, 39),
        Company("Patient Crane Engineering", "CRANE.DEMO", 49, 24, 13, 15, 7, 17, 110, .15, 112),
        Company("Brass Whistle Motors", "WHISTLE.DEMO", 120, 23, 14, 12, 10, 20, 30, .35, 31)],
    ("Utilities", "Power"): [
        Company("Windmill Lane Power", "WINDMILL.DEMO", 11, 36, 20, 22, 13, 12, 185, .05, 190),
        Company("Still River Energy", "RIVER.DEMO", 26, 11, 6, 5, 14, 13, 142, .5, 370),
        Company("Candle Hill Electric", "CANDLE.DEMO", 34, 15, 9, 8, 12, 15, 88, .4, 128),
        Company("Two Suns Solar", "SUNS.DEMO", 7, 46, 27, 30, 10, 11, 205, 0, 84),
        Company("Northern Lamp Grid", "LAMP.DEMO", 21, 13, 7, 6, 28, 18, 125, .6, 410)],
}
COMPANIES = {c.symbol: (c, sector, industry) for (sector, industry), group in INDUSTRIES.items() for c in group}


def _random(*key):
    return np.random.default_rng(zlib.crc32("|".join(map(str, key)).encode()))


def _today() -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.now(ZoneInfo("Asia/Kolkata")).date())


def _years(days):
    return (days - ANCHOR).days / 365.25


@functools.lru_cache(maxsize=100)
def _wander(key, count, daily):
    """A random walk that is slowly pulled back to zero, so prices do not drift away from profits."""
    steps = _random(key).normal(0, daily, count)
    out, level = np.empty(count), 0.0
    for i, step in enumerate(steps):
        level = level * 0.996 + step
        out[i] = level
    return out


@functools.lru_cache(maxsize=200)
def _close(symbol: str, today: pd.Timestamp) -> pd.Series:
    days = pd.bdate_range(START, today)
    market = _wander("market", len(days), 0.008)
    if symbol == INDEX_SYMBOL:
        return pd.Series(24000 * np.exp(0.11 * _years(days) + market), index=days)
    c = COMPANIES[symbol][0]
    trend = abs(c.eps) * c.pe * np.exp(np.log1p(c.growth / 100) * _years(days))
    return pd.Series(trend * np.exp(market + _wander(symbol, len(days), 0.013)), index=days).round(2)


@functools.lru_cache(maxsize=200)
def _quarters(symbol: str, today: pd.Timestamp) -> pd.DataFrame:
    """Earnings and revenue per share for every published quarter, oldest first."""
    c = COMPANIES[symbol][0]
    # Results are published 45 days after a quarter ends.
    ends = pd.date_range(START, today - pd.Timedelta(days=45), freq="QE-MAR")
    luck = np.array([_random(symbol, f"{day:%Y-%m}").normal(0, 1, 2) for day in ends])
    middle = _years(ends) - 0.125
    revenue = abs(c.eps) / (c.margin / 100) / 4 * np.exp(np.log1p(c.sales / 100) * middle)
    eps = c.eps / 4 * np.exp(np.log1p(c.growth / 100) * middle)
    return pd.DataFrame({"revenue": revenue * (1 + 0.02 * luck[:, 0]), "eps": eps * (1 + 0.06 * luck[:, 1])},
                        index=ends)


@functools.lru_cache(maxsize=200)
def _full_years(symbol, today) -> pd.DataFrame:
    """Years ending in March for which all four quarters are published."""
    quarters = _quarters(symbol, today)
    groups = quarters.groupby(quarters.index.year + (quarters.index.month > 3))
    years = groups.sum()[groups.size() == 4]
    years.index = pd.to_datetime([f"{year}-03-31" for year in years.index])
    return years


@functools.lru_cache(maxsize=200)
def _dividends(symbol, today) -> pd.Series:
    """Paid each August from the profit of the year that ended in March."""
    c = COMPANIES[symbol][0]
    paid = (_full_years(symbol, today)["eps"].clip(lower=0) * c.payout).round(1)
    paid.index = paid.index + pd.DateOffset(months=5)
    return paid[(paid.index <= today) & (paid > 0)]


def search(query: str) -> list[dict]:
    query = query.strip().lower()
    return [{"symbol": s, "name": c.name, "exchange": "Sample"} for s, (c, _, industry) in COMPANIES.items()
            if query in f"{s} {c.name} {industry}".lower()]


def nifty(size: int = 0) -> pd.DataFrame:
    """All the sample companies. The size only matters for the real index lists."""
    return pd.DataFrame([{"Company": c.name, "Symbol": s, "Industry": industry}
                         for s, (c, _, industry) in COMPANIES.items()])


def price_history(symbol: str, period: str = "5y") -> pd.DataFrame:
    columns = ["Open", "High", "Low", "Close", "Volume"]
    if symbol not in COMPANIES and symbol != INDEX_SYMBOL:
        return pd.DataFrame(columns=columns)
    today = _today()
    close = _close(symbol, today)
    if symbol in COMPANIES:  # like Yahoo's prices, lower earlier prices by the dividends paid since
        paid, factor = _dividends(symbol, today), np.ones(len(close))
        for place, amount in zip(close.index.searchsorted(paid.index), paid):
            factor[:place] *= 1 - amount / close.iloc[place - 1]
        close = close * factor
    noise = np.abs(_random(symbol, "range").normal(0, 0.006, (len(close), 2)))
    opening = close.shift(1).fillna(close.iloc[0])
    df = pd.DataFrame({
        "Open": opening, "High": np.maximum(opening, close) * (1 + noise[:, 0]),
        "Low": np.minimum(opening, close) * (1 - noise[:, 1]), "Close": close,
        "Volume": (4e5 * _random(symbol, "volume").lognormal(0, 0.4, len(close))).astype(int)})
    if period != "max":
        df = df[df.index >= df.index[-1] - pd.DateOffset(years=int(period.removesuffix("y")))]
    return df[columns]


def company_info(symbol: str) -> dict:
    if symbol not in COMPANIES:
        return {}
    c, sector, industry = COMPANIES[symbol]
    today = _today()
    close, eps = _close(symbol, today), _quarters(symbol, today)["eps"].iloc[-4:].sum()
    price, year = close.iloc[-1], close[close.index >= today - pd.DateOffset(years=1)]
    paid = _dividends(symbol, today)
    recent = paid[paid.index > today - pd.DateOffset(years=1)].sum()
    return {
        "symbol": symbol, "longName": c.name, "sector": sector, "industry": industry, "exchange": "Sample",
        "currency": "INR", "financialCurrency": "INR", "marketCap": price * c.shares * CRORE,
        "trailingEps": eps, "trailingPE": price / eps if eps > 0 else None,
        "returnOnEquity": c.roe / 100, "debtToEquity": c.debt, "dividendYield": recent / price * 100,
        "fiftyTwoWeekLow": year.min(), "fiftyTwoWeekHigh": year.max()}


def _results(symbol, table) -> pd.DataFrame:
    total = COMPANIES[symbol][0].shares * CRORE
    return pd.DataFrame({"Revenue": table["revenue"] * total, "Net profit": table["eps"] * total})


def annual_results(symbol: str) -> pd.DataFrame:
    return _results(symbol, _full_years(symbol, _today()).iloc[-4:])


def quarterly_results(symbol: str) -> pd.DataFrame:
    return _results(symbol, _quarters(symbol, _today()).iloc[-5:])


def cash_flow(symbol: str) -> pd.DataFrame:
    results = annual_results(symbol)
    luck = [_random(symbol, "cash", day.year).uniform(0.9, 1.15) for day in results.index]
    cash = (results["Net profit"] + results["Revenue"] * 0.04) * luck
    return pd.DataFrame({"Cash from operations": cash, "Free cash flow": cash - results["Revenue"] * 0.05})


def dividends_by_year(symbol: str) -> pd.Series:
    today = _today()
    paid = _dividends(symbol, today)
    if paid.empty:
        return pd.Series(dtype=float)
    return paid.groupby(paid.index.year).sum().reindex(range(today.year - 9, today.year + 1), fill_value=0.0)


def plain_close(symbol: str) -> pd.Series:
    today = _today()
    close = _close(symbol, today)
    return close[close.index >= today - pd.DateOffset(years=5)].copy()


def yearly_eps(symbol: str, price_currency: str = "INR", results_currency: str = "INR") -> pd.Series:
    return _full_years(symbol, _today())["eps"].iloc[-5:]


def peers(symbol: str, industry: str, exchange: str) -> pd.DataFrame:
    rows = [{"Company": c.name, "Symbol": s, "Market cap": company_info(s)["marketCap"]}
            for s, (c, _, group) in COMPANIES.items() if group == industry and s != symbol]
    return pd.DataFrame(rows, columns=["Company", "Symbol", "Market cap"]).sort_values(
        "Market cap", ascending=False, ignore_index=True)


def starting_state() -> dict:
    """What a new visitor sees in the portfolio, watchlist and alerts."""
    today = _today()

    def bought(symbol, quantity, days_ago):
        close = _close(symbol, today)
        close = close[close.index <= today - pd.Timedelta(days=days_ago)]
        return {"symbol": symbol, "name": COMPANIES[symbol][0].name, "quantity": float(quantity),
                "price": float(close.iloc[-1]), "date": close.index[-1].date().isoformat()}

    def alert(symbol, kind, level):
        return {"id": f"start-{symbol}", "symbol": symbol, "name": COMPANIES[symbol][0].name,
                "kind": kind, "level": level}

    price = lambda symbol: float(_close(symbol, today).iloc[-1])
    return {
        "purchases": [bought("KITE.DEMO", 60, 900), bought("LANTERN.DEMO", 90, 720), bought("THERMO.DEMO", 40, 540),
                      bought("RIVER.DEMO", 250, 400), bought("PIGEON.DEMO", 25, 210), bought("KITE.DEMO", 20, 120)],
        "watchlist": [{"symbol": s, "name": COMPANIES[s][0].name} for s in ("ROBOT.DEMO", "KETTLE.DEMO", "CRANE.DEMO")],
        "alerts": [alert("KITE.DEMO", "price_above", round(price("KITE.DEMO") * 0.97)),
                   alert("ROBOT.DEMO", "price_below", round(price("ROBOT.DEMO") * 0.8))],
    }
