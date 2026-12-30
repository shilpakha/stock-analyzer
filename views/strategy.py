import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analysis
import backtest
import cached
import data
import ui
from panels import pick_company

YEARS = {"1 year": 1, "3 years": 3, "5 years": 5, "8 years": 8}


def settings(strategy):
    """The numbers a rule needs, and how many days it needs before it can start."""
    a, b = st.columns(2)
    if strategy == "average":
        days = a.slider("Average over (days)", 20, 250, 200, 10)
        return days, 0, days
    if strategy == "cross":
        short = a.slider("Short average (days)", 5, 100, 50, 5)
        long = b.slider("Long average (days)", 50, 250, 200, 10)
        return short, long, long
    return (a.slider("Buy when RSI falls below", 10, 45, 30),
            b.slider("Sell when RSI rises above", 55, 90, 70), 50)


def main():
    ui.page_header("Strategy test", "See how a simple price rule would have done in the past, "
                   "compared with buying once and holding.")
    symbol, name = pick_company("test", data.DEFAULT_COMPANY)
    left, right = st.columns([3, 1])
    strategy = left.selectbox("Rule", list(backtest.STRATEGIES), format_func=backtest.STRATEGIES.get)
    cost = right.number_input("Cost per trade (%)", 0.0, 5.0, 0.2, 0.05,
                              help="Brokerage, taxes and price slippage on each buy and each sell")
    a, b, warm_up = settings(strategy)
    years = YEARS[st.segmented_control("Test period", list(YEARS), default="5 years", required=True)]
    if not symbol:
        st.info("Choose a company to test.")
        return
    if strategy == "cross" and a >= b:
        st.warning("The short average must cover fewer days than the long one.")
        return

    with st.spinner("Fetching prices…"):
        prices = cached.price_history(symbol, "10y")
    if len(prices) < warm_up + 60:
        st.warning(f"{name} does not have enough price history for this rule.")
        return
    close = prices["Close"]
    asked = close.index[-1] - pd.DateOffset(years=years)
    start = max(asked, close.index[warm_up])
    if start > asked + pd.Timedelta(days=10):
        st.info(f"Prices only allow a test from {start:%d %b %Y}.")
    out = backtest.run(close, backtest.wanted(close, strategy, a, b), start, cost)
    curves = out["curves"]

    colors = ui.colors()["series"]
    fig = go.Figure([
        go.Scatter(x=curves.index, y=curves[c], name=c, mode="lines",
                   line=dict(color=color, width=2), hovertemplate="%{y:,.1f}")
        for c, color in zip(curves, colors)])
    ui.chart_card(fig, 420, f"{name}: growth of 100", "strategy")
    figures = {c: analysis.risk_return(curves[c]) for c in curves}
    percent = lambda value: "–" if value is None else f"{value:,.1f}%"
    st.dataframe(pd.DataFrame({c: {
        "100 became": f"{curves[c].iloc[-1]:,.1f}",
        "Yearly return": percent(f["cagr"]),
        "Largest fall from a peak": percent(f["max_drawdown"]),
        "Buys and sells": str(out["trades"] if c == "Strategy" else 1),
        "Time invested": percent(out["held_pct"] if c == "Strategy" else 100.0),
    } for c, f in figures.items()}).T, width="stretch")
    if not out["trades"]:
        st.info("The rule never bought in this period.")
    st.caption("A signal is acted on at the next day's close. Dividends count as reinvested, and money "
               "earns nothing while out of the market. Tax on gains is not included. Trying many settings "
               "until one looks good usually finds luck, not skill: past results do not predict future ones.")


try:
    main()
except Exception as error:
    st.error("The test could not run. Yahoo Finance may be limiting requests; wait a few minutes and reload.")
    st.exception(error)
