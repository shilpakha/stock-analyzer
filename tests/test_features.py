import datetime as dt
import json
import types

import numpy as np
import pandas as pd
import pytest

import ai
import alerts
import backtest
import check_alerts
import scans
import store
import valuation


def series(values, start="2024-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values)), dtype=float)


# Valuation

def test_pe_uses_only_earnings_already_published():
    close = series([100.0] * 200)
    eps = pd.Series([5.0, 10.0], index=pd.to_datetime(["2023-03-31", "2024-03-31"]))
    pe = valuation.pe_history(close, eps)
    assert pe["2024-05-29"] == 20  # the March 2024 result is not out yet
    assert pe["2024-05-30"] == 10
    assert valuation.pe_history(close, pd.Series(dtype=float)).empty


def test_loss_years_have_no_pe():
    eps = pd.Series([-5.0], index=pd.to_datetime(["2023-03-31"]))
    assert valuation.pe_history(series([100.0] * 5), eps).empty


def test_fair_value_and_growth_needed_agree():
    value = valuation.fair_value(eps=10, growth=10, exit_pe=20, required=10, years=5)
    assert value == pytest.approx(200)
    assert valuation.growth_needed(value, 10, 20, 10, 5) == pytest.approx(10)
    assert valuation.growth_needed(100, 10, 20, 0, 1) == pytest.approx(-50)


# Strategy testing

def test_trades_happen_at_the_close_after_the_signal():
    close = series([100, 100, 200, 400, 400])
    want = pd.Series([False, True, True, True, True], index=close.index)
    out = backtest.run(close, want, close.index[0], cost=0)
    # Signal on day 2, bought at day 3's close (200): only the 200 to 400 rise is earned.
    assert out["curves"]["Strategy"].iloc[-1] == pytest.approx(200)
    assert out["curves"]["Buy and hold"].iloc[-1] == pytest.approx(400)
    assert out["trades"] == 1


def test_costs_are_charged_on_each_trade():
    close = series([100] * 6)
    want = pd.Series([True, True, False, False, False, False], index=close.index)
    out = backtest.run(close, want, close.index[0], cost=1)
    assert out["trades"] == 2
    assert out["curves"]["Strategy"].iloc[-1] == pytest.approx(100 * 0.99 ** 2)
    assert out["curves"]["Buy and hold"].iloc[-1] == pytest.approx(99)


def test_no_strategy_can_see_the_future():
    rng = np.random.default_rng(1)
    close = series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 600))))
    for name, a, b in [("average", 50, 0), ("cross", 20, 50), ("rsi", 30, 70)]:
        full = backtest.run(close, backtest.wanted(close, name, a, b), close.index[100], 0.1)
        cut = close.iloc[:400]
        part = backtest.run(cut, backtest.wanted(cut, name, a, b), cut.index[100], 0.1)
        pd.testing.assert_frame_equal(full["curves"].iloc[:300], part["curves"], check_freq=False)


def test_rsi_rule_holds_between_buy_and_sell_levels():
    close = series(list(range(100, 60, -1)) + list(range(60, 100)))
    want = backtest.wanted(close, "rsi", 30, 70)
    assert not want.iloc[5] and want.iloc[39] and not want.iloc[-1]


# Alerts

def alert(kind, level=None, **extra):
    return {"id": kind, "symbol": "A", "name": "Company A", "kind": kind, "level": level, **extra}


@pytest.mark.parametrize("kind,level,met", [
    ("price_above", 100, True), ("price_above", 101, False),
    ("price_below", 100, True), ("price_below", 99, False),
    ("rsi_above", 60, True), ("rsi_below", 30, False),
    ("over_average", None, True), ("under_average", None, False)])
def test_alert_rules(kind, level, met):
    assert alerts.is_met(alert(kind, level), {"price": 100, "rsi": 65, "average": 90}) is met


def test_alerts_go_off_once_and_ignore_missing_figures():
    figures = {"A": {"price": 100, "rsi": float("nan"), "average": float("nan")}}
    waiting = [alert("price_above", 50), alert("rsi_below", 90), alert("under_average"),
               alert("price_below", 200, met={"date": "2025-01-01", "price": 1}),
               {**alert("price_above", 1), "symbol": "UNKNOWN"}]
    out = alerts.check(waiting, figures, dt.date(2026, 1, 2))
    assert [a["id"] for a in out] == ["price_above"]
    assert alerts.message(out[0]) == ("Company A (A): Price rises to or above 50. "
                                      "Price 100.00 on 2026-01-02.")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FOLDER", tmp_path)
    return tmp_path


def test_alert_script_sends_once_and_retries_failures(folder, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test")
    monkeypatch.setattr(check_alerts, "figures_for", lambda s: {"price": 100, "rsi": 50, "average": 90})
    sent, working = [], False

    def send(text):
        if not working:
            raise RuntimeError("down")
        sent.append(text)
    monkeypatch.setattr(check_alerts, "send_telegram", send)
    store.add_alert("A", "Company A", "price_above", 50.0)
    store.add_alert("A", "Company A", "price_above", 500.0)
    assert check_alerts.main() == 1 and sent == []
    working = True
    assert check_alerts.main() == 0 and len(sent) == 1
    assert check_alerts.main() == 0 and len(sent) == 1
    first = store.load()["alerts"][0]
    store.rearm_alerts([first["id"]])
    assert "met" not in store.load()["alerts"][0]
    store.remove_alerts([first["id"]])
    store.update_alerts([first])
    assert len(store.load()["alerts"]) == 1


def test_telegram_errors_never_show_the_token(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")

    def fail(request, timeout):
        raise OSError(f"cannot open {request.full_url}")
    monkeypatch.setattr(check_alerts.urllib.request, "urlopen", fail)
    with pytest.raises(RuntimeError) as error:
        check_alerts.send_telegram("hello")
    assert "SECRET" not in str(error.value)


# Saved scans

def test_only_todays_scans_are_used(folder):
    (folder / "scan").mkdir()
    write = lambda s, day: (folder / "scan" / f"{s}.json").write_text(
        json.dumps({"date": day, "measures": []}), encoding="utf-8")
    write("NEW", dt.date.today().isoformat())
    write("OLD", "2020-01-01")
    (folder / "scan" / "BAD.json").write_text("{", encoding="utf-8")
    assert scans.saved_today(["NEW", "OLD", "BAD", "NONE"]) == {"NEW": []}


# AI summary

def fake_client(text="### In short\nFine.", stop="end_turn"):
    sent = {}

    def create(**request):
        sent.update(request)
        block = types.SimpleNamespace(type="text", text=text)
        return types.SimpleNamespace(content=[block], stop_reason=stop)
    messages = types.SimpleNamespace(create=create)
    return types.SimpleNamespace(beta=types.SimpleNamespace(messages=messages)), sent


def test_summary_sends_only_the_given_facts():
    client, sent = fake_client()
    assert ai.summarise({"company": "A"}, client).startswith("### In short")
    assert json.loads(sent["messages"][0]["content"]) == {"company": "A"}


@pytest.mark.parametrize("text,stop", [("", "end_turn"), ("half", "max_tokens"), ("no", "refusal")])
def test_unfinished_summary_is_not_shown(text, stop):
    with pytest.raises(ai.SummaryError):
        ai.summarise({}, fake_client(text, stop)[0])
