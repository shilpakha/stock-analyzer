"""Screener figures saved on disk for the day, so a long scan can stop and carry on."""
import datetime as dt
import functools
import json

import analysis
import data
import demo
import store


def _path(symbol):
    return store.FOLDER / "scan" / f"{symbol}.json"


@functools.lru_cache(maxsize=200)
def _sample(symbol, day) -> list[dict]:
    """The demo works its figures out again each day and writes no files."""
    return _measure(symbol)


def saved_today(symbols) -> dict[str, list[dict]]:
    if demo.ON:
        return {symbol: _sample(symbol, dt.date.today()) for symbol in symbols}
    found = {}
    for symbol in symbols:
        try:
            saved = json.loads(_path(symbol).read_text(encoding="utf-8"))
        except (OSError, ValueError):  # missing or damaged: it is simply fetched again
            continue
        if saved["date"] == dt.date.today().isoformat():
            found[symbol] = saved["measures"]
    return found


def _measure(symbol) -> list[dict]:
    prices = data.price_history(symbol)
    info = data.company_info(symbol)
    if len(prices) < 2 or not info.get("marketCap"):
        raise ValueError(f"Incomplete data for {symbol}")
    return analysis.measure(info, analysis.add_indicators(prices), data.annual_results(symbol))


def fetch(symbol) -> list[dict]:
    if demo.ON:
        return _sample(symbol, dt.date.today())
    measures = _measure(symbol)
    path = _path(symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": dt.date.today().isoformat(), "measures": measures}),
                    encoding="utf-8")
    return measures
