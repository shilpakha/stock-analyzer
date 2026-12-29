"""Pure calculations: no network and no UI."""
import math

import pandas as pd

TRADING_DAYS = 252
CHECK_NAMES = ["ROE", "Debt/equity", "Revenue growth", "Profit growth", "P/E", "vs 200-day", "RSI"]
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


def checklist(info: dict, prices: pd.DataFrame, results: pd.DataFrame) -> list[dict]:
    """Simple rules of thumb. passed is None when the data is missing."""
    checks = []

    def add(area, short, rule, value, test, unit="", loss=False):
        value = number(value)
        # P/E and growth are undefined for a loss, but a loss is a fail, not a gap.
        missing, failed = ("Loss", False) if loss else ("No data", None)
        checks.append({
            "area": area,
            "short": short,
            "number": value,
            "rule": rule,
            "value": missing if value is None else f"{value:,.1f}{unit}",
            "passed": failed if value is None else bool(test(value)),
        })

    roe = number(info.get("returnOnEquity"))
    add("Quality", "ROE", "Return on equity is at least 15%",
        None if roe is None else roe * 100, lambda v: v >= 15, "%")
    # Lenders borrow as their business, so this rule does not suit them.
    if info.get("sector") != "Financial Services":
        debt = number(info.get("debtToEquity"))  # Yahoo sends a percentage
        add("Quality", "Debt/equity", "Debt is no more than equity (ratio up to 1)",
            None if debt is None else debt / 100, lambda v: v <= 1)
    add("Growth", "Revenue growth", "Revenue grew at least 10% a year",
        growth_rate(results["Revenue"]), lambda v: v >= 10, "%")
    add("Growth", "Profit growth", "Net profit grew at least 10% a year",
        growth_rate(results["Net profit"]), lambda v: v >= 10, "%",
        loss=len(results) > 0 and results["Net profit"].iloc[-1] <= 0)
    add("Valuation", "P/E", "Price is up to 25 times earnings (P/E)",
        info.get("trailingPE"), lambda v: 0 < v <= 25,
        loss=(number(info.get("trailingEps")) or 0) < 0)
    last = prices.iloc[-1]
    add("Trend", "vs 200-day", "Price is above its 200-day average",
        (last["Close"] / last["SMA200"] - 1) * 100, lambda v: v > 0, "%")
    add("Trend", "RSI", "RSI is between 30 and 70",
        last["RSI"], lambda v: 30 <= v <= 70)
    return checks


def rank(companies: pd.DataFrame, checks: dict[str, list[dict]]) -> pd.DataFrame:
    """One row per checked company, best first. Too little data goes last, unranked."""
    rows = []
    for company in companies.to_dict("records"):
        results = checks.get(company["Symbol"])
        if results is None:
            continue
        known = [c for c in results if c["passed"] is not None]
        passed = sum(c["passed"] for c in known)
        numbers = {c["short"]: c["number"] for c in results}
        rows.append({
            **company,
            "Score": passed / len(known) * 100 if len(known) >= MIN_CHECKS else None,
            "Passed": f"{passed} of {len(known)}",
            "Failed": ", ".join(c["short"] for c in known if not c["passed"]),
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
