"""Controls used on more than one page."""
import streamlit as st

import analysis
import cached
import data
import demo
import store

SLIDERS = {  # limit: (label, lowest, highest, step, format)
    "roe": ("Return on equity, at least", 0, 40, 1, "%d%%"),
    "debt": ("Debt to equity, up to", 0.0, 3.0, 0.1, "%.1f"),
    "revenue": ("Revenue growth a year, at least", 0, 30, 1, "%d%%"),
    "profit": ("Net profit growth a year, at least", 0, 30, 1, "%d%%"),
    "pe": ("P/E, up to", 5, 100, 1, "%d"),
    "rsi": ("RSI, between", 0, 100, 1, "%d"),
}


def _save():
    store.save_limits({k: list(v) if isinstance(v := st.session_state[f"limit-{k}"], tuple) else v
                       for k in SLIDERS})


def _show(limits):
    for k in SLIDERS:
        value = limits[k]
        st.session_state[f"limit-{k}"] = tuple(value) if k == "rsi" else value


def _reset():
    _show(analysis.DEFAULT_LIMITS)
    _save()


def limits_panel(limits):
    """Sliders for the checklist rules. Changes are saved and apply on every page."""
    if "limit-roe" not in st.session_state:
        _show(limits)
    changed = limits != analysis.DEFAULT_LIMITS
    with st.expander("Checklist limits" + (" (changed from the defaults)" if changed else ""),
                     icon=":material/tune:"):
        columns = st.columns(3)
        for i, (k, (label, low, high, step, text)) in enumerate(SLIDERS.items()):
            columns[i % 3].slider(label, low, high, step=step, format=text,
                                  key=f"limit-{k}", on_change=_save)
        st.button("Reset to defaults", on_click=_reset, disabled=not changed)


def reset_demo():
    store.reset_demo()
    _show(analysis.DEFAULT_LIMITS)


def sample_names() -> dict[str, str]:
    """The demo's companies by symbol, in alphabetical order."""
    return {m["symbol"]: m["name"] for m in sorted(data.search(""), key=lambda m: m["name"])}


def open_company(symbol):
    st.session_state["query"] = symbol
    st.switch_page("views/stock.py")


def pick_company(key, default=""):
    """A search box and a list of matches. Returns (symbol, name), or (None, None)."""
    if demo.ON:
        names = sample_names()
        symbol = st.selectbox("Company", list(names), index=list(names).index(default) if default else None,
                              format_func=names.get, placeholder="Choose a sample company", key=f"{key}-company")
        return symbol, names.get(symbol)
    left, right = st.columns(2)
    query = left.text_input("Company name or symbol", default, key=f"{key}-company").strip()
    matches = cached.search(query) if query else []
    names = {m["symbol"]: m["name"] for m in matches}
    labels = {m["symbol"]: f"{m['name']} · {m['symbol']} · {m['exchange']}" for m in matches}
    symbol = right.selectbox("Match", list(names), format_func=labels.get,
                             placeholder="No match found" if query else "Type a company name first")
    return symbol, names.get(symbol)
