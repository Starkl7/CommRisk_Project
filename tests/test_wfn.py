"""WFN extractor tests. Fixtures are the extracted text lines of real Monthly Noteholder's Statements, trimmed to
the header, sections III-IV and the yield rows (the 2023-06 statement is a complete flat-layout document).
Expected values were read by hand (and cross-checked with the report's own roll-forward and identities)."""
from pathlib import Path

import pytest

from commrisk.extractors import wfn
from commrisk.extractors.base import glue_markers, split_inline_items

FIX = Path(__file__).parent / "fixtures" / "wfn"


def lines_of(name):
    return split_inline_items(glue_markers((FIX / f"{name}.txt").read_text().splitlines()))


def load(name):
    return wfn.build(lines_of(name))


def test_payment_rate_base_is_widened_by_a_positive_net_addition():
    # 2021-06: +$970M net addition. Principal collections / (beg + addition) = 15.44%, not 18.16% (beg only)
    d, problems, _ = load("2021_06_net_addition")
    assert d["principal_payment_rate"] == pytest.approx(1_001_934_865.98 / (5_516_861_422.23 + 970_255_939.43), abs=1e-6)
    assert d["principal_payment_rate"] == pytest.approx(0.1544, abs=1e-4)
    assert not any("payment rate" in p for p in problems)  # printed 18.02% = total collections / widened base
    # a net removal (2018-10, -$89.8M) does not widen the base
    d2, _, _ = load("2018_10_ten_series")
    assert d2["principal_payment_rate"] == pytest.approx(903_514_396.17 / 7_335_691_394.82, abs=1e-6)


def test_row_layout_2024_04_full():
    d, problems, _ = load("2024_04_row_layout")
    end = 5_420_864_931.04
    assert not problems and d["period_end"] == "2024-04-30"
    assert d["receivables"] == pytest.approx(end)
    # delinquency: 31-60, 61-90 and 91+ as a share of END principal receivables; 1-30 days excluded
    assert d["dq_30"] == pytest.approx(76_198_324.76 / end)
    assert d["dq_60"] == pytest.approx(63_016_628.78 / end)
    assert d["dq_90plus"] == pytest.approx((58_474_892.38 + 48_742_767.48 + 44_459_481.63) / end)
    assert d["dq_30plus"] == pytest.approx((490_192_469.34 - 199_300_374.31) / end)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (46_605_703.98, 10_058_146.45, 36_547_557.53))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.1032, 0.0809))
    # principal-only payment rate computed from amounts (the printed 15.26% includes finance charges)
    assert d["principal_payment_rate"] == pytest.approx(691_746_952.36 / 5_587_441_490.73, abs=1e-6)
    assert d["portfolio_yield"] == pytest.approx(0.3462)


def test_vertical_multi_series_layout_2019_04():
    d, problems, raw = load("2019_04_vertical_eleven_series")
    assert not problems and d["period_end"] == "2019-04-30"
    assert d["receivables"] == pytest.approx(7_337_911_966.30)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (66_242_077.69, 9_515_202.42, 56_726_875.27))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.1083, 0.0928))
    assert d["principal_payment_rate"] == pytest.approx(906_248_039.46 / 7_339_847_486.17, abs=1e-6)
    assert len(raw["yields"]) == 11 and d["portfolio_yield"] == pytest.approx(0.3455)


def test_first_statement_2015_12():
    d, problems, raw = load("2015_12_first")
    assert not problems and d["period_end"] == "2015-12-31"
    assert d["receivables"] == pytest.approx(7_063_075_504.23)
    assert d["dq_30"] == pytest.approx(102_556_832.22 / 7_063_075_504.23)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (45_896_676.88, 20_473_922.76, 25_422_754.12))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0780, 0.0432))
    assert d["principal_payment_rate"] == pytest.approx(1_021_746_621.47 / 6_555_469_391.87, abs=1e-6)
    assert len(raw["yields"]) == 12 and d["portfolio_yield"] == pytest.approx(0.3284)


def test_median_ignores_an_outlier_series_yield_2017_08():
    # one of 12 series prints 18.15% (a series in a different state); the other eleven print ~35.94-35.95%
    d, problems, raw = load("2017_08_outlier_series_yield")
    assert not problems and min(raw["yields"]) == 18.15
    assert d["portfolio_yield"] == pytest.approx(0.3594)


def test_net_removal_sign_and_rollforward_2018_10():
    d, problems, raw = load("2018_10_ten_series")
    assert not problems and raw["net_add"] == pytest.approx(-89_829_259.24)  # a removal, printed in parentheses
    assert d["receivables"] == pytest.approx(7_295_929_676.02)
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.1025, 0.0834))
    assert d["portfolio_yield"] == pytest.approx(0.3397)  # nine series at 33.97, one at 29.11


def test_large_net_addition_2021_06_is_reconciled_and_yield_flagged():
    # +$970M net addition: roll-forward still ties; the printed payment rate (18.02%) uses beg + addition
    d, problems, raw = load("2021_06_net_addition")
    assert raw["net_add"] == pytest.approx(970_255_939.43)
    assert not any("roll-forward" in p or "payment rate" in p for p in problems)
    assert any("series yield 31.00% vs trust-level estimate" in p for p in problems)
    assert 1_168_949_705.54 / (5_516_861_422.23 + 970_255_939.43) == pytest.approx(0.1802, abs=1e-4)
    assert d["receivables"] == pytest.approx(6_450_734_492.70)


def test_single_amortizing_series_yield_is_flagged_2022_08():
    d, problems, raw = load("2022_08_single_series")
    assert raw["yields"] == [36.30] and d["period_end"] == "2022-08-31"
    assert any("trust-level estimate" in p for p in problems)
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0643, 0.0526))
    assert d["gross_chargeoffs_amt"] == pytest.approx(32_644_050.24)


def test_flat_inline_layout_2023_06():
    # the whole statement is 11 long lines of inline '(a) Label $value (b) ...' items
    raw_lines = glue_markers((FIX / "2023_06_flat_inline.txt").read_text().splitlines())
    assert len(raw_lines) == 11
    d, problems, _ = wfn.build(split_inline_items(raw_lines))
    end = 5_940_180_128.94
    assert not any("roll-forward" in p for p in problems) and d["period_end"] == "2023-06-30"
    assert d["receivables"] == pytest.approx(end)
    assert d["dq_30"] == pytest.approx(91_262_140.59 / end)
    assert d["dq_60"] == pytest.approx(69_909_274.57 / end)
    assert d["dq_90plus"] == pytest.approx((51_421_052.80 + 44_413_149.36 + 41_161_095.84) / end)
    assert d["recoveries_amt"] == pytest.approx(10_140_749.79)
    assert d["principal_payment_rate"] == pytest.approx(783_750_084.36 / 6_018_252_145.24, abs=1e-6)
    assert d["gross_chargeoffs_amt"] > d["net_chargeoffs_amt"] > 0 and 0.05 < d["portfolio_yield"] < 0.6
    assert d["portfolio_yield"] == pytest.approx(0.3288)  # first month of series 2023-A: prorated, flagged below
    assert any("trust-level estimate" in p for p in problems)


@pytest.mark.parametrize("name", [p.stem for p in sorted(FIX.glob("*.txt")) if p.stem != "2023_06_flat_inline"])
def test_identities_hold(name):
    d, _, _ = load(name)
    assert d["gross_chargeoffs_amt"] - d["recoveries_amt"] == pytest.approx(d["net_chargeoffs_amt"], abs=0.01)
    assert d["dq_30"] + d["dq_60"] + d["dq_90plus"] == pytest.approx(d["dq_30plus"])
    assert d["dq_30plus"] < 0.2 and 0.05 < d["portfolio_yield"] < 0.6


@pytest.mark.parametrize("label,old,new,expect", [
    ("(p) Gross Charge-Offs (principal charge-offs):", "46,605,703.98", "56,605,703.98", "gross - recoveries"),
    ("(a) Collections of Principal Receivables", "691,746,952.36", "791,746,952.36", "sections III and IV"),
    ("(f) 31-60 days delinquent (CA2)", "76,198,324.76", "86,198,324.76", "dq buckets"),
])
def test_tampered_values_are_flagged(label, old, new, expect):
    lines = lines_of("2024_04_row_layout")
    hit = [i for i, l in enumerate(lines) if l.startswith(label)]
    assert hit and old in lines[hit[0]]
    lines[hit[0]] = lines[hit[0]].replace(old, new)
    _, problems, _ = wfn.build(lines)
    assert any(expect in p for p in problems), problems


def test_signed_amount_reads_parentheses_as_negative():
    lines = ["(f) Net (Removal)/Addition of Principal Receivables: | $(92,481,744.63)", "(g) End of Month Principal Receivables"]
    assert wfn.signed_amount(lines, r"Net \(Removal\)/Addition") == pytest.approx(-92_481_744.63)
    assert wfn.signed_amount(["(f) Net (Removal)/Addition of Principal Receivables:", "$", "970,255,939.43", "(g) End"],
                             r"Net \(Removal\)/Addition") == pytest.approx(970_255_939.43)


def test_signed_amount_negative_control_positive_amount_followed_by_paren_on_later_line():
    # a ')' in a later, different item must not turn a positive amount negative
    lines = ["(f) Net (Removal)/Addition of Principal Receivables: | $970,255,939.43", "(g) End of Month Principal Receivables (a - b)"]
    assert wfn.signed_amount(lines, r"Net \(Removal\)/Addition") == pytest.approx(970_255_939.43)


class _Client:
    def __init__(self, text):
        self.text = text

    def get_text(self, url):
        return self.text


def test_body_only_10d_with_no_statement_yields_no_row():
    body = ("<html><body><p>On September 15, 2022, the Series 2019-C asset-backed term notes matured and were repaid. "
            "there is no Monthly Noteholder's Statement attached hereto.</p></body></html>")
    assert wfn.extract_filing(_Client(body), {"ex99_urls": "", "accessionNumber": "a", "filingDate": "2022-10-17"}) is None


def test_exhibits_without_the_statement_raise_instead_of_silently_dropping_a_month():
    with pytest.raises(ValueError):
        wfn.extract_filing(_Client("<html><body><p>Amendment No. 3 to service agreement</p></body></html>"),
                           {"ex99_urls": "u", "accessionNumber": "a", "filingDate": "2020-10-15"})
