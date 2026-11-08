"""Shared schema and text helpers for the per-trust extractors.

Units (the same for every trust, so panels are comparable):
  * *_amt         US dollars
  * dq_*          fraction of ending receivables (0.0040 = 0.40%), a month-end stock
  * *_rate        fraction; gross/net charge-off rates are ANNUALIZED, principal_payment_rate is MONTHLY
  * portfolio_yield  ANNUALIZED fraction
Any field a report does not provide is left as None (NaN), never guessed.
"""
import html as _html
import re
from dataclasses import dataclass, field, fields

SCHEMA = [
    "trust", "accession", "filing_date", "period_end",
    "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
    "gross_chargeoff_rate", "net_chargeoff_rate",
    "dq_30", "dq_60", "dq_90plus", "dq_30plus",
    "principal_payment_rate", "portfolio_yield",
    "source_url", "note",
]


@dataclass
class Row:
    trust: str
    accession: str
    filing_date: str
    period_end: str | None = None
    receivables: float | None = None
    gross_chargeoffs_amt: float | None = None
    recoveries_amt: float | None = None
    net_chargeoffs_amt: float | None = None
    gross_chargeoff_rate: float | None = None
    net_chargeoff_rate: float | None = None
    dq_30: float | None = None
    dq_60: float | None = None
    dq_90plus: float | None = None
    dq_30plus: float | None = None
    principal_payment_rate: float | None = None
    portfolio_yield: float | None = None
    source_url: str = ""
    note: str = ""

    def asdict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}


def html_lines(raw: str) -> list[str]:
    """Render HTML into one non-empty text line per table row/paragraph, cells joined by ' | '."""
    h = re.sub(r"(?is)<(script|style).*?</\1>", "", raw)
    h = re.sub(r"(?i)</(tr|p|div)\s*>|<br\s*/?>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    h = re.sub(r"<[^>]+>", "", h)
    h = _html.unescape(h).replace("\xa0", " ")
    out = []
    for line in h.split("\n"):
        line = re.sub(r"\s+", " ", line)
        line = re.sub(r"(\| )+", "| ", line).strip(" |")
        if line:
            out.append(line)
    return out


_NUM = re.compile(r"^\(?-?\$?\s*[\d,]*\.?\d+\)?$")


def to_num(token: str) -> float | None:
    t = token.strip().replace("$", "").replace(",", "").strip()
    if not t or not _NUM.match(token.strip().replace(" ", "")):
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def numbers_after(lines: list[str], idx: int, limit: int = 12) -> list[float]:
    """Numeric tokens following lines[idx], skipping '$' and '%' tokens, stopping at the first label."""
    vals: list[float] = []
    for line in lines[idx + 1: idx + 1 + limit]:
        if line in {"$", "%"}:
            continue
        v = to_num(line)
        if v is None:
            if line.upper() == "N/A":
                vals.append(float("nan"))
                continue
            break
        vals.append(v)
    return vals


def find_line(lines: list[str], pattern: str, start: int = 0) -> int | None:
    rx = re.compile(pattern, re.I)
    for i in range(start, len(lines)):
        if rx.search(lines[i]):
            return i
    return None
