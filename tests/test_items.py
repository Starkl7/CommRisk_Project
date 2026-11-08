import pytest

from commrisk.extractors.base import first_line_value_cells, glue_markers, item_fields, split_inline_items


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


def test_first_line_value_cells():
    assert first_line_value_cells("(a) Beginning of the Month Principal Receivables | $5,587,441,490.73", r"\([a-z]{1,2}\)") == ["$5,587,441,490.73"]
    assert first_line_value_cells("(a) Beginning of the Month Principal Receivables $6,018,252,145.24", r"\([a-z]{1,2}\)") == ["$6,018,252,145.24"]
    # a bare label whose text has digits must not be read as a value
    assert first_line_value_cells("(e) 1-30 days delinquent (CA1)", r"\([a-z]{1,2}\)") == []


def test_split_inline_items_splits_only_lines_with_several_inline_markers():
    flat = "III. RECEIVABLES (a) Beginning $1.00 (b) Collections $2.00 (c) Defaults $3.00"
    assert split_inline_items([flat]) == ["III. RECEIVABLES", "(a) Beginning $1.00", "(b) Collections $2.00", "(c) Defaults $3.00"]
    normal = "(a) One label | $1.00"
    assert split_inline_items([normal, "(i) Current"]) == [normal, "(i) Current"]  # unchanged when < 3 markers


def test_item_fields_accepts_lettered_markers_and_inline_values():
    lines = ["(a) Beginning of the Month Principal Receivables $6,018,252,145.24", "(b) Collection of Principal Receivables $783,750,084.36"]
    got = item_fields(lines, r"Beginning of the Month Principal", marker=r"\([a-z]{1,2}\)")
    assert got["amount"] == 6_018_252_145.24
    assert item_fields(["(i) Current 10.32 %"], r"Current", marker=r"\([a-z]{1,2}\)")["pct"] == 10.32
