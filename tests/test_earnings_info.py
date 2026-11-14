"""Event construction tests on a tiny synthetic IBES history: timing must be strictly pre-filing / pre-announcement."""
import pandas as pd
import pytest

from commrisk import earnings_info as ei


def ibes():
    snaps = [("2020-01-16", 1.00), ("2020-02-20", 0.95), ("2020-03-19", 0.90), ("2020-04-16", 0.80)]
    return pd.DataFrame({"issuer": "x", "ticker": "X", "statpers": [pd.Timestamp(s) for s, _ in snaps],
                         "fpedats": pd.Timestamp("2020-03-31"), "numest": 10, "meanest": [m for _, m in snaps],
                         "medest": 0, "stdev": 0.1, "actual": 0.60, "anndats_act": pd.Timestamp("2020-04-21")})


def sig():
    rows = []
    for m, pub, st in (("2020-01", "2020-02-15", 1.0), ("2020-02", "2020-03-16", 2.0),
                       ("2020-03", "2020-04-15", 3.0), ("2020-04", "2020-05-15", 4.0)):
        rows.append({"issuer": "x", "month": m, "public_date": pub, "stress": st})
    return pd.DataFrame(rows)


def test_surprise_uses_last_consensus_before_announcement_and_reports_before_it():
    ev = ei.events(sig(), ibes())
    assert list(ev["month_in_qtr"]) == [1, 2, 3]            # the Apr report (filed after the release) is excluded
    assert ev["surprise"].iloc[0] == pytest.approx((0.60 - 0.80) / 0.80)   # 04-16 snapshot is the last before 04-21
    assert ev["beat"].iloc[0] == 0.0


def test_revision_base_precedes_filing_and_end_is_within_35_days():
    ev = ei.events(sig(), ibes()).set_index("month_in_qtr")
    # month-1 report public 2020-02-15: base = 01-16 snapshot (1.00); end = last snapshot <= 03-21 and > filing = 03-19 (0.90)
    assert ev.loc[1, "revision"] == pytest.approx((0.90 - 1.00) / 1.00)
    # month-3 report public 04-15: base = 03-19 (0.90), end = 04-16 (0.80)
    assert ev.loc[3, "revision"] == pytest.approx((0.80 - 0.90) / 0.90)
    assert ev.loc[3, "days_before"] == 6
