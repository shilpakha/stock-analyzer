"""Strategy testing on past prices: no network and no UI."""
import pandas as pd

import analysis

STRATEGIES = {
    "average": "Hold while the price is above its average",
    "cross": "Hold while a short average is above a long average",
    "rsi": "Buy when RSI is low, sell when it is high",
}


def wanted(close: pd.Series, strategy: str, a: float, b: float = 0) -> pd.Series:
    """Whether the rule wants to hold the stock, judged at each day's close."""
    if strategy == "average":
        return close > close.rolling(int(a)).mean()
    if strategy == "cross":
        return close.rolling(int(a)).mean() > close.rolling(int(b)).mean()
    rsi = analysis.rsi(close)
    signal = pd.Series(float("nan"), index=close.index)
    signal[rsi < a] = 1.0
    signal[rsi > b] = 0.0
    return signal.ffill().fillna(0) > 0


def run(close: pd.Series, want: pd.Series, start, cost: float) -> dict:
    """Compare the rule with buying and holding. cost is % of value per buy or sell.

    A signal seen at one close is traded at the next close, so no result
    depends on a price that was not yet known.
    """
    held = want.shift(1, fill_value=False)[close.index >= start].astype(float)  # after each close's trade
    price = close[close.index >= start]
    returns = price.pct_change().fillna(0) * held.shift(1, fill_value=0.0)
    trades = held.diff().fillna(held.iloc[0]).abs()
    growth = (1 + returns) * (1 - trades * cost / 100)
    hold = price / price.iloc[0] * (1 - cost / 100)
    curves = pd.DataFrame({"Strategy": 100 * growth.cumprod(), "Buy and hold": 100 * hold})
    return {"curves": curves, "trades": int(trades.sum()), "held_pct": held.mean() * 100}
