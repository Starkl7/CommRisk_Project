"""Analysis tests: the signal must not use the current or future months in its standardization."""
import numpy as np
import pandas as pd
import pytest

from commrisk import analysis


def panel(n=60, jump_at=None):
    months = pd.period_range("2016-01", periods=n, freq="M")
    rng = np.random.default_rng(0)
    nco = 0.04 + 0.002 * rng.standard_normal(n)
    if jump_at is not None:
        nco[jump_at:] += 0.05
    return pd.DataFrame({"issuer": "x", "month": months.astype(str), "net_chargeoff_rate": nco,
                         "dq_30plus": 0.02 + 0.001 * rng.standard_normal(n),
                         "public_date": (months.to_timestamp(how="end") + pd.Timedelta(days=15)).strftime("%Y-%m-%d")})


def test_signal_ignores_future_values():
    base = analysis.signal(panel())
    future = analysis.signal(panel(jump_at=50))  # change only months 50+; earlier signals must be identical
    a, b = base.set_index("month")["stress"], future.set_index("month")["stress"]
    pd.testing.assert_series_equal(a.iloc[:50], b.iloc[:50])
    assert b.iloc[50:].max() > a.iloc[50:].max()


def test_signal_needs_history_and_uses_calendar_gaps():
    s = analysis.signal(panel())
    assert s["stress"].iloc[:36].isna().all()          # 12-month change + 24 obs of history
    full = panel()
    sg = analysis.signal(full.drop(index=range(40, 45))).set_index("month")   # 2019-05 .. 2019-09 missing
    nco = full.set_index("month")["net_chargeoff_rate"]
    assert pd.isna(sg.loc["2020-05", "d12_net_chargeoff_rate"])               # its lag month is missing
    assert sg.loc["2020-10", "d12_net_chargeoff_rate"] == pytest.approx(nco["2020-10"] - nco["2019-10"])


def test_regress_recovers_a_planted_effect():
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"issuer": np.tile(list("abcde"), 60), "month": np.repeat(range(60), 5)})
    d["stress"] = rng.standard_normal(len(d))
    d["post"] = -0.02 * d["stress"] + 0.01 * rng.standard_normal(len(d))
    r = analysis.regress(d, "post")
    assert r["beta_pct_per_unit"] == pytest.approx(-2.0, abs=0.4) and r["p"] < 0.01
