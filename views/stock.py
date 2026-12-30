import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analysis
import cached
import data
import demo
import export
import scans
import store
import ui
import valuation
from cached import annual_results, company_info, price_history, search
from panels import limits_panel, sample_names

if not demo.ON:  # the demo has no AI, and this library is slow to load
    import ai

PERIODS = {"6 months": 6, "1 year": 12, "3 years": 36, "5 years": 60}
MAX_COMPARE = 4


def fmt(value, suffix="", digits=1):
    value = analysis.number(value)
    return "–" if value is None else f"{value:,.{digits}f}{suffix}"


def scale_for(currency):
    return (1e7, "crore") if currency == "INR" else (1e9, "billion")


def line(df, column, name, color, **extra):
    return go.Scatter(x=df.index, y=df[column], name=name, mode="lines",
                      line=dict(color=color, width=2), hovertemplate="%{y:,.2f}", **extra)


def since(df, months):
    return df[df.index >= df.index[-1] - pd.DateOffset(months=months)]


def header(symbol, info, prices, currency):
    last, prev = prices["Close"].iloc[-1], prices["Close"].iloc[-2]
    facts = [symbol, info.get("sector"), info.get("industry"), f"Prices to {prices.index[-1]:%d %b %Y}"]
    ui.page_header(info.get("longName") or symbol, " · ".join(filter(None, facts)),
                   ui.price_block(last, currency, (last / prev - 1) * 100))


def key_numbers(info, rows, currency):
    unit, unit_name = scale_for(currency)
    cap, roe = analysis.number(info.get("marketCap")), analysis.number(info.get("returnOnEquity"))
    passed, known = analysis.score(rows)
    ui.stat_strip([
        (f"Market cap ({currency} {unit_name})", fmt(cap and cap / unit, digits=0), ""),
        ("P/E", fmt(info.get("trailingPE")), ""),
        ("Return on equity", fmt(None if roe is None else roe * 100, "%"), ""),
        ("Dividend yield", fmt(info.get("dividendYield"), "%", 2), ""),
        ("Checks passed", str(passed), f"of {known}"),
    ])


def overview(info, prices, view, currency):
    c = ui.colors()
    blue, orange, aqua, _ = c["series"]
    low, high = view["Close"].min(), view["Close"].max()
    pad = (high - low) * 0.08
    fig = go.Figure([line(view, "Close", "Price", blue, fill="tozeroy", fillcolor=c["fill"]),
                     line(view, "SMA50", "50-day average", orange),
                     line(view, "SMA200", "200-day average", aqua)])
    averages = view[["SMA50", "SMA200"]]
    # The fill would otherwise stretch the axis down to zero and flatten the price.
    fig.update_yaxes(range=[min(low, averages.min().min()) - pad, max(high, averages.max().max()) + pad])
    ui.chart_card(fig, 420, f"Price, adjusted for splits and dividends ({currency})", "price")

    year_low, year_high = (analysis.number(info.get(k)) for k in ("fiftyTwoWeekLow", "fiftyTwoWeekHigh"))
    if year_low and year_high:
        with st.container(key="card-range"):
            ui.range_bar(year_low, year_high, prices["Close"].iloc[-1])

    stats = analysis.risk_return(view["Close"])
    ui.stat_strip([
        ("Yearly return over period", fmt(stats["cagr"], "%"),
         "" if stats["cagr"] is not None else "needs a year or more"),
        ("Yearly volatility", fmt(stats["volatility"], "%"), ""),
        ("Largest fall from a peak", fmt(stats["max_drawdown"], "%"), ""),
    ])

    fig = go.Figure([line(view, "RSI", "RSI", blue)])
    fig.add_hrect(y0=30, y1=70, fillcolor="rgba(120,140,160,.12)", line_width=0, layer="below")
    fig.update_yaxes(range=[0, 100], tickvals=[0, 30, 50, 70, 100])
    ui.chart_card(fig, 230, "RSI, 14 days", "rsi")
    st.caption("RSI above 70 is often called overbought, and below 30 oversold.")
    with st.expander("Price table"):
        st.dataframe(view.iloc[::-1].round(2), width="stretch")


def financials(symbol, info, results):
    if results.empty:
        st.info(f"{data.SOURCE} has no annual results for this one.")
        return
    # Some companies trade in one currency and report in another (e.g. Infosys).
    currency = info.get("financialCurrency") or info.get("currency", "")
    unit, unit_name = scale_for(currency)
    table = (results / unit).round(1)
    table.index = table.index.strftime("%b %Y")
    # Separate charts: profit would be too small to read on revenue's scale.
    for column, name, color in zip(st.columns(2), ["Revenue", "Net profit"], ui.colors()["series"]):
        with column:
            ui.bars(table[[name]], f"{name} ({currency} {unit_name})", name.split()[-1].lower(), [color])
    ui.stat_strip([(f"{name} growth a year", fmt(analysis.growth_rate(results[name]), "%"), "")
                   for name in ("Revenue", "Net profit")])
    st.dataframe(table, width="stretch",
                 column_config={n: st.column_config.NumberColumn(format="localized") for n in table})
    quarters(symbol, currency)
    cash_and_dividends(symbol, info, currency)


def quarters(symbol, currency):
    st.subheader("Quarterly results")
    results = cached.quarterly_results(symbol)
    recent = len(results) and results.index[-1] >= pd.Timestamp.today() - pd.Timedelta(days=200)
    if len(results) < 3 or not recent:
        st.info(f"{data.SOURCE} has no recent run of quarterly results for this company.")
        return
    unit, unit_name = scale_for(currency)
    table = (results / unit).round(1)
    table.index = table.index.strftime("%b %Y")
    for column, name, color in zip(st.columns(2), table, ui.colors()["series"]):
        with column:
            ui.bars(table[[name]], f"{name} by quarter ({currency} {unit_name})",
                    f"quarter-{name.split()[-1].lower()}", [color])
    if not demo.ON:
        st.caption("Quarters that Yahoo Finance does not have are left out, so check the dates "
                   "before comparing neighbouring bars.")


def cash_and_dividends(symbol, info, currency):
    st.subheader("Cash flow and dividends")
    unit, unit_name = scale_for(currency)
    colors = ui.colors()["series"]
    left, right = st.columns(2)
    with left:
        cash = cached.cash_flow(symbol)
        if info.get("sector") == "Financial Services":
            st.info("Cash flow is not shown for banks and lenders: customers' deposits and loans "
                    "pass through it, so it says little about the business.")
        elif cash.empty:
            st.info(f"{data.SOURCE} has no cash flow figures for this one.")
        else:
            table = (cash / unit).round(1)
            table.index = table.index.strftime("%b %Y")
            ui.bars(table, f"Cash flow ({currency} {unit_name})", "cash", colors[2:])
            st.caption("Free cash flow is what is left after spending on buildings and equipment.")
    with right:
        paid = cached.dividends_by_year(symbol)
        if not paid.sum():
            st.info("No dividends in the last ten years.")
        else:
            table = paid.to_frame("Dividend")
            table.index = table.index.astype(str)
            ui.bars(table, f"Dividends per share by calendar year ({info.get('currency', '')})",
                    "dividends", colors, "%{y:,.2f}")
            st.caption("Adjusted for later share splits. The current year may not be complete.")


def value_tab(symbol, info, price, currency):
    st.subheader("P/E compared with its own past")
    eps = cached.yearly_eps(symbol, currency, info.get("financialCurrency") or "")
    pe = valuation.pe_history(cached.plain_close(symbol), eps)
    if len(pe) < 250:
        st.info("There are not enough yearly profits to show a P/E history.")
    else:
        s = valuation.pe_summary(pe)
        c = ui.colors()
        fig = go.Figure(go.Scatter(x=pe.index, y=pe, name="P/E", mode="lines",
                                   line=dict(color=c["series"][0], width=2), hovertemplate="%{y:.1f}"))
        fig.add_hline(y=s["median"], line=dict(color=c["muted"], width=1, dash="dash"),
                      annotation=dict(text=f"Middle value {s['median']:.1f}", font=dict(color=c["ink"])),
                      annotation_position="top left")
        ui.chart_card(fig, 330, "Price divided by the latest yearly earnings per share", "pe")
        ui.stat_strip([("P/E now", fmt(s["now"]), ""), ("Middle value", fmt(s["median"]), ""),
                       ("Lowest", fmt(s["low"]), ""), ("Highest", fmt(s["high"]), ""),
                       ("Days with a lower P/E", fmt(s["cheaper_days"], "%", 0), "")])
        st.caption(f"From {pe.index[0]:%b %Y}. Uses full-year earnings from 60 days after each year end, so "
                   "it can differ from the P/E at the top, which uses the last four quarters.")

    st.subheader("Fair value calculator")
    eps_now = analysis.number(info.get("trailingEps"))
    if not eps_now or eps_now <= 0:
        st.info("This calculator needs a company that made a profit over the last four quarters.")
        return
    st.write("Set your own assumptions. The result is only as good as they are.")
    a, b, c, d = st.columns(4)
    usual = round(min(max(pe.median() if len(pe) >= 250 else price / eps_now, 5), 100))
    growth = a.slider("Earnings growth a year", -10, 40, 10, format="%d%%", key=f"growth-{symbol}")
    years = b.slider("Years you would hold", 1, 15, 5, key=f"years-{symbol}")
    exit_pe = c.slider("P/E when you sell", 5, 100, usual, key=f"exit-{symbol}",
                       help="Starts at the middle value of its own past where that is known")
    required = d.slider("Return you want a year", 5, 30, 12, format="%d%%", key=f"required-{symbol}")
    value = valuation.fair_value(eps_now, growth, exit_pe, required, years)
    needed = valuation.growth_needed(price, eps_now, exit_pe, required, years)
    gap = (price / value - 1) * 100
    ui.stat_strip([
        (f"Fair value on these assumptions ({currency})", fmt(value, digits=0), ""),
        (f"Price now ({currency})", fmt(price, digits=0),
         f"{abs(gap):.0f}% {'above' if gap >= 0 else 'below'} that value"),
        ("Growth needed to justify the price", fmt(needed, "%"), "a year"),
    ])
    st.caption(f"Starts from earnings of {currency} {eps_now:,.2f} a share over the last four quarters. "
               "Dividends are left out. A calculation, not a recommendation.")


def open_peer(key, symbols):
    rows = st.session_state[key].selection.rows
    if rows and rows[0] < len(symbols):
        st.session_state["query"] = symbols[rows[0]]


def peers_tab(symbol, info, rows, currency):
    industry, exchange = info.get("industry"), info.get("exchange")
    others = cached.peers(symbol, industry, exchange) if industry and exchange else pd.DataFrame()
    if others.empty:
        st.info(f"{data.SOURCE} lists no similar companies for this one.")
        return
    measured = scans.saved_today(others["Symbol"])
    more, failed = cached.for_each(scans.fetch, [s for s in others["Symbol"] if s not in measured])
    measured |= more
    if failed:
        st.warning(f"Could not load: {', '.join(failed)}.")
    unit, unit_name = scale_for(currency)
    cap = f"Market cap ({unit_name})"
    own = {"Company": info.get("longName") or symbol, "Symbol": symbol, "Market cap": info.get("marketCap")}
    figures = lambda measures: {m["short"]: m["number"] for m in measures}
    table = pd.DataFrame(
        [{**own, **figures(rows)}] +
        [{**p, **figures(measured[p["Symbol"]])} for p in others.to_dict("records") if p["Symbol"] in measured])
    table[cap] = pd.to_numeric(table.pop("Market cap")) / unit
    names = [n for n in analysis.CHECK_NAMES if n in table]
    table[names] = table[names].apply(pd.to_numeric)
    st.write(f"{own['Company']} and the largest companies in **{industry}** on the same exchange. "
             "Select a row to open that company.")
    key = f"peers-{symbol}"
    symbols = list(table["Symbol"])
    st.dataframe(table[["Company", "Symbol", cap, *names]], hide_index=True, width="stretch", key=key,
                 on_select=lambda: open_peer(key, symbols), selection_mode="single-row",
                 column_config={cap: st.column_config.NumberColumn(format="%,.0f"),
                                **{n: st.column_config.NumberColumn(format="%.1f") for n in names}})
    middle = table.iloc[1:][names].median()
    ui.stat_strip([(n, fmt(table[n].iloc[0]), f"others: {fmt(middle[n])}")
                   for n in ("P/E", "ROE") if n in names])
    st.caption("'Others' is the middle value of the other companies. ROE, growth and "
               "'vs 200-day' are percentages.")


def ai_tab(symbol, info, rows, results, prices):
    st.write("Claude can explain this company's strengths and risks in plain language, using only the "
             "figures in this app.")
    st.caption("Claude is a paid service: expect a few US cents for each summary. Only this company's "
               "public figures are sent, never your portfolio. AI can make mistakes, so check the numbers.")
    written = st.session_state.setdefault("ai-summaries", {})
    if st.button("Write again" if symbol in written else "Write summary", icon=":material/auto_awesome:"):
        risk = analysis.risk_return(prices["Close"])
        facts = {
            "company": info.get("longName") or symbol, "sector": info.get("sector"),
            "industry": info.get("industry"), "prices_to": f"{prices.index[-1]:%Y-%m-%d}",
            "price": round(float(prices["Close"].iloc[-1]), 2), "price_currency": info.get("currency"),
            "dividend_yield": info.get("dividendYield"),
            "checklist": [{"rule": r["rule"], "figure": r["value"], "passed": r["passed"]} for r in rows],
            "five_year_price_figures": {k: None if v is None else round(float(v), 1) for k, v in risk.items()},
            "results_currency": info.get("financialCurrency") or info.get("currency"),
            "yearly_results": {f"{day:%b %Y}": {k: float(v) for k, v in row.items()}
                               for day, row in results.iterrows()},
        }
        try:
            with st.spinner("Writing…"):
                written[symbol] = ai.summarise(facts)
        except ai.NotSetUp:
            st.info("AI summaries are not set up on this computer. The README explains how, under "
                    "'AI summaries'. Restart the app afterwards.")
        except ai.SummaryError as error:
            st.error(str(error))
    if symbol in written:
        with st.container(key="card-ai"):
            st.markdown(written[symbol].replace("$", r"\$"))


@st.cache_data(ttl="15m", show_spinner=False)
def excel_file(symbol, name, currency, results_currency, rows, results, prices):
    summary = pd.DataFrame([
        ("Company", name), ("Symbol", symbol), ("Price currency", currency),
        ("Results currency", results_currency), ("Prices to", f"{prices.index[-1]:%d %b %Y}"),
    ], columns=["Item", "Value"])
    checklist = pd.DataFrame([
        {"Area": r["area"], "Rule": r["rule"], "Figure": r["number"],
         "Result": {True: "Pass", False: "Fail", None: "No data"}[r["passed"]]} for r in rows])
    return export.workbook({
        "Summary": summary, "Checklist": checklist,
        "Annual results": results.rename_axis("Year ending").reset_index(),
        "Prices": prices.rename_axis("Date").reset_index().iloc[::-1],
    })


def actions(symbol, info, rows, results, prices, watchlist):
    name = info.get("longName") or symbol
    currency = info.get("currency", "")
    make_file = lambda: excel_file(symbol, name, currency, info.get("financialCurrency") or currency,
                                   rows, results, prices)
    with st.container(horizontal=True):
        if symbol in [w["symbol"] for w in watchlist]:
            st.button("On your watchlist", icon=":material/bookmark_added:",
                      help="Click to remove it", on_click=store.unwatch, args=([symbol],))
        else:
            st.button("Add to watchlist", icon=":material/bookmark_add:",
                      on_click=store.watch, args=(symbol, name))
        st.download_button(
            "Download Excel",
            make_file if demo.ON else make_file(),  # the demo makes it only when it is clicked
            f"{symbol}.xlsx", export.MIME, icon=":material/download:", on_click="ignore")


def checks(rows, limits):
    limits_panel(limits)
    areas = list(dict.fromkeys(r["area"] for r in rows))
    left, right = st.columns(2)
    for i, area in enumerate(areas):
        with (left, right)[i % 2], st.container(key=f"card-{area.lower()}"):
            ui.check_group(area, [r for r in rows if r["area"] == area])
    st.caption("General rules of thumb, not a recommendation to buy or sell. "
               "Suitable limits differ by industry.")


def compare(symbol, months):
    if demo.ON:
        names = {data.INDEX_SYMBOL: "Sample market index", **sample_names()}
        others = st.multiselect("Compare with", [s for s in names if s != symbol], [data.INDEX_SYMBOL],
                                format_func=names.get, max_selections=MAX_COMPARE - 1)
    else:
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
    colors = dict(zip(symbols, ui.colors()["series"]))
    fig = go.Figure([line(rebased, s, s, colors[s]) for s in rebased])
    ui.chart_card(fig, 420, "Growth of 100 invested at the start of the period", "compare")
    risks = {s: analysis.risk_return(c) for s, c in closes.items()}
    st.dataframe(pd.DataFrame({
        s: {"Value of 100 now": rebased[s].iloc[-1],
            "Volatility % (yearly)": risks[s]["volatility"],
            "Largest fall %": risks[s]["max_drawdown"]}
        for s in closes
    }).T.round(1), width="stretch")
    st.caption("Each line is in its own currency; exchange rates are not included.")


def choose_sample(left):
    names = sample_names()
    if st.session_state.get("query") not in names:
        st.session_state["query"] = data.DEFAULT_COMPANY
    return left.selectbox("Sample company", list(names), format_func=names.get, key="query")


def search_company(left, middle):
    """Returns the chosen symbol, or None after telling the user what to do."""
    # The screener sets "query" to open a company here.
    st.session_state.setdefault("query", data.DEFAULT_COMPANY)
    query = left.text_input("Company name or symbol", key="query", icon=":material/search:").strip()
    if not query:
        st.info("Type a company name to begin.")
        return None
    matches = search(query)
    if not matches:
        st.warning("No match found. Try the full name, or a symbol such as TCS.NS.")
        return None
    names = {m["symbol"]: f"{m['name']} · {m['symbol']} · {m['exchange']}" for m in matches}
    return middle.selectbox("Match", list(names), format_func=names.get)


def main():
    left, middle, right = st.columns([3, 4, 4])
    symbol = choose_sample(left) if demo.ON else search_company(left, middle)
    if not symbol:
        return
    months = PERIODS[right.segmented_control("Period", list(PERIODS), default="1 year", required=True)]

    with st.spinner("Fetching data…"):
        prices = price_history(symbol)
        if len(prices) < 2:
            st.warning(f"Yahoo Finance has no price history for {symbol}.")
            return
        info = company_info(symbol)
        results = annual_results(symbol)
    prices = analysis.add_indicators(prices)
    saved = store.load()
    rows = analysis.judge(analysis.measure(info, prices, results), saved["limits"])
    currency = info.get("currency", "")

    header(symbol, info, prices, currency)
    key_numbers(info, rows, currency)
    actions(symbol, info, rows, results, prices, saved["watchlist"])
    pages = {
        "Overview": lambda: overview(info, prices, since(prices, months), currency),
        "Financials": lambda: financials(symbol, info, results),
        "Valuation": lambda: value_tab(symbol, info, prices["Close"].iloc[-1], currency),
        "Checklist": lambda: checks(rows, saved["limits"]),
        "Peers": lambda: peers_tab(symbol, info, rows, currency),
        "Compare": lambda: compare(symbol, months),
        "AI summary": lambda: ai_tab(symbol, info, rows, results, prices),
    }
    if demo.ON:
        del pages["AI summary"]
    # A tab loads its data when first opened, then stays so that its settings are kept.
    if st.session_state.get("opened", (None,))[0] != symbol:
        st.session_state["opened"] = (symbol, set())
    opened = st.session_state["opened"][1]
    for (label, show), tab in zip(pages.items(), st.tabs(list(pages), key="stock-tab", on_change="rerun")):
        if tab.open:
            opened.add(label)
        if label in opened:
            with tab:
                show()


try:
    main()
except Exception as error:  # Yahoo can fail or rate-limit at any call
    st.error("Something went wrong while loading this page. If Yahoo Finance is "
             "limiting requests, wait a few minutes and reload.")
    st.exception(error)
