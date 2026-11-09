"""Synchrony extractor tests (Master Note Trust 'synchrony' and Card Issuance Trust 'synchrony_sit').

Fixtures are the extracted text lines of real Monthly Noteholder's Statements, cut off before section VI. Expected
values were read by hand from the fixture text, not produced by the parser; they cover the layout variants that broke
earlier versions (wrapped section headings, wrapped labels, wrapped header dates, a '180' bucket split from its label).
"""
from pathlib import Path

import pytest

from commrisk.extractors import synchrony

FIX = Path(__file__).parent / "fixtures" / "synchrony"


def load(name):
    return synchrony.build((FIX / f"{name}.txt").read_text().splitlines())


# name -> (period_end, EOP total receivables, default, recoveries, gross rate %, payment rate %, yield %)
CASES = {
    "2015_12_period_ends_21st": ("2015-12-21", 15_648_427_362.82, 79_589_128.96, 13_400_824.82, 6.5135, 14.1058, 27.0085),
    "2018_10_standard": ("2018-10-31", 10_574_517_044.25, 49_857_331.13, 7_004_251.10, 5.8315, 14.4295, 24.8604),
    "2023_04_last": ("2023-04-30", 4_914_682_894.38, 15_853_587.85, 3_340_320.62, 4.0414, 20.5773, 26.2439),
    "sit_2018_09_first": ("2018-09-30", 5_575_437_152.43, 12_388_014.81, 1_692_357.10, 2.7287, 20.2753, 25.1423),
    "sit_2018_10_standard": ("2018-10-31", 5_585_602_032.45, 15_330_942.71, 2_187_860.61, 3.4177, 20.4415, 25.3849),
    "sit_2019_12_wrapped_headings": ("2019-12-31", 7_861_752_175.78, 29_436_516.74, 4_603_286.48, 6.4712, 24.9756, 29.8141),
    "sit_2021_12_wrapped_dates_split_180": ("2021-12-31", 7_974_418_602.28, 16_117_073.90, 4_411_829.76, 2.5312, 27.0079, 25.8369),
    "sit_2024_06_wrapped_labels": ("2024-06-30", 8_809_033_996.34, 40_745_074.20, 6_312_189.38, 5.6683, 23.4108, 28.2438),
    "sit_2026_09_latest": ("2026-09-30", 11_253_241_510.27, 45_727_874.34, 10_792_845.00, 5.0553, 24.4602, 28.2953),
}


@pytest.mark.parametrize("name", CASES)
def test_core_fields_and_no_flags(name):
    period, eop, gross, recov, grate, pay, yld = CASES[name]
    d, problems = load(name)
    assert not problems
    assert d["period_end"] == period and d["receivables"] == pytest.approx(eop)
    assert d["gross_chargeoffs_amt"] == pytest.approx(gross) and d["recoveries_amt"] == pytest.approx(recov)
    assert d["net_chargeoffs_amt"] == pytest.approx(gross - recov, abs=0.01)
    assert d["gross_chargeoff_rate"] == pytest.approx(grate / 100, abs=1e-6)
    assert d["principal_payment_rate"] == pytest.approx(pay / 100, abs=1e-6)
    assert d["portfolio_yield"] == pytest.approx(yld / 100, abs=1e-6)
    assert d["dq_30plus"] >= d["dq_90plus"] > 0 and d["dq_30"] > 0 and d["dq_60"] > 0


def test_delinquency_buckets_master_note_trust_2018_10():
    d, _ = load("2018_10_standard")
    # 30-59 0.9082%, 60-89 0.6787%, 90+ = 0.5330 + 0.4688 + 0.3625 + 0 ; the 1-29 day bucket is excluded
    assert d["dq_30"] == pytest.approx(0.009082, abs=1e-6)
    assert d["dq_60"] == pytest.approx(0.006787, abs=1e-6)
    assert d["dq_90plus"] == pytest.approx(0.013643, abs=1e-6)
    assert d["dq_30plus"] == pytest.approx(0.029512, abs=1e-6)
    assert (d["net_chargeoffs_amt"], d["net_chargeoff_rate"]) == pytest.approx((42_853_080.03, 0.050123), abs=1e-6)


def test_delinquency_buckets_issuance_trust_2018_10():
    d, _ = load("sit_2018_10_standard")
    # 30-59 0.8671%, 60-89 0.6616%, 90+ = 0.5452 + 0.3462 + 0.2171 + 0
    assert d["dq_30"] == pytest.approx(0.008671, abs=1e-6)
    assert d["dq_60"] == pytest.approx(0.006616, abs=1e-6)
    assert d["dq_90plus"] == pytest.approx(0.011085, abs=1e-6)
    assert d["dq_30plus"] == pytest.approx(0.026372, abs=1e-6)
    # the "excluding Fraud" rate variants (Master Note Trust only) are not mixed in; net rate 2.9300%
    assert d["net_chargeoff_rate"] == pytest.approx(0.0293, abs=1e-6)


def test_split_180_label_is_still_read():
    # 2021-12: the '180' of '180 or Greater Days Delinquent' wraps onto its own line and must not end up in a value
    d, problems = load("sit_2021_12_wrapped_dates_split_180")
    assert not problems
    assert d["dq_90plus"] == pytest.approx((0.002779 + 0.002307 + 0.001827), abs=1e-6)
    assert d["dq_30plus"] == pytest.approx(0.015123, abs=1e-6)


def test_master_note_trust_rate_uses_trust_level_values_not_fraud_variant():
    d, _ = load("2018_10_standard")
    # 'Gross Charge-Off Rate excluding Fraud' reads 5.6670%; the all-defaults rate is 5.8315%
    assert d["gross_chargeoff_rate"] == pytest.approx(0.058315, abs=1e-6)


def test_transition_period_is_checked_and_explained():
    d, problems = load("2017_05_transition_40_days")
    assert d["period_end"] == "2017-05-31" and synchrony.days_in_period((FIX / "2017_05_transition_40_days.txt").read_text().splitlines()) == 40
    # printed rates are prorated by the report and do not follow amount*12/BOP; the checks flag it (extract_filing
    # replaces the flags with KNOWN_EVENTS) rather than silently accepting
    assert problems and ("synchrony", "2017-05-31") in synchrony.KNOWN_EVENTS
    assert d["gross_chargeoff_rate"] == pytest.approx(0.065563, abs=1e-6)
    # the proration the report used: amount / BOP principal * 360/39 = printed rate, payment rate = coll / BOP * 30/39
    bop, gross, coll = 12_170_771_337.84, 86_444_232.36, 2_265_443_840.24
    assert gross / bop * 360 / 39 * 100 == pytest.approx(6.5563, abs=0.001)
    assert coll / bop * 30 / 39 * 100 == pytest.approx(14.3183, abs=0.001)


def test_tamper_is_flagged():
    text = (FIX / "sit_2018_10_standard.txt").read_text()
    # swap gross and recovery amounts: gross - recoveries != net and rates no longer reproduce
    bad = text.replace("15,330,942.71", "TMP").replace("2,187,860.61", "15,330,942.71", 1).replace("TMP", "2,187,860.61", 1)
    _, problems = synchrony.build(bad.splitlines())
    assert problems
    # a delinquency amount no longer agreeing with its percentage
    bad2 = text.replace("48,434,876.76", "49,434,876.76")
    _, problems2 = synchrony.build(bad2.splitlines())
    assert any("pct != amount" in p or "printed total" in p for p in problems2)
