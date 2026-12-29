"""All network access lives here, so the data source can be swapped later."""
import functools
import time

import pandas as pd
import peewee  # installed with yfinance, which uses it for a small cache on disk
import yfinance as yf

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


def nifty50() -> pd.DataFrame:
    """Current Nifty 50 members from NSE's official list."""
    df = pd.read_csv("https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
                     storage_options={"User-Agent": "Mozilla/5.0"})
    df = df.rename(columns={"Company Name": "Company"})
    df["Symbol"] = df["Symbol"].str.strip() + ".NS"
    return df[["Company", "Symbol", "Industry"]]


@retry_cache_errors
def price_history(symbol: str) -> pd.DataFrame:
    """Five years of daily prices, adjusted for splits and dividends."""
    df = yf.Ticker(symbol).history(period="5y", auto_adjust=True)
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
