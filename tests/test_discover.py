"""Discover extractor tests on real Exhibit 99.1 files (one per layout). Expected values were read by
hand from the source documents; the cross-checks (gross - recoveries = net, buckets sum to total) are
the identities the parser itself relies on."""
from pathlib import Path

import pytest

from commrisk.extractors import discover
from commrisk.extractors.base import html_lines

FIX = Path(__file__).parent / "fixtures" / "discover"


def load(name):
    lines = html_lines((FIX / name).read_text())
    data, note = discover.parse(lines), ""
    if discover.validate(data):
        data, note = discover.parse_scrambled(lines)
    return data, note


def test_adjacent_layout_2016_01():
    d, note = load("2016_01_adjacent.htm")
    assert d["period_end"] == "2015-12-31" and not note
    assert d["receivables"] == pytest.approx(28_873_470_690.58)
    assert d["dq_30"] == pytest.approx(116_860_811.10 / 28_873_470_690.58)
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0251, 0.0162))
    assert d["gross_chargeoffs_amt"] == pytest.approx(58_324_016.84)
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.2273, 0.1420))


def test_scrambled_pct_prefix_2017_02():
    d, note = load("2017_02_scrambled_pctprefix.htm")
    assert d["period_end"] == "2017-01-31" and not note
    assert d["dq_30"] == pytest.approx(152_216_332.55 / 30_747_753_149.15)
    assert d["dq_30plus"] == pytest.approx(509_392_905.56 / 30_747_753_149.15)
    assert d["gross_chargeoffs_amt"] == pytest.approx(71_106_439.50)
    assert d["net_chargeoffs_amt"] == pytest.approx(52_762_040.91)
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0273, 0.0202))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.2230, 0.1343))


def test_flat_pct_suffix_2022_02():
    d, note = load("2022_02_flat_pctsuffix.htm")
    assert d["period_end"] == "2022-01-31" and not note
    assert d["receivables"] == pytest.approx(24_265_167_315.22)
    assert d["dq_30"] == pytest.approx(80_227_234.58 / 24_265_167_315.22)
    assert d["dq_90plus"] == pytest.approx((44_786_491.84 + 37_466_875.57 + 33_952_647.93) / 24_265_167_315.22)
    assert d["gross_chargeoffs_amt"] == pytest.approx(41_241_506.64)
    # values print as '$22.9M $18.3M' but the rates (0.88% recoveries / 1.10% net of 1.98% gross) fix the labels
    assert d["recoveries_amt"] == pytest.approx(18_332_902.53)
    assert d["net_chargeoffs_amt"] == pytest.approx(22_908_604.11)
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0198, 0.0110))


def test_fused_total_pct_2018_10():
    # total pct is fused to its amount in this report ('$488,989,432.641.64 %'); buckets use printed order
    d, note = load("2018_10_no_pct.htm")
    recv = 32_124_369_279.63
    assert not note
    assert d["dq_30"] == pytest.approx(151_678_355.42 / recv)
    assert d["dq_60"] == pytest.approx(109_802_703.75 / recv)
    assert d["dq_90plus"] == pytest.approx((86_304_220.80 + 71_887_226.83 + 67_487_532.19) / recv)


@pytest.mark.parametrize("name", ["2016_01_adjacent.htm", "2017_02_scrambled_pctprefix.htm",
                                  "2018_10_no_pct.htm", "2022_02_flat_pctsuffix.htm"])
def test_internal_identities(name):
    d, _ = load(name)
    assert d["gross_chargeoffs_amt"] - d["recoveries_amt"] == pytest.approx(d["net_chargeoffs_amt"], abs=0.02)
    assert d["dq_30"] + d["dq_60"] + d["dq_90plus"] == pytest.approx(d["dq_30plus"])
    assert d["dq_30"] > d["dq_60"] > 0 and 0.05 < d["portfolio_yield"] < 0.30


@pytest.mark.parametrize("name", ["2016_01_adjacent.htm", "2017_02_scrambled_pctprefix.htm",
                                  "2018_10_no_pct.htm", "2022_02_flat_pctsuffix.htm"])
def test_net_and_recoveries_not_swapped(name):
    d, _ = load(name)
    # net/gross must match the reported rate ratio (recoveries ~25% of gross, net ~75%)
    assert d["net_chargeoffs_amt"] / d["gross_chargeoffs_amt"] == pytest.approx(
        d["net_chargeoff_rate"] / d["gross_chargeoff_rate"], abs=0.02)


def test_heading_typo_2019_05_is_parsed():
    # PDF-to-text dropped the space: 'DelinquencySummary'. Values read by hand from the report.
    d, note = load("2019_06_typo_DelinquencySummary.htm")
    assert d["period_end"] == "2019-05-31" and not note
    assert d["receivables"] == pytest.approx(31_315_641_756.21)
    assert d["dq_30"] == pytest.approx(133_391_461.75 / 31_315_641_756.21)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (75_957_609.84, 21_181_095.91, 54_776_513.94))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0294, 0.0212))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.2214, 0.1517))


def test_recoveries_can_exceed_net_2021_11():
    # rates print gross 1.92 / recoveries 0.99 / net 0.93; amounts print as net then recoveries
    d, note = load("2021_12_recoveries_gt_net.htm")
    assert d["period_end"] == "2021-11-30"
    assert d["net_chargeoff_rate"] == pytest.approx(0.0093)
    assert d["recoveries_amt"] == pytest.approx(20_136_000, rel=0.002)
    assert d["net_chargeoffs_amt"] == pytest.approx(18_860_000, rel=0.002)
    assert d["recoveries_amt"] > d["net_chargeoffs_amt"]


def test_recoveries_can_exceed_net_2022_03():
    d, note = load("2022_04_recoveries_gt_net.htm")
    assert d["period_end"] == "2022-03-31"
    assert d["net_chargeoff_rate"] == pytest.approx(0.0108)
    assert d["recoveries_amt"] == pytest.approx(21_613_000, rel=0.002)
    assert d["net_chargeoffs_amt"] == pytest.approx(21_296_000, rel=0.002)


def test_validate_flags_missing_and_bad_values():
    assert discover.validate({}) and "missing" in discover.validate({})[0]
    good, _ = load("2022_02_flat_pctsuffix.htm")
    assert discover.validate(good) == []
    assert "yield out of range" in discover.validate({**good, "portfolio_yield": 5.3})


def test_pct_parser_ignores_amount_cents():
    # '905.56 %1.66' must not read the cents of an amount as a percentage
    assert discover._pcts("Total 72,199 $509,392,905.56 %1.66 $0.00 %0.23") == [1.66, 0.23]
    assert discover._pcts("0.33% 0.26% 1.07 %") == [0.33, 0.26, 1.07]


def test_manual_transcription_dec_2020_is_consistent():
    # Row transcribed from images (the 2020-12 certificate is JPG pages on EDGAR); checks use only the
    # report's own identities, not the transcription itself.
    row = discover.manual_row({"accessionNumber": "0001407200-21-000003", "filingDate": "2021-01-14"})
    assert row is not None and row.period_end == "2020-12-31"
    assert row.note == "transcribed from image"  # validate() found no problems
    recv = 27_296_209_857.37
    assert row.receivables == pytest.approx(recv)
    assert row.dq_30 == pytest.approx(102_280_181.94 / recv)
    assert row.dq_60 == pytest.approx(80_443_032.55 / recv)
    assert row.dq_90plus == pytest.approx((70_955_759.70 + 53_424_535.23 + 50_759_677.65) / recv)
    assert (row.gross_chargeoffs_amt, row.recoveries_amt, row.net_chargeoffs_amt) == pytest.approx(
        (52_380_015.01, 17_359_473.95, 35_020_541.06))
    assert (row.gross_chargeoff_rate, row.net_chargeoff_rate) == (0.0236, 0.0158)
    assert (row.principal_payment_rate, row.portfolio_yield) == (0.2575, 0.1380)
    assert row.dq_30plus == pytest.approx(357_863_187.07 / recv)
    assert row.dq_30plus == pytest.approx(0.0131, abs=0.00005)           # printed total 1.31%
    assert (row.dq_60 + row.dq_90plus) == pytest.approx(0.0094, abs=0.0001)  # printed 60+ pct 0.94%
    assert discover.manual_row({"accessionNumber": "0000000000-00-000000", "filingDate": "x"}) is None


def test_ambiguous_recoveries_net_is_blanked_not_guessed():
    # gross 100.00, recoveries/net 49.80 and 50.20: rates 2.00 / 1.00 / 1.00 cannot say which is which
    text = "Delinquency Percentage (60+ Days): 0.9% Total $100.00 $50.20 $49.80 2.00% 1.00% 1.00% (1) For Section 1"
    part, note = discover._chargeoffs_scrambled(text)
    assert "ambiguous" in note and "recoveries_amt" not in part and "net_chargeoffs_amt" not in part
    assert discover.validate({**part, "period_end": "x"})  # flagged as missing downstream
