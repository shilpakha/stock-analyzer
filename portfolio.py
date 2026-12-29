"""Portfolio calculations: no network and no UI.

A purchase is {symbol, name, quantity, price, date}. A quote is
{price, previous, date, currency, sector}.
"""
import pandas as pd


def holdings(purchases: list[dict], quotes: dict[str, dict]) -> pd.DataFrame:
    """One row per company with a quote, largest value first."""
    rows = {}
    for p in purchases:
        q = quotes.get(p["symbol"])
        if q is None:
            continue
        row = rows.setdefault(p["symbol"], {
            "Company": p["name"], "Symbol": p["symbol"], "Sector": q["sector"],
            "Currency": q["currency"], "Quantity": 0.0, "Price": q["price"],
            "Invested": 0.0, "Day change": 0.0})
        row["Quantity"] += p["quantity"]
        row["Invested"] += p["quantity"] * p["price"]
        # Shares bought on the latest trading day only moved since you bought them.
        bought_today = pd.Timestamp(p["date"]) >= q["date"]
        row["Day change"] += p["quantity"] * (q["price"] - (p["price"] if bought_today else q["previous"]))
    df = pd.DataFrame(list(rows.values()))
    if df.empty:
        return df
    df["Average cost"] = df["Invested"] / df["Quantity"]
    df["Value"] = df["Quantity"] * df["Price"]
    df["Profit"] = df["Value"] - df["Invested"]
    df["Profit %"] = df["Profit"] / df["Invested"] * 100
    df["Share %"] = df["Value"] / df.groupby("Currency")["Value"].transform("sum") * 100
    return df.sort_values("Value", ascending=False).reset_index(drop=True)


def totals(table: pd.DataFrame) -> dict:
    invested, value, day = (table[c].sum() for c in ("Invested", "Value", "Day change"))
    before = value - day
    return {"invested": invested, "value": value, "profit": value - invested,
            "profit_pct": (value / invested - 1) * 100,
            "day": day, "day_pct": day / before * 100 if before else 0.0}


def against_index(purchases: list[dict], quotes: dict, index: pd.Series) -> dict | None:
    """What the same money, put into the index on the same dates, would be worth now.

    Purchases older than the index data are left out of both sides.
    """
    invested = value = index_value = 0.0
    left_out = 0
    for p in purchases:
        if p["symbol"] not in quotes:
            continue
        before = index[index.index <= pd.Timestamp(p["date"])]
        if before.empty:
            left_out += 1
            continue
        cost = p["quantity"] * p["price"]
        invested += cost
        value += p["quantity"] * quotes[p["symbol"]]["price"]
        index_value += cost * index.iloc[-1] / before.iloc[-1]
    if not invested:
        return None
    return {"index_value": index_value, "index_pct": (index_value / invested - 1) * 100,
            "own_pct": (value / invested - 1) * 100, "left_out": left_out}
