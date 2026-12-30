"""Checks for the public demo. Run on their own, because demo mode is fixed when the app starts:

    .\\.venv\\Scripts\\python.exe -m pytest demo_tests
"""
import datetime as dt
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
FOLDER = Path(tempfile.mkdtemp()) / "must-stay-missing"
os.environ["STOCK_ANALYZER_DEMO"] = "1"
os.environ["STOCK_ANALYZER_DATA"] = str(FOLDER)
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import ai  # noqa: E402
import data  # noqa: E402
import sample_data  # noqa: E402

PAGES = ["stock", "screener", "strategy", "my_portfolio", "my_alerts"]
TABS = ["Overview", "Financials", "Valuation", "Checklist", "Peers", "Compare"]


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    connect = socket.socket.connect

    def local_only(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1"):
            raise AssertionError(f"The demo tried to reach {address}")
        return connect(self, address)
    monkeypatch.setattr(socket.socket, "connect", local_only)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail(f"The demo looked up {a[0]}"))


@pytest.fixture(autouse=True)
def no_files():
    yield
    assert not FOLDER.exists()


def visit(page="stock"):
    app = AppTest.from_file(str(ROOT / "demo_app.py"), default_timeout=60).run()
    if page != "stock":
        app.switch_page(f"views/{page}.py").run()
    assert not app.exception and not app.error
    return app


def words(app):
    kinds = ("markdown", "html", "caption", "button", "dataframe", "multiselect", "info", "success", "warning",
             "subheader", "expander", "selectbox", "text_input")
    return " ".join(f"{getattr(e, 'label', '')} {getattr(e, 'value', '')} {getattr(e, 'options', '')} "
                    f"{getattr(e, 'body', '')} {e.proto}" for kind in kinds for e in app.get(kind))


def button(app, label):
    return next(b for b in app.button if b.label == label)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_works_and_mentions_only_the_sample_data(page):
    text = words(visit(page))
    assert "made-up companies" in text
    for word in ("Yahoo", "Telegram", "Claude", "Reliance", "Nifty", "this computer", "NSEI"):
        assert word not in text, word


def test_all_stock_tabs_open():
    app = visit()
    assert [tab.label for tab in app.tabs] == TABS
    for symbol in ("KITE.DEMO", "LANTERN.DEMO", "FOX.DEMO"):  # ordinary, a bank, and one making a loss
        app.session_state["query"] = symbol
        for tab in TABS:
            app.session_state["stock-tab"] = tab
            app.run()
            assert not app.exception and not app.error, (symbol, tab)
        assert "Yahoo" not in words(app)


def test_visitors_never_see_each_others_changes():
    first, second = visit("my_portfolio"), visit("my_portfolio")
    first.selectbox(key="buy-company").set_value("GEAR.DEMO")
    first.number_input(key="buy-quantity").set_value(7777)
    first.number_input(key="buy-price").set_value(123)
    first.run()
    button(first, "Add purchase").click().run()
    assert not first.exception and not first.error
    assert "GEAR.DEMO" in {p["symbol"] for p in first.session_state["demo-data"]["purchases"]}
    second.run()
    third = visit("my_portfolio")
    for other in (second, third):
        assert "GEAR.DEMO" not in {p["symbol"] for p in other.session_state["demo-data"]["purchases"]}
        assert not any("GEAR.DEMO" in set(table.value.get("Symbol", [])) for table in other.dataframe)


def test_reset_puts_the_starting_data_back():
    app = visit("my_alerts")
    app.session_state["demo-data"]["alerts"].clear()
    app.session_state["demo-data"]["limits"]["roe"] = 40
    button(app, "Reset demo").click().run()
    assert len(app.session_state["demo-data"]["alerts"]) == 2
    assert app.session_state["demo-data"]["limits"]["roe"] == 15
    assert not app.exception


def test_ai_can_never_be_called():
    class Client:
        def __getattr__(self, name):
            pytest.fail("Claude was called")
    with pytest.raises(ai.NotSetUp):
        ai.summarise({}, client=Client())


def test_the_ai_library_is_not_loaded_by_the_pages():
    code = ("import os, sys; from streamlit.testing.v1 import AppTest; "
            "app = AppTest.from_file('demo_app.py', default_timeout=60).run(); "
            "sys.exit(bool(app.exception) or 'anthropic' in sys.modules)")
    assert subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True).returncode == 0


def test_past_prices_do_not_change_when_days_are_added():
    today = sample_data._today()
    earlier = sample_data._close("KITE.DEMO", today - dt.timedelta(days=30))
    assert earlier.equals(sample_data._close("KITE.DEMO", today)[earlier.index])


def test_figures_agree_with_each_other():
    for symbol in sample_data.COMPANIES:
        info, prices, results = data.company_info(symbol), data.price_history(symbol), data.annual_results(symbol)
        shares = info["marketCap"] / prices["Close"].iloc[-1]
        assert info["trailingEps"] * shares == pytest.approx(
            data.quarterly_results(symbol)["Net profit"].iloc[-4:].sum())
        assert len(results) == 4 and (results["Revenue"] > 0).all()
        assert (prices["High"] >= prices[["Open", "Close"]].max(axis=1)).all()
        assert (prices["Low"] <= prices[["Open", "Close"]].min(axis=1)).all()
        assert info["fiftyTwoWeekLow"] <= prices["Close"].iloc[-1] <= info["fiftyTwoWeekHigh"]
