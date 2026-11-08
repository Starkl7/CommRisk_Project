import pytest

from commrisk.extractors.base import glue_markers, item_fields


def test_item_parser_ignores_label_digits_and_page_numbers():
    lines = ["2) | 30 - 59 Days Delinquent | 20,144 | $ | 69,433,058.77", "2", "3) | 60 - 89 Days Delinquent | 0 | $ | 0.00"]
    assert item_fields(lines, r"30\s*-\s*59")["amount"] == pytest.approx(69_433_058.77)
    assert item_fields(lines, r"30\s*-\s*59")["count"] == 20144
    assert item_fields(["4) 90", "- 119 Days Delinquent", "34,357", "$", "111,750,872.13"], r"90\s*-\s*119")["amount"] == pytest.approx(111_750_872.13)
    assert item_fields(["10) Delinquencies 60 + Days as a Percent of Total", "Receivables", "1.29", "%"], r"Delinquencies\s*60")["pct"] == 1.29
    assert item_fields(lines, r"Nonexistent label") is None


def test_glue_markers_merges_bare_markers_only():
    assert glue_markers(["1)", "Beginning of the Month", "$", "5.00", "12", "A)", "CAPITAL ONE"]) == [
        "1) Beginning of the Month", "$", "5.00", "12", "A) CAPITAL ONE"]
