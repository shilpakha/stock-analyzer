import pandas as pd
import peewee
import pytest

import data


def test_bank_revenue_row_is_used_and_years_are_sorted():
    stmt = pd.DataFrame(
        {pd.Timestamp("2026-03-31"): [20, 5], pd.Timestamp("2025-03-31"): [10, 4],
         pd.Timestamp("2024-03-31"): [None, None]},
        index=["Operating Revenue", "Net Income"])
    out = data.tidy_results(stmt)
    assert out["Revenue"].tolist() == [10, 20]
    assert out["Net profit"].tolist() == [4, 5]


def test_missing_statement_gives_empty_table():
    out = data.tidy_results(pd.DataFrame())
    assert out.empty and list(out.columns) == ["Revenue", "Net profit"]


def test_nse_listing_of_top_company_comes_first():
    us, nse = {"symbol": "INFY", "name": "Infosys"}, {"symbol": "INFY.NS", "name": "Infosys"}
    other = {"symbol": "XYZ.NS", "name": "Other"}
    assert data.prefer_nse([us, nse]) == [nse, us]
    assert data.prefer_nse([us, other]) == [us, other]
    assert data.prefer_nse([]) == []


def test_brief_cache_error_is_retried(monkeypatch):
    monkeypatch.setattr(data, "RETRY_WAITS", (0, 0))
    calls = []

    @data.retry_cache_errors
    def fetch(failures):
        calls.append(1)
        if len(calls) <= failures:
            raise peewee.OperationalError("disk I/O error")
        return "ok"

    assert fetch(2) == "ok"
    calls.clear()
    with pytest.raises(peewee.OperationalError):  # a lasting error is still reported
        fetch(99)
    assert len(calls) == 3
