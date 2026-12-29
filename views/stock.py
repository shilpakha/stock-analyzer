import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analysis
import data

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
PERIODS = {"6 months": 6, "1 year": 12, "3 years": 36, "5 years": 60}
MAX_COMPARE = 4

# Caching keeps the app quick and avoids hitting Yahoo's rate limits.
search = st.cache_data(ttl="1d", show_spinner=False)(data.search)
price_history = st.cache_data(ttl="15m", show_spinner=False)(data.price_history)
company_info = st.cache_data(ttl="1h", show_spinner=False)(data.company_info)
annual_results = st.cache_data(ttl="1d", show_spinner=False)(data.annual_results)


def fmt(value, suffix="", digits=1):
    value = analysis.number(value)
    return "–" if value is None else f"{value:,.{digits}f}{suffix}"


def scale_for(currency):
    return (1e7, "crore") if currency == "INR" else (1e9, "billion")


def style(fig, height, title):
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15, color=INK)),
        height=height, margin=dict(l=65, r=15, t=70, b=35),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        font=dict(family="system-ui, Segoe UI, sans-serif", color=MUTED),
        hovermode="x unified", barcornerradius=4,
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, tickformat=",")
    return fig


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, theme=None)


def line(df, column, name, color):
    return go.Scatter(x=df.index, y=df[column], name=name, mode="lines",
                      line=dict(color=color, width=2),
                      hovertemplate="%{y:,.2f}")


def since(df, months):
    return df[df.index >= df.index[-1] - pd.DateOffset(months=months)]


def overview(info, prices, view, currency):
    last, prev = prices["Close"].iloc[-1], prices["Close"].iloc[-2]
    unit, unit_name = scale_for(currency)
    cap, roe = analysis.number(info.get("marketCap")), analysis.number(info.get("returnOnEquity"))
    stats = analysis.risk_return(view["Close"])

    row = st.columns(5)
    row[0].metric(f"Price ({currency})", fmt(last, digits=2), f"{(last / prev - 1) * 100:.2f}%")
    row[1].metric(f"Market cap ({currency} {unit_name})", fmt(cap and cap / unit, digits=0))
    row[2].metric("P/E", fmt(info.get("trailingPE")))
    row[3].metric("Return on equity", fmt(None if roe is None else roe * 100, "%"))
    row[4].metric("Dividend yield", fmt(info.get("dividendYield"), "%", 2))

    fig = go.Figure([line(view, "Close", "Price", BLUE),
                     line(view, "SMA50", "50-day average", ORANGE),
                     line(view, "SMA200", "200-day average", AQUA)])
    show(style(fig, 420, f"Price, adjusted for splits and dividends ({currency})"))

    fig = go.Figure([line(view, "RSI", "RSI", BLUE)])
    fig.add_hrect(y0=30, y1=70, fillcolor="#efefef", opacity=0.6, line_width=0, layer="below")
    fig.update_yaxes(range=[0, 100], tickvals=[0, 30, 50, 70, 100])
    show(style(fig, 230, "RSI (14 days): above 70 is often called overbought, below 30 oversold"))

    row = st.columns(3)
    row[0].metric("Yearly return over period", fmt(stats["cagr"], "%"),
                  help="Compound yearly rate. Shown only for periods of a year or more.")
    row[1].metric("Volatility (yearly)", fmt(stats["volatility"], "%"))
    row[2].metric("Largest fall from a peak", fmt(stats["max_drawdown"], "%"))
    with st.expander("Price table"):
        st.dataframe(view.iloc[::-1].round(2), width="stretch")


def financials(info, results):
    if results.empty:
        st.info("Yahoo Finance has no annual results for this one.")
        return
    # Some companies trade in one currency and report in another (e.g. Infosys).
    currency = info.get("financialCurrency") or info.get("currency", "")
    unit, unit_name = scale_for(currency)
    table = (results / unit).round(1)
    table.index = table.index.strftime("%b %Y")
    # Separate charts: profit would be too small to read on revenue's scale.
    for column, name, color in zip(st.columns(2), ["Revenue", "Net profit"], [BLUE, ORANGE]):
        fig = go.Figure(go.Bar(x=table.index, y=table[name], name=name, width=0.45,
                               marker_color=color, hovertemplate="%{y:,.0f}"))
        fig.update_xaxes(type="category")
        with column:
            show(style(fig, 340, f"{name} by financial year ({currency} {unit_name})"))
            st.metric(f"{name} growth a year", fmt(analysis.growth_rate(results[name]), "%"))
    st.dataframe(table, width="stretch")


def checks(info, prices, results):
    rows = analysis.checklist(info, prices, results)
    known = [r for r in rows if r["passed"] is not None]
    st.metric("Checks passed", f"{sum(r['passed'] for r in known)} of {len(known)}")
    label = {True: "✅ Pass", False: "❌ Fail", None: "➖ No data"}
    st.dataframe(pd.DataFrame([
        {"Area": r["area"], "Check": r["rule"], "Value": r["value"], "Result": label[r["passed"]]}
        for r in rows
    ]), hide_index=True, width="stretch")
    st.caption("General rules of thumb, not a recommendation to buy or sell. "
               "Suitable limits differ by industry; change them in analysis.py.")


def compare(symbol, months):
    text = st.text_input("Compare with (symbols separated by commas)", "^NSEI",
                         help="^NSEI is the Nifty 50. NSE shares end in .NS and BSE shares in .BO.")
    others = [s.strip().upper() for s in text.split(",") if s.strip()]
    symbols = list(dict.fromkeys([symbol, *others]))
    if len(symbols) > MAX_COMPARE:
        st.warning(f"Showing the first {MAX_COMPARE} symbols only.")
        symbols = symbols[:MAX_COMPARE]
    closes = {}
    for s in symbols:
        prices = price_history(s)
        if prices.empty:
            st.warning(f"No prices found for {s}.")
        else:
            closes[s] = since(prices, months)["Close"]
    rebased = analysis.rebase(closes)
    if rebased.empty:
        st.info("These symbols have no dates in common.")
        return
    colors = dict(zip(symbols, [BLUE, ORANGE, AQUA, YELLOW]))
    fig = go.Figure([line(rebased, s, s, colors[s]) for s in rebased])
    show(style(fig, 420, "Growth of 100 invested at the start of the period"))
    st.dataframe(pd.DataFrame({
        s: {"Value of 100 now": rebased[s].iloc[-1],
            "Volatility % (yearly)": analysis.risk_return(c)["volatility"],
            "Largest fall %": analysis.risk_return(c)["max_drawdown"]}
        for s, c in closes.items()
    }).T.round(1), width="stretch")
    st.caption("Each line is in its own currency; exchange rates are not included.")


def main():
    st.title("Stock Analyzer")
    left, middle, right = st.columns([2, 3, 2])
    # The screener sets "query" to open a company here.
    st.session_state.setdefault("query", "Reliance Industries")
    query = left.text_input("Company name or symbol", key="query").strip()
    if not query:
        st.info("Type a company name to begin.")
        return
    matches = search(query)
    if not matches:
        st.warning("No match found. Try the full name, or a symbol such as TCS.NS.")
        return
    names = {m["symbol"]: f"{m['name']} · {m['symbol']} · {m['exchange']}" for m in matches}
    symbol = middle.selectbox("Match", list(names), format_func=names.get)
    months = PERIODS[right.selectbox("Period", list(PERIODS), index=1)]

    with st.spinner("Fetching data…"):
        prices = price_history(symbol)
        if len(prices) < 2:
            st.warning(f"Yahoo Finance has no price history for {symbol}.")
            return
        info = company_info(symbol)
        results = annual_results(symbol)
    prices = analysis.add_indicators(prices)

    st.subheader(info.get("longName") or symbol)
    st.caption(" · ".join(filter(None, [info.get("sector"), info.get("industry"),
                                        f"Prices to {prices.index[-1]:%d %b %Y}"])))
    tabs = st.tabs(["Overview", "Financials", "Checklist", "Compare"])
    with tabs[0]:
        overview(info, prices, since(prices, months), info.get("currency", ""))
    with tabs[1]:
        financials(info, results)
    with tabs[2]:
        checks(info, prices, results)
    with tabs[3]:
        compare(symbol, months)


try:
    main()
except Exception as error:  # Yahoo can fail or rate-limit at any call
    st.error("Something went wrong while loading this page. If Yahoo Finance is "
             "limiting requests, wait a few minutes and reload.")
    st.exception(error)
