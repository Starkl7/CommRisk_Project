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


# --- numbered-item reports (e.g. COMET): '12) Label ... | $ | 1,234.56 | 2.02%' in one row or wrapped lines ---
_ITEM_START = re.compile(r"^(\d+\)|[A-Z]\)|\([a-z]{1,2}\)|MONTHLY PERIOD)")
_BARE_MARKER = re.compile(r"^(\d+\)|[A-Z]\)|\([a-z]{1,2}\))$")


def glue_markers(lines: list[str]) -> list[str]:
    """Merge a bare item marker line ('12)', 'A)') with the line after it, so every item starts '12) Label'."""
    out, i = [], 0
    while i < len(lines):
        if _BARE_MARKER.match(lines[i]) and i + 1 < len(lines):
            out.append(f"{lines[i]} {lines[i + 1]}")
            i += 2
        else:
            out.append(lines[i])
            i += 1
    return out


def first_line_value_cells(line: str, marker: str) -> list[str]:
    """Value cells on an item's first line, after the marker and label cell. In a one-line inline item
    ('(a) Label $1.00') there is no separator, so the value is whatever follows the label's last letter, but
    only when it holds a '$' or '%' (so digits inside a bare label such as '1-30 days (CA1)' are never read)."""
    body = re.sub(rf"^{marker}\s*\|?\s*", "", line)
    cells = [c.strip() for c in body.split(" | ")]
    if len(cells) > 1:
        return cells[1:]
    last_alpha = max((m.end() for m in re.finditer(r"[A-Za-z]", body)), default=0)
    rem = body[last_alpha:].strip()
    return [rem] if re.search(r"[$%]", rem) else []


def item_fields(lines: list[str], label: str, start: int = 0, max_lines: int = 14,
                marker: str = r"\d+\)") -> dict | None:
    r"""Parse one item whose label matches `label` (call glue_markers on the lines first).
    `marker` is the item-marker pattern: r'\d+\)' for '12)' items (default), r'\([a-z]{1,2}\)' for '(a)' items.

    Returns {'count': int|None, 'amount': float|None, 'pct': float|None}. The item runs from its label line
    to the next numbered item, section heading or footnote, and is read as one string, so a layout that wraps
    values onto separate lines parses identically to a one-row layout. The amount is the number that follows
    a '$'; the percentage is a number followed by '%'; a count is a whole number before the first '$'.
    Only letter-free cells are read, so label text (and any digits in it) never leaks into values, and a stray
    page number after the amount is ignored.
    """
    rx = re.compile(rf"^{marker}\s*\|?\s*{label}", re.I)
    # a label can wrap mid-phrase ('4) 90' / '- 119 Days Delinquent'), so also try the line joined with the next
    i = next((k for k in range(start, len(lines))
              if rx.search(lines[k]) or rx.search(lines[k] + " " + (lines[k + 1] if k + 1 < len(lines) else ""))), None)
    if i is None:
        return None
    end = i + 1
    while end < len(lines) and end - i < max_lines and not _ITEM_START.search(lines[end]):
        end += 1
    first_cells = first_line_value_cells(lines[i], marker)
    cells = first_cells + [c.strip() for c in " | ".join(lines[i + 1:end]).split(" | ")]
    # Only cells with no letters are values: label cells (which may hold digits, e.g. '30 - 59 Days') are dropped.
    toks = re.findall(r"\$|%|[\d,]*\d(?:\.\d+)?", " ".join(c for c in cells if c and not re.search(r"[A-Za-z]", c)))
    out = {"count": None, "amount": None, "pct": None}
    seen_dollar = False
    for k, t in enumerate(toks):
        if t == "$":
            seen_dollar = True
        elif t == "%":
            continue
        elif k + 1 < len(toks) and toks[k + 1] == "%":
            if out["pct"] is None:
                out["pct"] = float(t.replace(",", ""))
        elif seen_dollar:
            if out["amount"] is None:
                out["amount"] = float(t.replace(",", ""))
        elif out["count"] is None and "." not in t:
            out["count"] = int(t.replace(",", ""))
    return out


def split_inline_items(lines: list[str], marker: str = r"\([a-z]{1,2}\)", min_markers: int = 3) -> list[str]:
    """Some statements (e.g. WFN 2023-06) collapse a whole section into one long line of inline items:
    '(a) Label $1.00 (b) Label $2.00 ...'. Split such lines before each '(x) ' marker so every item starts a line."""
    rx_marker = re.compile(rf"\s+(?={marker}\s)")
    out: list[str] = []
    for line in lines:
        if len(re.findall(rf"(?:^|\s){marker}\s", line)) >= min_markers:
            out.extend(part.strip() for part in rx_marker.split(line) if part.strip())
        else:
            out.append(line)
    return out
