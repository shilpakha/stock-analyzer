import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

import analysis
import data

WORKERS = 4  # more would be faster but risks Yahoo's rate limit

nifty50 = st.cache_data(ttl="1d", show_spinner=False)(data.nifty50)


# Errors are not cached, so a company that fails is fetched again next time.
@st.cache_data(ttl="1h", show_spinner=False)
def check_company(symbol):
    prices = data.price_history(symbol)
    info = data.company_info(symbol)
    if len(prices) < 2 or not info.get("marketCap"):
        raise ValueError(f"Incomplete data for {symbol}")
    return analysis.checklist(info, analysis.add_indicators(prices), data.annual_results(symbol))


def scan(companies):
    ctx = get_script_run_ctx()
    done, failed = {}, []
    bar = st.progress(0.0, "Checking companies…")
    with ThreadPoolExecutor(
        WORKERS, initializer=lambda: add_script_run_ctx(threading.current_thread(), ctx)
    ) as pool:
        jobs = {pool.submit(check_company, s): s for s in companies["Symbol"]}
        for count, job in enumerate(as_completed(jobs), 1):
            try:
                done[jobs[job]] = job.result()
            except Exception:  # one bad company must not stop the scan
                failed.append(jobs[job])
            bar.progress(count / len(jobs), f"Checked {count} of {len(jobs)} companies")
    bar.empty()
    return done, sorted(failed)


def main():
    st.title("Nifty 50 screener")
    st.caption("Runs the checklist on every Nifty 50 company and ranks them by the share of "
               "checks passed. Ties are ordered by checks passed, then return on equity.")
    if not st.session_state.get("scan_started"):
        st.write("The first scan takes about half a minute. Results are then kept for an hour.")
        if not st.button("Run screener", type="primary"):
            return
        st.session_state["scan_started"] = True
        st.rerun()  # clears the button and note

    companies = nifty50()
    done, failed = scan(companies)
    if failed:
        st.warning(f"Could not load {len(failed)}: {', '.join(failed)}. "
                   "They are left out of the ranking; reload to try them again.")
    if not done:
        return
    table = analysis.rank(companies, done)

    left, right = st.columns(2)
    industries = left.multiselect("Industry", sorted(table["Industry"].unique()),
                                  placeholder="All industries")
    required = right.multiselect("Must pass", analysis.CHECK_NAMES, placeholder="Any checks")
    if industries:
        table = table[table["Industry"].isin(industries)]
    passes = {s: {c["short"] for c in checks if c["passed"]} for s, checks in done.items()}
    table = table[[set(required) <= passes[s] for s in table["Symbol"]]]

    st.write(f"**{len(table)} of {len(done)} companies.** Select a row to open its full analysis.")
    if table.empty:
        return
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
        st.session_state["query"] = table.iloc[rows[0]]["Symbol"]
        st.switch_page("views/stock.py")
    st.caption("General rules of thumb, not a recommendation to buy or sell. ROE, growth and "
               "'vs 200-day' are percentages. Financial companies skip the debt check.")


try:
    main()
except Exception as error:
    st.error("The screener could not load. NSE or Yahoo Finance may be limiting requests; "
             "wait a few minutes and reload.")
    st.exception(error)
