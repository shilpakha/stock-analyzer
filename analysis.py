"""Pure calculations: no network and no UI."""
import math

import pandas as pd

TRADING_DAYS = 252
CHECK_NAMES = ["ROE", "Debt/equity", "Revenue growth", "Profit growth", "P/E", "vs 200-day", "RSI"]
DEFAULT_LIMITS = {"roe": 15, "debt": 1.0, "revenue": 10, "profit": 10, "pe": 25, "rsi": [30, 70]}
MIN_CHECKS = 4  # fewer known results than this is too little to rank on


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index with Wilder's smoothing."""
    change = close.diff()
    smooth = dict(alpha=1 / period, min_periods=period, adjust=False)
    gain = change.clip(lower=0).ewm(**smooth).mean()
    loss = (-change.clip(upper=0)).ewm(**smooth).mean()
    # A flat series has no gains or losses, so its RSI stays undefined.
    return 100 * gain / (gain + loss)


def add_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    df = prices.copy()
    df["SMA50"] = df["Close"].rolling(50).mean()
    df["SMA200"] = df["Close"].rolling(200).mean()
    df["RSI"] = rsi(df["Close"])
    return df


def risk_return(close: pd.Series) -> dict:
    """Annualised return and volatility, and the worst fall from a peak (%)."""
    days = (close.index[-1] - close.index[0]).days if len(close) else 0
    if days <= 0:
        return {"cagr": None, "volatility": None, "max_drawdown": None}
    growth = close.iloc[-1] / close.iloc[0]
    return {
        # Annualising less than a year would exaggerate short moves.
        "cagr": (growth ** (365.25 / days) - 1) * 100 if days >= 360 else None,
        "volatility": close.pct_change().std() * math.sqrt(TRADING_DAYS) * 100,
        "max_drawdown": (close / close.cummax() - 1).min() * 100,
    }


def growth_rate(values: pd.Series) -> float | None:
    """Compound yearly growth (%). Undefined when either end is not positive."""
    values = values.dropna()
    if len(values) < 2 or values.iloc[0] <= 0 or values.iloc[-1] <= 0:
        return None
    return ((values.iloc[-1] / values.iloc[0]) ** (1 / (len(values) - 1)) - 1) * 100


def rebase(closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Put several shares on one scale: 100 at their first common date."""
    df = pd.DataFrame(closes).sort_index().ffill().dropna()
    return df if df.empty else df / df.iloc[0] * 100


def number(value) -> float | None:
    """Yahoo sometimes sends None, 'Infinity' or NaN; treat them all as missing."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def measure(info: dict, prices: pd.DataFrame, results: pd.DataFrame) -> list[dict]:
    """The figure behind each check, before any limit is applied."""
    measures = []

    def add(area, short, value, loss=False):
        measures.append({"area": area, "short": short, "number": number(value), "loss": loss})

    roe = number(info.get("returnOnEquity"))
    add("Quality", "ROE", None if roe is None else roe * 100)
    # Lenders borrow as their business, so this rule does not suit them.
    if info.get("sector") != "Financial Services":
        debt = number(info.get("debtToEquity"))  # Yahoo sends a percentage
        add("Quality", "Debt/equity", None if debt is None else debt / 100)
    add("Growth", "Revenue growth", growth_rate(results["Revenue"]))
    add("Growth", "Profit growth", growth_rate(results["Net profit"]),
        loss=len(results) > 0 and bool(results["Net profit"].iloc[-1] <= 0))
    add("Valuation", "P/E", info.get("trailingPE"),
        loss=(number(info.get("trailingEps")) or 0) < 0)
    last = prices.iloc[-1]
    add("Trend", "vs 200-day", (last["Close"] / last["SMA200"] - 1) * 100)
    add("Trend", "RSI", last["RSI"])
    return measures


def judge(measures: list[dict], limits: dict = DEFAULT_LIMITS) -> list[dict]:
    """Apply the limits. passed is None when the data is missing."""
    low, high = limits["rsi"]
    rules = {  # short name: (rule, test, unit)
        "ROE": (f"Return on equity is at least {limits['roe']:g}%", lambda v: v >= limits["roe"], "%"),
        "Debt/equity": (f"Debt is up to {limits['debt']:g} times equity", lambda v: v <= limits["debt"], ""),
        "Revenue growth": (f"Revenue grew at least {limits['revenue']:g}% a year",
                           lambda v: v >= limits["revenue"], "%"),
        "Profit growth": (f"Net profit grew at least {limits['profit']:g}% a year",
                          lambda v: v >= limits["profit"], "%"),
        "P/E": (f"Price is up to {limits['pe']:g} times earnings (P/E)", lambda v: 0 < v <= limits["pe"], ""),
        "vs 200-day": ("Price is above its 200-day average", lambda v: v > 0, "%"),
        "RSI": (f"RSI is between {low:g} and {high:g}", lambda v: low <= v <= high, ""),
    }
    checks = []
    for m in measures:
        rule, test, unit = rules[m["short"]]
        value = m["number"]
        # P/E and growth are undefined for a loss, but a loss is a fail, not a gap.
        missing, failed = ("Loss", False) if m["loss"] else ("No data", None)
        checks.append({**m, "rule": rule,
                       "value": missing if value is None else f"{value:,.1f}{unit}",
                       "passed": failed if value is None else bool(test(value))})
    return checks


def score(checks: list[dict]) -> tuple[int, int]:
    """(checks passed, checks that had data)"""
    known = [c["passed"] for c in checks if c["passed"] is not None]
    return sum(known), len(known)


def rank(companies: pd.DataFrame, checks: dict[str, list[dict]]) -> pd.DataFrame:
    """One row per checked company, best first. Too little data goes last, unranked."""
    rows = []
    for company in companies.to_dict("records"):
        results = checks.get(company["Symbol"])
        if results is None:
            continue
        passed, known = score(results)
        numbers = {c["short"]: c["number"] for c in results}
        rows.append({
            **company,
            "Score": passed / known * 100 if known >= MIN_CHECKS else None,
            "Passed": f"{passed} of {known}",
            "Failed": ", ".join(c["short"] for c in results if c["passed"] is False),
            "No data": ", ".join(c["short"] for c in results if c["passed"] is None),
            **{name: numbers.get(name) for name in CHECK_NAMES},
            "_passed": passed,
        })
    df = pd.DataFrame(rows)
    df[["Score", *CHECK_NAMES]] = df[["Score", *CHECK_NAMES]].astype(float)
    df = df.sort_values(["Score", "_passed", "ROE"], ascending=False, na_position="last")
    order = pd.Series(range(1, len(df) + 1), index=df.index, dtype="Int64")
    df.insert(0, "Rank", order.where(df["Score"].notna()))
    return df.drop(columns="_passed").reset_index(drop=True)
