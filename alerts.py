"""Alert rules: no network and no UI."""
import datetime as dt

KINDS = {  # kind: (label, needs a level)
    "price_above": ("Price rises to or above", True),
    "price_below": ("Price falls to or below", True),
    "rsi_above": ("RSI rises to or above", True),
    "rsi_below": ("RSI falls to or below", True),
    "over_average": ("Price is above its 200-day average", False),
    "under_average": ("Price is below its 200-day average", False),
}


def describe(alert: dict) -> str:
    label, needs_level = KINDS[alert["kind"]]
    return f"{label} {alert['level']:,g}" if needs_level else label


def is_met(alert: dict, figures: dict) -> bool:
    """figures: {price, rsi, average}. A missing figure never sets off an alert."""
    kind, level = alert["kind"], alert["level"]
    name = {"price": "price", "rsi": "rsi"}.get(kind.split("_")[0], "average")
    value, price = figures.get(name), figures["price"]
    if value is None or value != value:
        return False
    if name == "average":
        return price > value if kind == "over_average" else price < value
    return value >= level if kind.endswith("above") else value <= level


def check(alerts: list[dict], figures: dict[str, dict], today: dt.date) -> list[dict]:
    """The alerts newly met today, as updated copies. Each alert goes off once."""
    return [{**a, "met": {"date": today.isoformat(), "price": figures[a["symbol"]]["price"]}}
            for a in alerts
            if not a.get("met") and a["symbol"] in figures and is_met(a, figures[a["symbol"]])]


def message(alert: dict) -> str:
    return (f"{alert['name']} ({alert['symbol']}): {describe(alert)}. "
            f"Price {alert['met']['price']:,.2f} on {alert['met']['date']}.")
