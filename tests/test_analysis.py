import pandas as pd
import pytest

import analysis


def series(values, start="2024-01-01", freq="D"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq=freq), dtype=float)


def test_rsi_extremes_and_balance():
    assert analysis.rsi(series(range(1, 40))).iloc[-1] == pytest.approx(100)
    assert analysis.rsi(series(range(40, 1, -1))).iloc[-1] == pytest.approx(0)
    assert analysis.rsi(series([10, 11] * 100)).iloc[-1] == pytest.approx(50, abs=3)


def test_risk_return():
    close = pd.Series([100.0, 200.0, 121.0],
                      index=pd.to_datetime(["2022-01-01", "2023-01-01", "2024-01-01"]))
    stats = analysis.risk_return(close)
    assert stats["cagr"] == pytest.approx(10, abs=0.05)
    assert stats["max_drawdown"] == pytest.approx(-39.5)


def test_short_period_is_not_annualised():
    assert analysis.risk_return(series([100, 110]))["cagr"] is None


def test_growth_rate():
    assert analysis.growth_rate(pd.Series([100, 110, 121])) == pytest.approx(10)
    assert analysis.growth_rate(pd.Series([-5, 10])) is None
    assert analysis.growth_rate(pd.Series([10])) is None


def test_rebase_uses_first_common_date():
    out = analysis.rebase({"A": series([10, 20, 40]), "B": series([5, 10], start="2024-01-02")})
    assert out.index[0] == pd.Timestamp("2024-01-02")
    assert out["A"].tolist() == [100, 200]
    assert out["B"].tolist() == [100, 200]


@pytest.mark.parametrize("bad", [None, "Infinity", float("nan"), "abc"])
def test_number_rejects_bad_values(bad):
    assert analysis.number(bad) is None


def run_checklist(info, profit=(10, 10.5)):
    close = series(range(100, 400))
    prices = analysis.add_indicators(pd.DataFrame({"Close": close}))
    results = pd.DataFrame({"Revenue": [100, 120], "Net profit": list(profit)})
    return {c["rule"]: c for c in analysis.judge(analysis.measure(info, prices, results))}


def test_checklist_units_and_outcomes():
    checks = run_checklist({"returnOnEquity": 0.2, "debtToEquity": 44.0, "trailingPE": 30})
    assert checks["Return on equity is at least 15%"]["value"] == "20.0%"
    assert checks["Debt is up to 1 times equity"]["passed"] is True
    assert checks["Price is up to 25 times earnings (P/E)"]["passed"] is False
    assert checks["Revenue grew at least 10% a year"]["passed"] is True
    assert checks["Net profit grew at least 10% a year"]["passed"] is False


def test_checklist_missing_data_and_lenders():
    checks = run_checklist({"sector": "Financial Services"})
    assert checks["Return on equity is at least 15%"]["passed"] is None
    assert not any("Debt" in rule for rule in checks)


def check(short, passed, number=1.0):
    return {"short": short, "passed": passed, "number": None if passed is None else number}


def test_rank_orders_by_share_passed_and_puts_thin_data_last():
    names = analysis.CHECK_NAMES
    companies = pd.DataFrame({"Company": list("ABCDE"), "Symbol": list("ABCDE"), "Industry": "x"})
    checks = {
        "A": [check(n, False) for n in names],
        "B": [check(n, True) for n in names if n != "Debt/equity"],  # lender: 6 of 6
        "C": [check(n, True) for n in names],                        # 7 of 7
        "D": [check("ROE", True)] + [check(n, None) for n in names[1:]],
    }
    out = analysis.rank(companies, checks)  # E failed to load
    assert out["Symbol"].tolist() == ["C", "B", "A", "D"]
    assert out["Rank"].tolist()[:3] == [1, 2, 3] and pd.isna(out["Rank"].iloc[3])
    assert out["Passed"].tolist() == ["7 of 7", "6 of 6", "0 of 7", "1 of 1"]
    assert pd.isna(out["Debt/equity"].iloc[1])


def test_checklist_uses_the_declared_names():
    assert [c["short"] for c in run_checklist({}).values()] == analysis.CHECK_NAMES


def test_losses_fail_instead_of_counting_as_missing():
    checks = {c["short"]: c for c in run_checklist({"trailingEps": -5}, profit=(10, -2)).values()}
    assert checks["P/E"]["passed"] is False and checks["P/E"]["value"] == "Loss"
    assert checks["Profit growth"]["passed"] is False
    # A past loss followed by profit has no meaningful growth rate.
    recovered = {c["short"]: c for c in run_checklist({}, profit=(-2, 10)).values()}
    assert recovered["Profit growth"]["passed"] is None


def test_limits_change_the_outcome():
    close = series(range(100, 400))
    prices = analysis.add_indicators(pd.DataFrame({"Close": close}))
    results = pd.DataFrame({"Revenue": [100, 120], "Net profit": [10, 10.5]})
    measures = analysis.measure({"trailingPE": 30, "returnOnEquity": 0.12}, prices, results)
    limits = {**analysis.DEFAULT_LIMITS, "pe": 35, "roe": 12}
    before = {c["short"]: c["passed"] for c in analysis.judge(measures)}
    after = {c["short"]: c["passed"] for c in analysis.judge(measures, limits)}
    assert (before["P/E"], before["ROE"]) == (False, False)
    assert (after["P/E"], after["ROE"]) == (True, True)
