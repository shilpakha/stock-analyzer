from datetime import date
from io import BytesIO

import openpyxl
import pandas as pd
import pytest

import analysis
import export
import portfolio
import store

DAY = pd.Timestamp("2026-12-29")


def buy(symbol, quantity, price, day="2025-01-01"):
    return {"symbol": symbol, "name": symbol, "quantity": quantity, "price": price, "date": day}


def quote(price, previous, currency="INR", sector="Energy"):
    return {"price": price, "previous": previous, "date": DAY, "currency": currency, "sector": sector}


def test_holdings_combine_purchases_of_one_company():
    table = portfolio.holdings([buy("A", 10, 100), buy("A", 10, 200), buy("B", 1, 1000)],
                               {"A": quote(300, 290), "B": quote(500, 510)})
    a = table[table["Symbol"] == "A"].iloc[0]
    assert (a["Quantity"], a["Average cost"], a["Invested"], a["Value"]) == (20, 150, 3000, 6000)
    assert (a["Profit"], a["Profit %"], a["Day change"]) == (3000, 100, 200)
    totals = portfolio.totals(table)
    assert (totals["invested"], totals["value"], totals["profit"], totals["day"]) == (4000, 6500, 2500, 190)
    assert totals["day_pct"] == pytest.approx(190 / 6310 * 100)


def test_shares_bought_today_only_move_from_the_price_paid():
    table = portfolio.holdings([buy("A", 10, 295, "2026-12-29")], {"A": quote(300, 200)})
    assert table["Day change"].iloc[0] == 50


def test_unpriced_companies_are_left_out_and_currencies_kept_apart():
    table = portfolio.holdings([buy("A", 1, 10), buy("US", 1, 10), buy("GONE", 1, 10)],
                               {"A": quote(20, 20), "US": quote(30, 30, "USD")})
    assert set(table["Symbol"]) == {"A", "US"}
    assert table["Share %"].tolist() == [100, 100]
    assert portfolio.holdings([buy("GONE", 1, 10)], {}).empty


def test_index_comparison_uses_last_close_before_the_purchase():
    index = pd.Series([100.0, 200.0], index=pd.to_datetime(["2025-01-03", "2026-12-29"]))
    # Bought on a Sunday: the Friday close applies. The 2020 purchase predates the index data.
    out = portfolio.against_index([buy("A", 10, 100, "2025-01-05"), buy("A", 1, 1, "2020-01-01")],
                                  {"A": quote(150, 150)}, index)
    assert out == {"index_value": 2000, "index_pct": 100, "own_pct": 50, "left_out": 1}
    assert portfolio.against_index([buy("A", 1, 1, "2020-01-01")], {"A": quote(1, 1)}, index) is None


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path / "data")
    return tmp_path / "data"


def test_store_round_trip(folder):
    assert store.load() == {"watchlist": [], "purchases": [], "alerts": [], "limits": analysis.DEFAULT_LIMITS}
    store.watch("TCS.NS", "TCS")
    store.watch("TCS.NS", "TCS")
    store.add_purchase("M&M.NS", "Mahindra", 5, 3000, date(2025, 1, 2))
    store.save_limits({**analysis.DEFAULT_LIMITS, "pe": 40})
    state = store.load()
    assert state["watchlist"] == [{"symbol": "TCS.NS", "name": "TCS"}]
    assert state["purchases"][0]["date"] == "2025-01-02"
    assert state["limits"]["pe"] == 40
    store.unwatch(["TCS.NS"])
    assert store.load()["watchlist"] == [] and len(store.load()["purchases"]) == 1


def test_damaged_file_is_never_overwritten(folder):
    folder.mkdir()
    (folder / "portfolio.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(RuntimeError):
        store.watch("TCS.NS", "TCS")
    assert (folder / "portfolio.json").read_text(encoding="utf-8") == "{broken"


def test_workbook_contents():
    file = export.workbook({"One": pd.DataFrame({"Name": ["=1+1", "B"], "Amount": [1234.5, None]}),
                            "Empty": pd.DataFrame({"Name": []})})
    book = openpyxl.load_workbook(BytesIO(file))
    assert book.sheetnames == ["One", "Empty"]
    assert (book["One"]["A2"].value, book["One"]["A2"].data_type) == ("=1+1", "s")
    assert book["One"]["B2"].value == 1234.5 and book["One"].freeze_panes == "A2"
