import streamlit as st

st.set_page_config(page_title="Stock Analyzer", page_icon="📈", layout="wide")
st.navigation([
    st.Page("views/stock.py", title="Analyze a stock", icon="📈", default=True),
    st.Page("views/screener.py", title="Nifty 50 screener", icon="🔎"),
]).run()
