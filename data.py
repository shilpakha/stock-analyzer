"""All network access lives here, so the data source can be swapped later."""
import functools
import time

import pandas as pd
import peewee  # installed with yfinance, which uses it for a small cache on disk
import yfinance as yf

import demo

SOURCE = "Yahoo Finance"
INDEX_SYMBOL, INDEX_NAME = "^NSEI", "Nifty 50"
DEFAULT_COMPANY = "Reliance Industries"

RETRY_WAITS = (0.1, 0.3, 1.0)  # seconds


def retry_cache_errors(fetch):
    """yfinance's disk cache can fail for a moment when several threads use it."""
    @functools.wraps(fetch)
    def wrapper(*args):
        for wait in RETRY_WAITS:
            try:
                return fetch(*args)
            except peewee.OperationalError:
                time.sleep(wait)
        return fetch(*args)
    return wrapper


@retry_cache_errors
def search(query: str) -> list[dict]:
    """Return matching shares and funds as {symbol, name, exchange}."""
    quotes = yf.Search(query, max_results=10, news_count=0).quotes
    matches = [
        {
            "symbol": q["symbol"],
            "name": q.get("longname") or q.get("shortname") or q["symbol"],
            "exchange": q.get("exchDisp") or q.get("exchange", ""),
        }
        for q in quotes
        if q.get("symbol") and q.get("quoteType") in ("EQUITY", "ETF")
    ]
    exact = [m for m in matches if m["symbol"] == query.upper()]
    if exact:
        return exact + [m for m in matches if m not in exact]
    return prefer_nse(matches)


def prefer_nse(matches: list[dict]) -> list[dict]:
    """If the top company is also listed on the NSE, show that listing first."""
    for match in matches:
        if match["symbol"].endswith(".NS") and match["name"] == matches[0]["name"]:
            return [match] + [m for m in matches if m is not match]
    return matches


def nifty(size: int) -> pd.DataFrame:
    """Current Nifty 50, 100, 200 or 500 members from NSE's official list."""
    df = pd.read_csv(f"https://nsearchives.nseindia.com/content/indices/ind_nifty{size}list.csv",
                     storage_options={"User-Agent": "Mozilla/5.0"})
    df = df.rename(columns={"Company Name": "Company"})
    df["Symbol"] = df["Symbol"].str.strip() + ".NS"
    return df[["Company", "Symbol", "Industry"]]


@retry_cache_errors
def price_history(symbol: str, period: str = "5y") -> pd.DataFrame:
    """Daily prices, adjusted for splits and dividends."""
    df = yf.Ticker(symbol).history(period=period, auto_adjust=True)
    if df.empty:
        return df
    df = df.dropna(subset=["Close"])
    # Plain dates let shares from different exchanges be lined up.
    df.index = df.index.tz_localize(None).normalize()
    return df[["Open", "High", "Low", "Close", "Volume"]]


@retry_cache_errors
def company_info(symbol: str) -> dict:
    return yf.Ticker(symbol).info or {}


@retry_cache_errors
def annual_results(symbol: str) -> pd.DataFrame:
    """Annual revenue and net profit, oldest year first."""
    return tidy_results(yf.Ticker(symbol).income_stmt)


def tidy_results(stmt: pd.DataFrame) -> pd.DataFrame:
    # Banks have no "Total Revenue" row; Yahoo calls it "Operating Revenue".
    revenue = "Total Revenue" if "Total Revenue" in stmt.index else "Operating Revenue"
    rows = {revenue: "Revenue", "Net Income": "Net profit"}
    if not set(rows) <= set(stmt.index):
        return pd.DataFrame(columns=list(rows.values()))
    df = stmt.loc[list(rows)].T.rename(columns=rows).sort_index()
    return df.apply(pd.to_numeric).dropna()


@retry_cache_errors
def quarterly_results(symbol: str) -> pd.DataFrame:
    """Quarterly revenue and net profit, oldest first. Often has gaps for Indian companies."""
    return tidy_results(yf.Ticker(symbol).quarterly_income_stmt)


@retry_cache_errors
def cash_flow(symbol: str) -> pd.DataFrame:
    """Yearly cash from operations and free cash flow, oldest first."""
    stmt = yf.Ticker(symbol).cashflow
    rows = {"Operating Cash Flow": "Cash from operations", "Free Cash Flow": "Free cash flow"}
    if not set(rows) <= set(stmt.index):
        return pd.DataFrame(columns=list(rows.values()))
    return stmt.loc[list(rows)].T.rename(columns=rows).sort_index().apply(pd.to_numeric).dropna()


@retry_cache_errors
def dividends_by_year(symbol: str) -> pd.Series:
    """Dividends per share added up by calendar year, for the last ten years."""
    paid = yf.Ticker(symbol).dividends
    if paid.empty:
        return pd.Series(dtype=float)
    yearly = paid.groupby(paid.index.year).sum()
    this_year = pd.Timestamp.today().year
    # Years without a dividend count as zero instead of vanishing from the chart.
    return yearly.reindex(range(max(yearly.index[0], this_year - 9), this_year + 1), fill_value=0.0)


@retry_cache_errors
def plain_close(symbol: str) -> pd.Series:
    """Five years of closing prices, adjusted for splits but not for dividends."""
    close = yf.Ticker(symbol).history(period="5y", auto_adjust=False)["Close"].dropna()
    close.index = close.index.tz_localize(None).normalize()
    return close


@retry_cache_errors
def yearly_eps(symbol: str, price_currency: str, results_currency: str) -> pd.Series:
    """Diluted earnings per share by year end, in the currency of the share price."""
    stmt = yf.Ticker(symbol).income_stmt
    if "Diluted EPS" not in stmt.index:
        return pd.Series(dtype=float)
    eps = pd.to_numeric(stmt.loc["Diluted EPS"]).dropna().sort_index()
    if results_currency and results_currency != price_currency and len(eps):
        rate = plain_close(f"{results_currency}{price_currency}=X")
        # Each year's earnings are converted at that year end's exchange rate.
        eps = eps * [rate[rate.index <= day].iloc[-1] if (rate.index <= day).any() else float("nan")
                     for day in eps.index]
    return eps.dropna()


@retry_cache_errors
def peers(symbol: str, industry: str, exchange: str) -> pd.DataFrame:
    """The largest companies in the same industry on the same exchange."""
    query = yf.EquityQuery("and", [
        yf.EquityQuery("eq", ["exchange", exchange]),
        yf.EquityQuery("eq", ["industry", industry.replace(" - ", "\u2014")])])
    quotes = yf.screen(query, sortField="intradaymarketcap", sortAsc=False, size=8)["quotes"]
    return pd.DataFrame([{"Company": q.get("longName") or q.get("shortName") or q["symbol"],
                          "Symbol": q["symbol"], "Market cap": q.get("marketCap")}
                         for q in quotes if q["symbol"] != symbol][:6],
                        columns=["Company", "Symbol", "Market cap"])


if demo.ON:  # the public demo replaces everything above, so it never uses the network
    from sample_data import (  # noqa: F401
        DEFAULT_COMPANY, INDEX_NAME, INDEX_SYMBOL, SOURCE, annual_results, cash_flow, company_info,
        dividends_by_year, nifty, peers, plain_close, price_history, quarterly_results, search, yearly_eps)
