import datetime as dt

import pandas as pd
import streamlit as st

import alerts
import cached
import check_alerts
import demo
import store
import ui
from panels import pick_company


def figures_for(symbol):
    return check_alerts.figures_for(symbol, cached.price_history)


def add_form(expanded):
    with st.expander("Add an alert", expanded=expanded, icon=":material/add_alert:"):
        symbol, name = pick_company("alert")
        left, right = st.columns(2)
        kind = left.selectbox("Tell me when", list(alerts.KINDS), format_func=lambda k: alerts.KINDS[k][0])
        level = None
        needs_level = alerts.KINDS[kind][1]
        if needs_level:
            rsi = kind.startswith("rsi")
            level = right.number_input("RSI level" if rsi else "Price", min_value=0.0,
                                       max_value=100.0 if rsi else None, value=None, step=1.0,
                                       key=f"level-{'rsi' if rsi else 'price'}")
        st.button("Add alert", type="primary", on_click=store.add_alert, args=(symbol, name, kind, level),
                  disabled=not symbol or (needs_level and not level))


def chooser(items, label, key, actions):
    """A multiselect with one button for each action on the chosen alerts."""
    names = {a["id"]: f"{a['name']}: {alerts.describe(a)}" for a in items}
    left, *buttons = st.columns([4] + [1.4] * len(actions), vertical_alignment="bottom")
    chosen = left.multiselect(label, list(names), format_func=names.get, key=key,
                              placeholder="Choose alerts")
    for column, (text, action) in zip(buttons, actions.items()):
        column.button(text, key=f"{key}-{text}", disabled=not chosen, on_click=action,
                      args=(chosen,), width="stretch")


def main():
    ui.page_header("Alerts", "Checked each time you open this page, using "
                   + ("sample prices." if demo.ON else "daily prices that can be 15 minutes old or more."))
    waiting = [a for a in store.load()["alerts"] if not a.get("met")]
    figures, failed = cached.for_each(figures_for, list(dict.fromkeys(a["symbol"] for a in waiting)))
    if failed:
        st.warning(f"Could not check: {', '.join(failed)}. Reload to try again.")
    store.update_alerts(alerts.check(waiting, figures, dt.date.today()))

    saved = store.load()["alerts"]
    waiting = [a for a in saved if not a.get("met")]
    met = [a for a in saved if a.get("met")]
    add_form(expanded=not saved)
    if met:
        st.subheader("Gone off")
        for a in met:
            st.success(alerts.message(a), icon=":material/notifications_active:")
        chooser(met, "Remove or use again", "met",
                {"Use again": store.rearm_alerts, "Remove": store.remove_alerts})
    if waiting:
        st.subheader("Waiting")
        rows = [{"Company": a["name"], "Symbol": a["symbol"], "Alert": alerts.describe(a),
                 "Price now": f.get("price"), "RSI now": f.get("rsi"), "200-day average": f.get("average")}
                for a in waiting for f in [figures.get(a["symbol"], {})]]
        two = st.column_config.NumberColumn(format="%,.2f")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            "Price now": two, "200-day average": two,
            "RSI now": st.column_config.NumberColumn(format="%.1f")})
        chooser(waiting, "Remove alerts", "waiting", {"Remove": store.remove_alerts})

    if demo.ON:
        return
    with st.expander("Get alerts on Telegram", icon=":material/send:"):
        st.write("Telegram is set up." if check_alerts.telegram_ready() else "Telegram is not set up yet.")
        st.markdown(
            "1. In Telegram, message **@BotFather**, send `/newbot`, and copy the token it gives you.\n"
            "2. Send any message to your new bot, then find your chat ID with a bot such as **@userinfobot**.\n"
            "3. In Windows, search for **Edit environment variables for your account** and add "
            "`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Never share the token.\n"
            "4. Open a new terminal in the project folder and run this. It checks once and sends new alerts:")
        st.code(r".\.venv\Scripts\python.exe check_alerts.py", language="powershell")
        st.write("To check without opening the app, have Windows Task Scheduler run that command each "
                 "day. The computer must be on at that time.")


try:
    main()
except Exception as error:
    st.error("The alerts page could not load. Your saved data has not been changed.")
    st.exception(error)
