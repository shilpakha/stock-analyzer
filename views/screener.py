from html import escape

import streamlit as st

import analysis
import cached
import demo
import export
import scans
import store
import ui
from panels import limits_panel, open_company

SECONDS_EACH = 0.45  # measured with four downloads at a time


def leaders(table, done):
    """Cards for the three best companies in the current list."""
    top = table[table["Rank"].notna()].head(3)
    for column, row in zip(st.columns(3), top.to_dict("records")):
        with column, st.container(key=f"card-top{row['Rank']}"):
            ui.html(f'<div class="sa-top"><div class="n">Rank {row["Rank"]}</div>'
                    f'<h3 title="{escape(row["Company"])}">{escape(row["Company"])}</h3>'
                    f'<div class="n">{escape(row["Industry"])}</div>'
                    f'<div class="row"><b>{row["Score"]:.0f}%</b>'
                    f'<span class="muted">{row["Passed"]} checks</span></div>'
                    f'{ui.segments(done[row["Symbol"]])}</div>')
            if st.button("Open analysis", key=f"open-{row['Symbol']}", width="stretch"):
                open_company(row["Symbol"])


def main():
    ui.page_header("Screener" if demo.ON else "Nifty screener",
                   f"Every {'sample company' if demo.ON else 'company in the index'}, ranked by the share of "
                   "checklist rules it passes.")
    size = 0 if demo.ON else st.segmented_control("Index", [50, 100, 200, 500], default=50, required=True,
                                                  format_func=lambda n: f"Nifty {n}")
    companies = cached.nifty(size)
    symbols = list(companies["Symbol"])
    measured = scans.saved_today(symbols)
    # Failures are remembered, so moving a slider does not fetch them all again.
    failed = st.session_state.setdefault("scan-failed", set())
    missing = [s for s in symbols if s not in measured and s not in failed]
    if missing:
        if st.session_state.get("scan-size") != size:
            st.write(f"{len(measured)} of {size} companies are ready. Fetching the other {len(missing)} "
                     f"takes about {ui.duration(len(missing) * SECONDS_EACH)}. Results are then kept "
                     "for the day, and a scan you stop carries on where it left off.")
            if not st.button("Run screener", type="primary"):
                return
            st.session_state["scan-size"] = size
            st.rerun()  # clears the button and note
        fetched, new_failures = cached.for_each(scans.fetch, missing)
        measured |= fetched
        failed.update(new_failures)
    left_out = [s for s in symbols if s in failed and s not in measured]
    if left_out:
        shown = ", ".join(left_out[:10]) + (f" and {len(left_out) - 10} more" if len(left_out) > 10 else "")
        st.warning(f"Could not load {len(left_out)}: {shown}. They are left out of the ranking. If there "
                   "are many, Yahoo Finance is limiting requests: wait a few minutes first.")
        if st.button("Try them again"):
            failed.clear()
            st.session_state["scan-size"] = size
            st.rerun()
    if not measured:
        return
    limits = store.load()["limits"]
    limits_panel(limits)
    done = {symbol: analysis.judge(m, limits) for symbol, m in measured.items()}
    table = analysis.rank(companies, done)

    left, right = st.columns(2)
    industries = left.multiselect("Industry", sorted(table["Industry"].unique()),
                                  placeholder="All industries")
    required = right.multiselect("Must pass", analysis.CHECK_NAMES, placeholder="Any checks")
    if industries:
        table = table[table["Industry"].isin(industries)]
    passes = {s: {c["short"] for c in checks if c["passed"]} for s, checks in done.items()}
    table = table[[set(required) <= passes[s] for s in table["Symbol"]]]

    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.markdown(f"**{len(table)} of {len(done)} companies.** Select a row in the table to open "
                    "its full analysis.", width="content")
        if not table.empty:
            rules = max(done.values(), key=len)  # a company that every rule applies to
            st.download_button(
                "Download Excel", export.workbook({"Ranking": table, "Rules": export.limits_table(rules)}),
                "sample-screener.xlsx" if demo.ON else f"nifty{size}-screener.xlsx", export.MIME, icon=":material/download:", on_click="ignore")
    if table.empty:
        return
    leaders(table, done)
    number = st.column_config.NumberColumn
    picked = st.dataframe(
        table, hide_index=True, width="stretch", height=600,
        on_select="rerun", selection_mode="single-row",
        column_config={
            "Rank": number(width="small"),
            "Score": st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100,
                help="Checks passed as a share of the checks that had data"),
            **{name: number(format="%.1f") for name in analysis.CHECK_NAMES},
        })
    rows = picked.selection.rows
    if rows and rows[0] < len(table):
        open_company(table.iloc[rows[0]]["Symbol"])
    st.caption(("" if demo.ON else "Figures are from the first scan of the day. ") + "General rules of thumb, not a recommendation to buy or sell. ROE, growth and "
               "'vs 200-day' are percentages. Financial companies skip the debt check. "
               "Equal scores are ordered by checks passed, then return on equity.")


try:
    main()
except Exception as error:
    st.error("The screener could not load. NSE or Yahoo Finance may be limiting requests; "
             "wait a few minutes and reload.")
    st.exception(error)
