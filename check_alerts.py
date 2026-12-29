"""Check all alerts once and send new ones to Telegram, if it is set up.

Run by hand or from Windows Task Scheduler. Telegram needs two environment
variables: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
"""
import datetime as dt
import json
import os
import sys
import urllib.request

import alerts
import analysis
import data
import store


def figures_for(symbol: str, history=data.price_history) -> dict:
    last = analysis.add_indicators(history(symbol)).iloc[-1]
    return {"price": float(last["Close"]), "rsi": float(last["RSI"]), "average": float(last["SMA200"])}


def telegram_ready() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def send_telegram(text: str):
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
        data=json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=20).close()
    except OSError as error:  # the address holds the token, so never show it
        raise RuntimeError(f"Telegram refused the message or could not be reached "
                           f"({getattr(error, 'code', type(error).__name__)}).") from None


def main() -> int:
    waiting = [a for a in store.load()["alerts"] if not a.get("met")]
    figures, problems = {}, 0
    for symbol in dict.fromkeys(a["symbol"] for a in waiting):
        try:
            figures[symbol] = figures_for(symbol)
        except Exception as error:
            problems += 1
            print(f"Could not check {symbol}: {type(error).__name__}")
    store.update_alerts(alerts.check(waiting, figures, dt.date.today()))

    # Includes any alert seen first in the app, or whose message failed last time.
    unsent = [a for a in store.load()["alerts"] if a.get("met") and not a.get("sent")]
    for alert in unsent:
        print(alerts.message(alert))
        if telegram_ready():
            try:
                send_telegram(alerts.message(alert))
                store.update_alerts([{**alert, "sent": True}])
            except RuntimeError as error:
                problems += 1
                print(error)
    if not telegram_ready() and unsent:
        print("Telegram is not set up, so nothing was sent.")
    print(f"Checked {len(figures)} companies; {len(unsent)} alerts to report.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
