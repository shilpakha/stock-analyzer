"""The public demo: the same pages as app.py with made-up companies and nothing saved to disk.

Run: .\\.venv\\Scripts\\python.exe -m streamlit run demo_app.py
"""
import os

os.environ["STOCK_ANALYZER_DEMO"] = "1"  # must come before the other imports

import streamlit as st

import demo
import panels
import theme_switch
import ui

if not demo.ON:  # never fall back to the real data file
    raise RuntimeError("Demo mode did not start. Restart the app with demo_app.py.")

st.set_page_config(page_title="Stock Analyzer demo", page_icon=str(ui.ASSETS / "icon.svg"), layout="wide")
st.logo(str(ui.ASSETS / "logo.svg"), size="large", icon_image=str(ui.ASSETS / "icon.svg"))
ui.apply_styles()
pages = [
    st.Page("views/stock.py", title="Analyze a stock", icon=":material/monitoring:", default=True),
    st.Page("views/screener.py", title="Screener", icon=":material/filter_list:"),
    st.Page("views/strategy.py", title="Strategy test", icon=":material/science:"),
    st.Page("views/my_portfolio.py", title="My portfolio", icon=":material/account_balance_wallet:"),
    st.Page("views/my_alerts.py", title="Alerts", icon=":material/notifications:"),
]
page = st.navigation(pages)
theme_switch.show(pages)
st.sidebar.button("Reset demo", icon=":material/restart_alt:", on_click=panels.reset_demo, width="stretch",
                  help="Puts back the starting portfolio, watchlist, alerts and limits")
st.info("**Demo with made-up companies and prices.** Only you can see your changes, and they disappear "
        "when you close or reload the page.", icon=":material/info:")
page.run()
