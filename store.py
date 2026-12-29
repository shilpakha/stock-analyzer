"""Your watchlist, purchases, alerts and checklist limits, saved in one file on this computer."""
import json
import os
import threading
import uuid
from pathlib import Path

import analysis

# user_data/ is in .gitignore, so none of this reaches GitHub.
FOLDER = Path(os.environ.get("STOCK_ANALYZER_DATA") or Path(__file__).parent / "user_data")
_lock = threading.RLock()


def load() -> dict:
    saved = {}
    path = FOLDER / "portfolio.json"
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            # Never carry on with an empty portfolio: the next save would erase the file.
            raise RuntimeError(f"{path} is damaged. Fix or rename it, then reload.") from error
    return {
        "watchlist": saved.get("watchlist", []),
        "purchases": saved.get("purchases", []),
        "alerts": saved.get("alerts", []),
        "limits": {**analysis.DEFAULT_LIMITS, **saved.get("limits", {})},
    }


def _change(edit):
    with _lock:
        state = load()
        edit(state)
        FOLDER.mkdir(parents=True, exist_ok=True)
        # Write a full copy first, so a crash cannot leave half a file.
        temporary = FOLDER / "portfolio.json.tmp"
        temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(FOLDER / "portfolio.json")


def watch(symbol, name):
    def edit(state):
        if symbol not in [w["symbol"] for w in state["watchlist"]]:
            state["watchlist"].append({"symbol": symbol, "name": name})
    _change(edit)


def unwatch(symbols):
    _change(lambda state: state.update(
        watchlist=[w for w in state["watchlist"] if w["symbol"] not in symbols]))


def add_purchase(symbol, name, quantity, price, date):
    _change(lambda state: state["purchases"].append({
        "symbol": symbol, "name": name, "quantity": float(quantity),
        "price": float(price), "date": date.isoformat()}))


def save_purchases(purchases):
    _change(lambda state: state.update(purchases=purchases))


def save_limits(limits):
    _change(lambda state: state.update(limits=limits))


def add_alert(symbol, name, kind, level):
    _change(lambda state: state["alerts"].append({
        "id": uuid.uuid4().hex, "symbol": symbol, "name": name, "kind": kind, "level": level}))


def update_alerts(changed):
    """Replace alerts by id. One removed in the meantime stays removed."""
    new = {a["id"]: a for a in changed}
    if new:
        _change(lambda state: state.update(alerts=[new.get(a["id"], a) for a in state["alerts"]]))


def remove_alerts(ids):
    _change(lambda state: state.update(alerts=[a for a in state["alerts"] if a["id"] not in ids]))


def rearm_alerts(ids):
    """Let alerts that went off go off again."""
    _change(lambda state: state.update(alerts=[
        {k: v for k, v in a.items() if k not in ("met", "sent")} if a["id"] in ids else a
        for a in state["alerts"]]))
