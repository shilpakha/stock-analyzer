import streamlit as st

import theme_switch
import ui

st.set_page_config(page_title="Stock Analyzer", page_icon=str(ui.ASSETS / "icon.svg"), layout="wide")
st.logo(str(ui.ASSETS / "logo.svg"), size="large", icon_image=str(ui.ASSETS / "icon.svg"))
ui.apply_styles()
pages = [
    st.Page("views/stock.py", title="Analyze a stock", icon=":material/monitoring:", default=True),
    st.Page("views/bazaar_beat.py", title="Bazaar Beat", icon=":material/newspaper:"),
    st.Page("views/screener.py", title="Nifty screener", icon=":material/filter_list:"),
    st.Page("views/strategy.py", title="Strategy test", icon=":material/science:"),
    st.Page("views/my_portfolio.py", title="My portfolio", icon=":material/account_balance_wallet:"),
    st.Page("views/my_alerts.py", title="Alerts", icon=":material/notifications:"),
]
page = st.navigation(pages)
theme_switch.show(pages)
page.run()
