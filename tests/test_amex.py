"""Amex extractor tests. Fixtures are the extracted text lines (trust-level sections only) of real Exhibit 99
certificates; the full documents are 1-3 MB each. Expected values were read by hand from the printed lines."""
from pathlib import Path

import pytest

from commrisk.extractors import amex

FIX = Path(__file__).parent / "fixtures" / "amex"


def lines_of(name):
    return (FIX / f"{name}.txt").read_text().splitlines()


def load(name):
    out, problems, raw = amex.build(lines_of(name))
    return out, problems, raw


def test_standard_layout_2022_08_full():
    d, problems, _ = load("2022_08_standard")
    recv = 26_897_849_650.30
    assert not problems and d["period_end"] == "2022-08-31"
    assert d["receivables"] == pytest.approx(recv)
    assert d["dq_30"] == pytest.approx(43_560_228 / recv)
    assert d["dq_60"] == pytest.approx(28_142_463 / recv)
    assert d["dq_90plus"] == pytest.approx((22_807_872 + 33_573_188) / recv)
    assert d["dq_30plus"] == pytest.approx(128_083_751 / recv)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (25_124_576.07, 13_478_735.84, 11_645_840.23))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.011478, 0.005320))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.482613, 0.278027))


def test_2016_label_ending_total_accounts_receivable_2015_12():
    d, problems, _ = load("2015_12_ending_total_accounts_receivable")
    recv = 28_486_022_445.85
    assert not problems and d["period_end"] == "2015-12-31"
    assert d["receivables"] == pytest.approx(recv)
    assert d["dq_30"] == pytest.approx(72_263_191 / recv)
    assert d["dq_90plus"] == pytest.approx((48_479_979 + 70_571_039) / recv)
    assert d["dq_30plus"] == pytest.approx(245_737_576 / recv)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"]) == pytest.approx((42_847_995.63, 17_812_939.47))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.018136, 0.010596))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.353997, 0.188031))


def test_wrapped_total_30plus_label_2019_04():
    d, problems, _ = load("2019_04_wrapped_total30")
    assert not problems
    recv = d["receivables"]
    assert d["dq_30"] == pytest.approx(76_642_425 / recv)
    assert d["dq_60"] == pytest.approx(67_015_083 / recv)
    assert d["dq_90plus"] == pytest.approx((54_648_750 + 91_034_972) / recv)
    assert d["dq_30plus"] == pytest.approx(289_341_229 / recv)  # the wrapped 'Total 30+' / 'Days Delinquent' row


def test_28_day_month_uses_actual_days_2021_02():
    # default rates annualize by 365/days and the payment rate is normalized to 30 days: 28-day February
    d, problems, raw = load("2021_02_28day_month")
    assert not problems and raw["days"] == 28
    assert d["receivables"] == pytest.approx(23_650_853_169.63)
    assert d["principal_payment_rate"] == pytest.approx(0.407063)
    assert 8_870_297_902.47 / 23_347_485_175.72 * 30 / 28 == pytest.approx(0.407063, abs=2e-6)
    assert (d["gross_chargeoff_rate"], d["portfolio_yield"]) == pytest.approx((0.020217, 0.270165))
    assert d["dq_30"] == pytest.approx(42_066_713 / 23_650_853_169.63)
    assert d["dq_30plus"] == pytest.approx(148_517_363 / 23_650_853_169.63)


def test_value_and_pct_on_one_line_2025_12():
    # from 2025-11 the layout prints '51.1365 | %' on one line
    d, problems, _ = load("2025_12_value_pipe_pct")
    assert not problems and d["period_end"] == "2025-12-31"
    assert d["receivables"] == pytest.approx(27_718_924_877.54)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"]) == pytest.approx((41_705_806.60, 15_368_895.44))
    assert (d["principal_payment_rate"], d["gross_chargeoff_rate"], d["net_chargeoff_rate"],
            d["portfolio_yield"]) == pytest.approx((0.511365, 0.018589, 0.011739, 0.303808))


def test_wrapped_beginning_principal_label_2026_05():
    d, problems, raw = load("2026_05_wrapped_beginning_principal")
    assert not problems and d["period_end"] == "2026-05-31"
    assert raw["beg_prin"] == pytest.approx(25_021_693_115.26)


def test_oct_2018_values():
    d, problems, _ = load("2018_10_receivables_jump")
    assert not problems and d["period_end"] == "2018-10-31"
    assert d["receivables"] == pytest.approx(31_856_941_353.64)
    assert d["dq_30"] == pytest.approx(82_678_458 / 31_856_941_353.64)
    assert d["dq_30plus"] == pytest.approx(238_002_210 / 31_856_941_353.64)
    assert (d["principal_payment_rate"], d["gross_chargeoff_rate"], d["portfolio_yield"]) == pytest.approx(
        (0.348868, 0.014986, 0.194194))


@pytest.mark.parametrize("name", [p.stem for p in sorted(FIX.glob("*.txt"))])
def test_identities_hold(name):
    d, problems, _ = load(name)
    assert not problems
    assert d["gross_chargeoffs_amt"] - d["recoveries_amt"] == pytest.approx(d["net_chargeoffs_amt"], abs=0.01)
    assert d["dq_30"] + d["dq_60"] + d["dq_90plus"] == pytest.approx(d["dq_30plus"], abs=2 / d["receivables"])


@pytest.mark.parametrize("field,old,new,expect", [
    ("Monthly Payment Rate", "48.2613", "49.2613", "payment rate"),
    ("Annualized Default Rate", "1.1478", "1.2478", "gross rate"),
    ("Trust Portfolio Yield", "27.8027", "77.8027", "yield out of range"),
])
def test_tampered_values_are_flagged(field, old, new, expect):
    lines = lines_of("2022_08_standard")
    i = lines.index(field)
    assert lines[i + 1] == old
    lines[i + 1] = new
    _, problems, _ = amex.build(lines)
    assert any(expect in p for p in problems), problems


def test_tampered_delinquency_bucket_is_flagged():
    lines = lines_of("2022_08_standard")
    i = lines.index("31-60 Days Delinquent")
    lines[i + 1] = "53,560,228"  # +$10M: buckets no longer sum to the printed total
    _, problems, _ = amex.build(lines)
    assert any("buckets" in p for p in problems)


def test_number_reader_handles_value_with_pipe_pct_and_wrapped_labels():
    assert amex.value_after(["Monthly Payment Rate", "51.1365 | %", "Defaulted Amount"], 0) == pytest.approx(51.1365)
    assert amex.value_after(["Beginning Principal", "Receivable Balance, incl", "25,021,693,115.26"], 0, skip=3) == \
        pytest.approx(25_021_693_115.26)
    assert amex.numbers_following(["Total 30+", "Days Delinquent", "289,341,229", "0.92", "%", "36,781", "0.23", "%", "Loss"], 0, 4) == \
        [289_341_229, 0.92, 36_781, 0.23]


class _Client:
    def __init__(self, text):
        self.text = text

    def get_text(self, url):
        return self.text


def test_extract_filing_skips_documents_without_trust_totals():
    row = amex.extract_filing(_Client("<html><body><p>NOTHING HERE</p></body></html>"),
                              {"ex99_urls": "u", "accessionNumber": "a", "filingDate": "2022-09-15"})
    assert row is None


def test_series_block_after_trust_totals_cannot_override_trust_values():
    # The certificate repeats 'Defaulted Amount', 'Recoveries', 'Monthly Payment Rate' etc. in per-series blocks
    # after the trust block. Only the first match after 'Record Date' (the Trust Totals) may be used.
    lines = lines_of("2022_08_standard")
    before, _, _ = amex.build(lines)
    decoy = ["Series 2099-X Certificates", "Defaulted Amount", "1.00", "Recoveries", "2.00", "Monthly Payment Rate", "3.0000",
             "%", "Trust Portfolio Yield", "4.0000", "%", "Ending Total Receivables", "5.00",
             "Annualized Default Rate", "9.9999", "%"]
    after, problems, _ = amex.build(lines + decoy)
    assert after == before and not problems


def test_tight_tolerances_catch_small_changes():
    # a +0.0010pt change to the printed net rate, and +$1M of recoveries, must both be flagged
    for field, old, new, expect in [("Annualized Default Rate, Net of Recoveries", "0.5320", "0.5330", "net rate"),
                                    ("Recoveries", "13,478,735.84", "14,478,735.84", "rate")]:
        lines = lines_of("2022_08_standard")
        i = lines.index(field)
        assert lines[i + 1] == old
        lines[i + 1] = new
        _, problems, _ = amex.build(lines)
        assert any(expect in p for p in problems), (field, problems)


def test_rates_have_no_float_noise():
    d, _, _ = load("2015_12_ending_total_accounts_receivable")
    assert d["net_chargeoff_rate"] == 0.010596 and d["gross_chargeoff_rate"] == 0.018136
    assert d["principal_payment_rate"] == 0.353997 and d["portfolio_yield"] == 0.188031


def test_portfolio_transfer_is_flagged_only_when_large():
    _, _, raw = load("2018_10_receivables_jump")
    note = amex.transfer_note(raw)
    assert "portfolio transfer" in note and "$7.83bn added" in note
    _, _, raw = load("2022_08_standard")
    assert amex.transfer_note(raw) == ""
    # a small removal (0.5% of beginning principal) is below the 2% threshold
    assert amex.transfer_note({"beg_prin": 26e9, "additions": 0.0, "removals": 131e6}) == ""
