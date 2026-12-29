"""Screener figures saved on disk for the day, so a long scan can stop and carry on."""
import datetime as dt
import json

import analysis
import data
import store


def _path(symbol):
    return store.FOLDER / "scan" / f"{symbol}.json"


def saved_today(symbols) -> dict[str, list[dict]]:
    found = {}
    for symbol in symbols:
        try:
            saved = json.loads(_path(symbol).read_text(encoding="utf-8"))
        except (OSError, ValueError):  # missing or damaged: it is simply fetched again
            continue
        if saved["date"] == dt.date.today().isoformat():
            found[symbol] = saved["measures"]
    return found


def fetch(symbol) -> list[dict]:
    prices = data.price_history(symbol)
    info = data.company_info(symbol)
    if len(prices) < 2 or not info.get("marketCap"):
        raise ValueError(f"Incomplete data for {symbol}")
    measures = analysis.measure(info, analysis.add_indicators(prices), data.annual_results(symbol))
    path = _path(symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": dt.date.today().isoformat(), "measures": measures}),
                    encoding="utf-8")
    return measures
