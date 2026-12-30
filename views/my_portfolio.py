import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analysis
import cached
import data
import demo
import export
import portfolio
import store
import ui
from panels import open_company, pick_company

number = st.column_config.NumberColumn


def load_quote(symbol):
    prices = cached.price_history(symbol)
    if len(prices) < 2:
        raise ValueError(f"No prices for {symbol}")
    info = cached.company_info(symbol)
    if not info.get("currency"):
        raise ValueError(f"Incomplete data for {symbol}")
    indicators = analysis.add_indicators(prices)
    return {
        "price": float(prices["Close"].iloc[-1]), "previous": float(prices["Close"].iloc[-2]),
        "date": prices.index[-1], "currency": info["currency"],
        "sector": info.get("sector") or "Funds and other",
        "measures": analysis.measure(info, indicators, cached.annual_results(symbol)),
    }


def signed(value, suffix="", digits=0):
    return f"{value:+,.{digits}f}{suffix}"


def add_purchase(symbol, name):
    s = st.session_state
    store.add_purchase(symbol, name, s["buy-quantity"], s["buy-price"], s["buy-date"])
    s["buy-company"], s["buy-quantity"], s["buy-price"] = None if demo.ON else "", None, None


def purchase_form(expanded):
    with st.expander("Add a purchase", expanded=expanded, icon=":material/add:"):
        symbol, name = pick_company("buy")
        a, b, c = st.columns(3)
        quantity = a.number_input("Number of shares", min_value=0.0, value=None, step=1.0,
                                  format="%g", key="buy-quantity")
        price = b.number_input("Price paid per share", min_value=0.0, value=None, step=1.0,
                               format="%.2f", key="buy-price")
        date = c.date_input("Date bought", max_value=dt.date.today(), min_value=dt.date(1990, 1, 1),
                            key="buy-date", format="DD/MM/YYYY")
        st.button("Add purchase", type="primary",
                  on_click=add_purchase, args=(symbol, name),
                  disabled=not (symbol and quantity and price and date))
        st.caption("If the company has split its shares or given bonus shares since you bought, "
                   "enter today's number of shares and the matching lower price.")


def summary(currency, table, purchases, quotes):
    t = portfolio.totals(table)
    stats = [
        (f"Current value ({currency})", f"{t['value']:,.0f}", ""),
        ("Invested", f"{t['invested']:,.0f}", ""),
        ("Profit or loss", signed(t["profit"]), signed(t["profit_pct"], "%", 1)),
        ("Latest day", signed(t["day"]), signed(t["day_pct"], "%", 2)),
    ]
    note = ""
    if currency == "INR":
        nifty = cached.price_history(data.INDEX_SYMBOL, "max")
        own = [p for p in purchases if quotes.get(p["symbol"], {}).get("currency") == currency]
        versus = None if nifty.empty else portfolio.against_index(own, quotes, nifty["Close"])
        if versus:
            stats.append((f"Same money in {data.INDEX_NAME}", f"{versus['index_value']:,.0f}",
                          signed(versus["index_pct"], "%", 1)))
            gap = versus["own_pct"] - versus["index_pct"]
            note = (f"You are {abs(gap):.1f} percentage points {'ahead of' if gap >= 0 else 'behind'} "
                    f"where you would be if you had bought the {data.INDEX_NAME} on the same dates. ")
            if versus["left_out"]:
                note += f"{versus['left_out']} purchases older than the index data are left out of this. "
    ui.stat_strip(stats)
    st.caption(note + "Dividends, brokerage and tax are not included.")


def sector_chart(table, currency):
    shares = table.groupby("Sector")["Share %"].sum().sort_values()
    fig = go.Figure(go.Bar(
        x=shares.values, y=shares.index, orientation="h", width=0.5, name="Share",
        marker_color=ui.colors()["series"][0], text=[f"{v:.0f}%" for v in shares.values],
        textposition="outside", cliponaxis=False, hovertemplate="%{x:.1f}%"))
    fig = ui.style_chart(fig, 90 + 42 * len(shares))
    fig.update_layout(hovermode="closest", margin=dict(r=45))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(showgrid=False, ticksuffix="  ")
    ui.chart_card(fig, None, "Share of value by sector", f"sector-{currency}")


def edit_purchases(purchases):
    with st.expander("Edit or remove purchases", icon=":material/edit:"):
        table = pd.DataFrame(purchases)
        table["date"] = pd.to_datetime(table["date"]).dt.date
        # A new key after each save makes the editor start from the saved list.
        key = f"edit-{st.session_state.get('edit-round', 0)}-{len(purchases)}"
        edited = st.data_editor(
            table, key=key, hide_index=True, width="stretch", num_rows="delete",
            column_order=["name", "symbol", "quantity", "price", "date"],
            disabled=["name", "symbol"],
            column_config={
                "name": "Company", "symbol": "Symbol",
                "quantity": number("Shares", min_value=0.0, required=True),
                "price": number("Price paid", min_value=0.0, format="%.2f", required=True),
                "date": st.column_config.DateColumn(
                    "Date bought", max_value=dt.date.today(), format="DD/MM/YYYY", required=True),
            })
        valid = edited[["quantity", "price", "date"]].notna().all(axis=None) and (
            edited[["quantity", "price"]] > 0).all(axis=None)
        if not valid:
            st.warning("Every purchase needs a number of shares, a price and a date.")
        if st.button("Save changes", type="primary", disabled=not valid or edited.equals(table)):
            store.save_purchases([
                {**p, "date": pd.Timestamp(p["date"]).date().isoformat()} for p in edited.to_dict("records")])
            st.session_state["edit-round"] = st.session_state.get("edit-round", 0) + 1
            st.rerun()
        st.caption("Tick rows and use the bin icon to remove them, then save. "
                   "Sales are not tracked: reduce the number of shares instead.")


def holdings_tab(purchases, quotes):
    purchase_form(expanded=not purchases)
    if not purchases:
        st.info("Your portfolio is empty. Add your first purchase above.")
        return
    table = portfolio.holdings(purchases, quotes)
    columns = ["Company", "Symbol", "Quantity", "Average cost", "Price", "Invested", "Value",
               "Profit", "Profit %", "Day change", "Share %"]
    for currency in [] if table.empty else table["Currency"].unique():
        part = table[table["Currency"] == currency].reset_index(drop=True)
        summary(currency, part, purchases, quotes)
        picked = st.dataframe(
            part[columns], hide_index=True, width="stretch", key=f"holdings-{currency}",
            on_select="rerun", selection_mode="single-row",
            column_config={
                "Quantity": number(format="%g"),
                **{c: number(format="%,.2f") for c in ("Average cost", "Price")},
                **{c: number(format="%,.0f") for c in ("Invested", "Value")},
                **{c: number(format="%+,.0f") for c in ("Profit", "Day change")},
                "Profit %": number(format="%+.1f%%"), "Share %": number(format="%.1f%%"),
            })
        if picked.selection.rows:
            open_company(part.iloc[picked.selection.rows[0]]["Symbol"])
        if part["Sector"].nunique() > 1:
            sector_chart(part, currency)
    if not table.empty:
        bought = pd.DataFrame(purchases).rename(columns={
            "name": "Company", "symbol": "Symbol", "quantity": "Shares", "price": "Price paid", "date": "Date bought"})
        bought["Date bought"] = pd.to_datetime(bought["Date bought"])
        st.download_button(
            "Download Excel",
            export.workbook({"Holdings": table[[*columns, "Sector", "Currency"]],
                             "Purchases": bought[["Company", "Symbol", "Shares", "Price paid", "Date bought"]]}),
            "my-portfolio.xlsx", export.MIME, icon=":material/download:", on_click="ignore")
    edit_purchases(purchases)


def watchlist_tab(watchlist, quotes, limits):
    if not watchlist:
        st.info("Your watchlist is empty. Open a stock and choose Add to watchlist.")
        return
    rows = []
    for w in watchlist:
        q = quotes.get(w["symbol"])
        if q is None:
            continue
        passed, known = analysis.score(analysis.judge(q["measures"], limits))
        figures = {m["short"]: m["number"] for m in q["measures"]}
        rows.append({
            "Company": w["name"], "Symbol": w["symbol"], "Currency": q["currency"], "Price": q["price"],
            "Day %": (q["price"] / q["previous"] - 1) * 100, "Checks": f"{passed} of {known}",
            **{c: figures.get(c) for c in ("P/E", "ROE", "vs 200-day", "RSI")}})
    if rows:
        table = pd.DataFrame(rows)
        st.write("Select a row to open its full analysis.")
        picked = st.dataframe(
            table, hide_index=True, width="stretch", key="watchlist",
            on_select="rerun", selection_mode="single-row",
            column_config={
                "Price": number(format="%,.2f"), "Day %": number(format="%+.2f%%"),
                **{c: number(format="%.1f") for c in ("P/E", "RSI")},
                "ROE": number(format="%.1f%%"), "vs 200-day": number(format="%+.1f%%"),
            })
        if picked.selection.rows:
            open_company(table.iloc[picked.selection.rows[0]]["Symbol"])
    names = {w["symbol"]: w["name"] for w in watchlist}
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    chosen = left.multiselect("Remove from watchlist", list(names), format_func=names.get,
                              placeholder="Choose companies")
    right.button("Remove", disabled=not chosen, on_click=store.unwatch, args=(chosen,), width="stretch")


def main():
    ui.page_header("My portfolio", "Sample holdings to start with. Add, edit or remove what you like."
                   if demo.ON else "Your holdings and watchlist, saved only on this computer.")
    saved = store.load()
    purchases, watchlist = saved["purchases"], saved["watchlist"]
    symbols = list(dict.fromkeys(x["symbol"] for x in purchases + watchlist))
    quotes, failed = cached.for_each(load_quote, symbols)
    if failed:
        st.warning(f"No current price for: {', '.join(failed)}. Left out of the figures below; "
                   "your saved entries are safe.")
    held, watched = st.tabs(["Holdings", "Watchlist"])
    with held:
        holdings_tab(purchases, quotes)
    with watched:
        watchlist_tab(watchlist, quotes, saved["limits"])


try:
    main()
except Exception as error:
    st.error("The portfolio page could not load. Your saved data has not been changed.")
    st.exception(error)
