"""Panel combination tests on hand-computed two-trust months."""
import pandas as pd
import pytest

from commrisk import panel


def trust_frame(name, **kw):
    base = dict(trust=name, period_end="2020-01-31", filing_date="2020-02-15", month=pd.Period("2020-01"), note="",
                receivables=1000.0, gross_chargeoffs_amt=10.0, recoveries_amt=2.0, net_chargeoffs_amt=8.0,
                dq_30=0.01, dq_60=0.005, dq_90plus=0.005, dq_30plus=0.02,
                gross_chargeoff_rate=0.12, net_chargeoff_rate=0.096, principal_payment_rate=0.2, portfolio_yield=0.25)
    base.update(kw)
    return pd.DataFrame([base])


def test_two_trusts_are_summed_and_weighted():
    a = trust_frame("a")  # BOP principal = 10*12/0.12 = 1000
    b = trust_frame("b", receivables=3000.0, gross_chargeoffs_amt=60.0, recoveries_amt=6.0, net_chargeoffs_amt=54.0,
                    gross_chargeoff_rate=0.24, principal_payment_rate=0.3, portfolio_yield=0.35,
                    dq_30plus=0.04, dq_30=0.02, dq_60=0.01, dq_90plus=0.01)  # BOP principal = 60*12/0.24 = 3000
    out = panel.combine([a, b], "x").iloc[0]
    assert out["n_trusts"] == 2 and out["receivables"] == 4000.0 and out["gross_chargeoffs_amt"] == 70.0
    assert out["gross_chargeoff_rate"] == pytest.approx((0.12 * 1000 + 0.24 * 3000) / 4000)
    assert out["principal_payment_rate"] == pytest.approx((0.2 * 1000 + 0.3 * 3000) / 4000)
    assert out["portfolio_yield"] == pytest.approx((0.25 * 1000 + 0.35 * 3000) / 4000)
    assert out["dq_30plus"] == pytest.approx((0.02 * 1000 + 0.04 * 3000) / 4000)


def test_single_trust_passes_through_and_flags_composition_change():
    f = pd.concat([trust_frame("a"), trust_frame("a", period_end="2020-02-29", month=pd.Period("2020-02")),
                   trust_frame("a", period_end="2020-03-31", month=pd.Period("2020-03"))])
    f2 = trust_frame("b", period_end="2020-03-31", month=pd.Period("2020-03"))
    out = panel.combine([f, f2], "x")
    assert out["gross_chargeoff_rate"].iloc[0] == 0.12 and list(out["n_trusts"]) == [1, 1, 2]
    assert list(out["composition_change"]) == [False, False, True]


def test_qa_flags_gap_and_bad_buckets():
    g = panel.combine([pd.concat([trust_frame("a"), trust_frame("a", period_end="2020-03-31", month=pd.Period("2020-03"))])], "x")
    assert any("gaps" in i for i in panel.qa(g))
    bad = panel.combine([trust_frame("a", dq_30plus=0.001)], "x")
    assert any("dq buckets" in i for i in panel.qa(bad))


def test_public_date_is_the_later_filing_and_qa_catches_net_above_gross():
    a, b = trust_frame("a"), trust_frame("b", filing_date="2020-02-20")
    assert panel.combine([a, b], "x")["public_date"].iloc[0] == "2020-02-20"
    bad = panel.combine([trust_frame("a", net_chargeoff_rate=0.5)], "x")
    assert any("net charge-off rate above gross" in i for i in panel.qa(bad))


def test_real_panel_known_issues_only():
    out = panel.build()
    issues = panel.qa(out)
    assert issues[0] == "wfn: gaps 2022-09..2023-05 (9 months)" and issues[1].startswith("unbalanced end months")
    assert len(issues) == 2
    s = out[out.issuer == "synchrony"].set_index("month")
    assert s.loc["2017-05", "irregular_period"] and not s.loc["2017-07", "irregular_period"] and s.loc["2016-03", "irregular_period"]
    assert s.loc["2018-09", "level_break"] and s.loc["2023-05", "level_break"] and (s.loc["2018-09", "n_trusts"], s.loc["2023-05", "n_trusts"]) == (2, 1)
