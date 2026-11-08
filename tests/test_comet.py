"""COMET extractor tests on real Exhibit 99.1 files, one per layout/quirk. Expected values were read by hand
from the source documents (printed payment rate, yield, defaulted amounts and rates)."""
from pathlib import Path

import pytest

from commrisk.extractors import comet
from commrisk.extractors.base import glue_markers, html_lines

FIX = Path(__file__).parent / "fixtures" / "comet"


def load(name):
    lines = glue_markers(html_lines((FIX / name).read_text()))
    return comet.parse(lines)


def test_row_layout_2022_08_full():
    d, problems = load("2022_08_row_layout.htm")
    recv = 21_362_337_441.03
    assert not problems and d["period_end"] == "2022-08-31"
    assert d["receivables"] == pytest.approx(recv)
    assert d["dq_30"] == pytest.approx(69_433_058.77 / recv)
    assert d["dq_60"] == pytest.approx(47_987_582.37 / recv)
    assert d["dq_90plus"] == pytest.approx((38_418_830.60 + 34_857_844.55 + 28_871_501.67) / recv)
    assert d["dq_30plus"] == pytest.approx(219_568_817.96 / recv)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (35_598_718.47, 19_778_477.46, 15_820_241.01))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0202, 0.0090))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.4994, 0.2687))


def test_vertical_layout_2016_03_full():
    d, problems = load("2016_03_vertical.htm")
    recv = 28_401_346_763.79
    assert not problems and d["period_end"] == "2016-03-31"
    assert d["receivables"] == pytest.approx(recv)
    assert d["dq_30"] == pytest.approx(166_651_426.63 / recv)
    assert d["dq_60"] == pytest.approx(114_932_301.73 / recv)
    assert d["dq_90plus"] == pytest.approx((99_782_796.67 + 94_173_381.44 + 90_524_056.05) / recv)
    assert d["dq_30plus"] == pytest.approx(566_063_962.52 / recv)
    assert (d["gross_chargeoffs_amt"], d["recoveries_amt"], d["net_chargeoffs_amt"]) == pytest.approx(
        (90_156_501.97, 43_207_465.01, 46_949_036.96))
    assert (d["gross_chargeoff_rate"], d["net_chargeoff_rate"]) == pytest.approx((0.0384, 0.0200))
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((0.2842, 0.2328))


def test_first_statement_has_no_net_lines_so_net_is_derived_and_flagged():
    d, problems = load("2015_12_no_net_lines.htm")
    assert d["period_end"] == "2015-12-31"
    assert d["gross_chargeoffs_amt"] == pytest.approx(88_466_150.34)
    assert d["net_chargeoffs_amt"] == pytest.approx(d["gross_chargeoffs_amt"] - d["recoveries_amt"])
    assert d["net_chargeoff_rate"] > 0 and any("derived" in p for p in problems)
    assert len(problems) == 1  # nothing else wrong
    assert (d["gross_chargeoff_rate"], d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx(
        (0.0364, 0.2927, 0.2338))


@pytest.mark.parametrize("name,period,gross,rate,ppr,yld", [
    ("2016_09_ppr_label_wrap.htm", "2016-09-30", 72_901_859.90, None, 0.2816, 0.2180),   # label wraps before 'Payment Rate'
    ("2016_12_wrapped_90_119.htm", "2016-12-31", 81_104_954.52, None, 0.3000, 0.2284),   # '4) 90' / '- 119 Days'
    ("2017_07_rate_before_label_tail.htm", "2017-07-31", 74_068_413.45, None, 0.3001, 0.2255),
    ("2017_11_ppr_of_wrap.htm", "2017-11-30", 76_691_998.23, None, 0.2954, 0.2259),      # 'Percent' / 'of' / '$'
    ("2018_06_bare_markers.htm", "2018-06-30", 75_850_818.98, 0.0346, 0.3280, 0.2317),    # marker on its own line
    ("2018_08_pct60_quirk.htm", "2018-08-31", 87_732_798.54, None, 0.3358, 0.2348),
])
def test_layout_variants_parse_cleanly(name, period, gross, rate, ppr, yld):
    d, problems = load(name)
    assert not problems, problems
    assert d["period_end"] == period
    assert d["gross_chargeoffs_amt"] == pytest.approx(gross)
    assert (d["principal_payment_rate"], d["portfolio_yield"]) == pytest.approx((ppr, yld))
    if rate:
        assert d["gross_chargeoff_rate"] == pytest.approx(rate)


def test_wrapped_90_119_bucket_values_2016_12():
    d, _ = load("2016_12_wrapped_90_119.htm")
    recv = d["receivables"]
    assert d["dq_30"] == pytest.approx(180_892_810.44 / recv)
    assert d["dq_60"] == pytest.approx(131_197_521.45 / recv)
    # 90+ = 90-119 + 120-149 + 150+, printed on the wrapped rows
    assert d["dq_90plus"] == pytest.approx((111_750_872.13 + 96_573_894.63 + 84_788_158.47) / recv)
    assert d["dq_30plus"] == pytest.approx(605_203_257.12 / recv)


def test_printed_60plus_pct_quirk_does_not_block_2018_08():
    # printed 60+ pct is 1.29 but its own amounts give 1.2844; we use the amounts (total reconciles)
    d, problems = load("2018_08_pct60_quirk.htm")
    assert not problems
    assert (d["dq_60"] + d["dq_90plus"]) * 100 == pytest.approx(1.2844, abs=0.0005)
    assert d["dq_30plus"] * 100 == pytest.approx(1.87, abs=0.006)  # printed 30+ pct matches


@pytest.mark.parametrize("name", [p.name for p in sorted(FIX.glob("*.htm"))])
def test_identities_hold(name):
    d, _ = load(name)
    assert d["gross_chargeoffs_amt"] - d["recoveries_amt"] == pytest.approx(d["net_chargeoffs_amt"], abs=0.02)
    assert d["dq_30"] + d["dq_60"] + d["dq_90plus"] == pytest.approx(d["dq_30plus"])
    assert d["gross_chargeoff_rate"] > d["net_chargeoff_rate"] > 0


def test_additional_principal_receivables_enter_the_rate_base_2022_11():
    # $1.99bn of additional principal receivables: payment rate prints 46.51% on (beginning + additional);
    # on beginning alone it would be ~50.89%. Identity checks only pass with the right base.
    d, problems = load("2022_11_additional_principal.htm")
    assert not problems and d["period_end"] == "2022-11-30"
    assert d["principal_payment_rate"] == pytest.approx(0.4651)


def test_gross_rate_pinned_2016_12():
    d, _ = load("2016_12_wrapped_90_119.htm")
    assert d["gross_chargeoff_rate"] == pytest.approx(0.0350)


class _Client:
    def __init__(self, docs):
        self.docs = docs

    def get_text(self, url):
        return self.docs[url]


def test_extract_filing_uses_ex99_1_even_when_ex99_2_is_listed_first_and_flags_known_event():
    ex991 = (FIX / "2018_08_pct60_quirk.htm").read_text()
    ex992 = "<html><body>EX-99.2 CARD SERIES SCHEDULE TO MONTHLY NOTEHOLDERS' STATEMENT Total Class A</body></html>"
    client = _Client({"u2": ex992, "u1": ex991})
    row = comet.extract_filing(client, {"ex99_urls": "u2;u1", "accessionNumber": "a", "filingDate": "2018-09-17"})
    assert row.source_url == "u1" and row.period_end == "2018-08-31"
    assert "deceased-cardholder" in row.note
    assert comet.extract_filing(_Client({"u2": ex992}), {"ex99_urls": "u2", "accessionNumber": "a", "filingDate": "x"}) is None
