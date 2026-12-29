"""Past P/E and fair value calculations: no network and no UI."""
import pandas as pd

REPORTING_DELAY = pd.Timedelta(days=60)  # results are published after the year ends


def pe_history(close: pd.Series, eps: pd.Series) -> pd.Series:
    """Price divided by the latest yearly earnings per share known on each day.

    close must be adjusted for splits but not dividends. Loss years are left out.
    """
    eps = eps.dropna().sort_index()
    if eps.empty or close.empty:
        return pd.Series(dtype=float)
    known = pd.Series(eps.values, index=eps.index + REPORTING_DELAY)
    known = known.reindex(close.index.union(known.index)).ffill().reindex(close.index)
    return (close / known.where(known > 0)).dropna()


def pe_summary(pe: pd.Series) -> dict:
    return {"now": pe.iloc[-1], "low": pe.min(), "median": pe.median(), "high": pe.max(),
            "cheaper_days": (pe < pe.iloc[-1]).mean() * 100}


def fair_value(eps, growth, exit_pe, required, years) -> float:
    """Today's worth of selling after some years at exit_pe. Rates are percentages."""
    return eps * (1 + growth / 100) ** years * exit_pe / (1 + required / 100) ** years


def growth_needed(price, eps, exit_pe, required, years) -> float:
    """The yearly earnings growth (%) that would make today's price fair."""
    return ((price * (1 + required / 100) ** years / (eps * exit_pe)) ** (1 / years) - 1) * 100
