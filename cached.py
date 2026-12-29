"""Cached data shared by all pages, to stay quick and within Yahoo's rate limits."""
import threading
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
from yfinance.exceptions import YFRateLimitError

import data

WORKERS = 4  # more would be faster but risks Yahoo's rate limit

search = st.cache_data(ttl="1d", show_spinner=False)(data.search)
price_history = st.cache_data(ttl="15m", show_spinner=False)(data.price_history)
company_info = st.cache_data(ttl="1h", show_spinner=False)(data.company_info)
annual_results = st.cache_data(ttl="1d", show_spinner=False)(data.annual_results)
nifty = st.cache_data(ttl="1d", show_spinner=False)(data.nifty)
quarterly_results = st.cache_data(ttl="1d", show_spinner=False)(data.quarterly_results)
cash_flow = st.cache_data(ttl="1d", show_spinner=False)(data.cash_flow)
dividends_by_year = st.cache_data(ttl="1d", show_spinner=False)(data.dividends_by_year)
plain_close = st.cache_data(ttl="15m", show_spinner=False)(data.plain_close)
yearly_eps = st.cache_data(ttl="1d", show_spinner=False)(data.yearly_eps)
peers = st.cache_data(ttl="1d", show_spinner=False)(data.peers)


def for_each(fetch, symbols):
    """Run fetch(symbol) for many symbols. Returns (results by symbol, failed symbols)."""
    ctx = get_script_run_ctx()
    done, failed = {}, []
    if not symbols:
        return done, failed
    bar = st.progress(0.0, "Checking companies…")
    pool = ThreadPoolExecutor(
        WORKERS, initializer=lambda: add_script_run_ctx(threading.current_thread(), ctx))
    try:
        jobs = {pool.submit(fetch, s): s for s in symbols}
        for count, job in enumerate(as_completed(jobs), 1):
            try:
                done[jobs[job]] = job.result()
            except YFRateLimitError:  # asking again would only make it worse
                failed.append(jobs[job])
                pool.shutdown(wait=False, cancel_futures=True)
            except CancelledError:
                failed.append(jobs[job])
            except Exception:  # one bad company must not stop the rest
                failed.append(jobs[job])
            bar.progress(count / len(jobs), f"Checked {count} of {len(jobs)} companies")
    finally:  # also reached when the user leaves the page during a long scan
        pool.shutdown(wait=False, cancel_futures=True)
    bar.empty()
    return done, sorted(failed)
