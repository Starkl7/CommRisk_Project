"""Synchrony's two registrants share one Exhibit 99 template, the 'Monthly Noteholder's Statement':

  * synchrony      Synchrony Credit Card Master Note Trust (CIK 1290098), filings 2016-01 .. 2023-05. One exhibit per
                   series (up to 15 per filing); each repeats the SAME trust-level sections I and III, so one exhibit
                   gives the trust's month.
  * synchrony_sit  Synchrony Card Issuance Trust (CIK 1724789), filings 2018-10 onward. One exhibit per filing.

The two trusts appear to hold SEPARATE receivables pools (inference, not stated in the filings: SIT started with ~$5B of
principal receivables while the Master Note Trust held ~$10B with no step at SIT's launch, and neither filing mentions the
other), so the Synchrony series is the sum of the two, not a choice between them. Months with large account additions
or removals (e.g. SIT 2019-12, +$1.9B) overstate rates, whose denominator is BOP receivables. That
combination is done at panel level (rates need receivables weights); this module only extracts each trust faithfully.

Definitions (identical in both trusts, and in the section headings quoted here):
  * receivables           EOP Total Receivables (principal + finance charge), as for the other issuers
  * gross/net charge-off  'Default Amount for Defaulted Accounts', 'Recovery Amount', 'Net Charge-Off'
  * gross/net rate        'Current' of 'Gross Charge-Off Rate (Default Amount ... / BOP Principal Receivables)' and the
                          net equivalent, annualized. The 'excluding Fraud' variants are ignored.
  * dq_*                  30-59 / 60-89 / 90+ (90-119, 120-149, 150-179, 180+) days, as a share of EOP total receivables;
                          the 1-29 day bucket is excluded, as for WFN
  * period          the Master Note Trust's monthly period ended on the 21st until Apr-2017, then moved to month-end
                    (one 40-day transition period, 2017-04-22 .. 2017-05-31); period_end is the report's own date
  * principal_payment_rate  'Payment Rate (Principal Collections / BOP Principal Receivables)' 'Current', monthly
  * portfolio_yield       'Gross Trust Yield (Finance Charge Collections + Recoveries / BOP Principal Receivables)'
                          'Current', annualized

Text layout: the HTML renders each table cell on its own line, with item markers ('a.', 'ii.') on lines of their own,
so values are the numeric lines directly after a label.
"""
import re
from datetime import date

from ..edgar import EdgarClient
from .base import Row, html_lines

TOL_PCT = 0.001    # pt; printed percentages carry 4 decimals (observed max error vs amounts: 5e-5)
TOL_AMT = 0.02
# Months whose printed rates cannot follow the usual conventions, with the reason (the extractor keeps what is printed).
KNOWN_EVENTS = {
    ("synchrony", "2017-05-31"): "known: monthly period moved from the 21st to month-end, so this 'month' is 04/22-05/31 "
                                 "(40 days); the report prorates its rates, e.g. gross rate = amount/BOP principal x 360/39 "
                                 "and payment rate = principal collections/BOP principal x 30/39",
}
RATE_TOL = 0.02    # pt: printed annualized rate vs amount-based recomputation (rounding of 2-decimal amounts)

_MARKER = re.compile(r"^(?:[a-z]{1,4}\.|\([a-z]{1,4}\))(?:\s+|$)")
_SECTION = re.compile(r"^([IVX]+)\.(?:\s+[A-Z]|$)")
_PAGE = re.compile(r"^Page \d+ of \d+$", re.I)
_NUMERIC = re.compile(r"^\(?-?\$?[\d,]*\.?\d+\)?%?$")


def num(token: str) -> float | None:
    t = token.strip().replace("$", "").replace(",", "").replace("%", "").replace(" ", "")
    if t.upper() == "N/A" or not t:
        return None
    neg = t.startswith("(") and t.endswith(")")
    try:
        v = float(t.strip("()"))
    except ValueError:
        return None
    return -v if neg else v


def is_value(cell: str) -> bool:
    return cell.upper() == "N/A" or bool(_NUMERIC.match(cell.replace(" ", "")))


def parse_items(raw_lines: list[str]) -> list[dict]:
    """Turn the rendered statement into [{'label', 'values', 'sec'}] in document order.

    A cell is a value (number, percentage or N/A) or label text. Label text accumulates (labels wrap over several
    lines) until a run of values closes the item; an item marker ('a.', 'ii.', '(b)') or a section heading
    ('III. Trust ...') closes a pending label that has no values (a heading such as the one over a 'Current' line).
    """
    items: list[dict] = []
    label: list[str] = []
    values: list[float | None] = []
    sec = ""

    def flush():
        nonlocal label, values
        if label or values:
            items.append({"label": re.sub(r"\s+", " ", " ".join(label)).strip(), "values": values, "sec": sec})
        label, values = [], []

    for line in raw_lines:
        for cell in (c.strip() for c in line.split(" | ")):
            if not cell or _PAGE.match(cell):
                continue
            m_sec = _SECTION.match(cell)
            if m_sec:
                flush()
                sec = m_sec.group(1)
                continue
            m = _MARKER.match(cell)
            if m:
                flush()
                cell = cell[m.end():].strip()
                if not cell:
                    continue
            if is_value(cell):
                if label or values:
                    values.append(num(cell))
                continue
            if values:  # text after values starts the next item
                flush()
            label.append(cell)
    flush()
    return items


def get(items: list[dict], pattern: str, sec: str | None = None, start: int = 0, with_values: bool = True) -> int | None:
    """Index of the first item at or after `start` whose label matches (case-insensitive, anchored at the start)."""
    rx = re.compile(pattern, re.I)
    for k in range(start, len(items)):
        it = items[k]
        if (sec is None or it["sec"] == sec) and rx.match(it["label"]) and (it["values"] or not with_values):
            return k
    return None


def value(items: list[dict], pattern: str, sec: str | None = None, start: int = 0) -> float | None:
    k = get(items, pattern, sec, start)
    return items[k]["values"][0] if k is not None else None


def current_after(items: list[dict], heading: str, sec: str | None = None) -> float | None:
    """The 'Current' sub-item under a rate heading, as a percentage."""
    k = get(items, heading, sec, with_values=False)
    if k is None:
        return None
    j = get(items, r"Current$", sec, k + 1)
    return items[j]["values"][0] if j is not None and j - k <= 3 else None


def date_value(lines: list[str], label: str) -> date | None:
    """A header date such as 'Monthly Period Ending: 10/31/2018'; the label may wrap over lines or cells."""
    text = re.sub(r"\s+", " ", " ".join(lines[:200]).replace(" | ", " "))
    m = re.search(rf"{label.replace(' ', r'\s+')}:?\s*(\d{{2}})/(\d{{2}})/(\d{{4}})", text, re.I)
    return date(int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else None


def period_end(lines: list[str]) -> str | None:
    d = date_value(lines, "Monthly Period Ending")
    return d.isoformat() if d else None


def days_in_period(lines: list[str]) -> int | None:
    b, e = date_value(lines, "Monthly Period Beginning"), date_value(lines, "Monthly Period Ending")
    return (e - b).days + 1 if b and e else None


DQ_BUCKETS = {
    "d30": r"30\s*-\s*59 Days", "d60": r"60\s*-\s*89 Days", "d90": r"90\s*-\s*119 Days",
    "d120": r"120\s*-\s*149 Days", "d150": r"150\s*-\s*179 Days", "d180": r"(?:180 )?or Greater Days",
}


def build(raw_lines: list[str]) -> tuple[dict, list[str]]:
    lines = raw_lines
    it = parse_items(raw_lines)
    problems: list[str] = []
    out: dict = {"period_end": period_end(lines)}

    eop_total = value(it, r"EOP Total Receivables$", "I")
    bop_prin = value(it, r"BOP (?:Aggregate )?Principal Receivables$", "I")
    out["receivables"] = eop_total

    gross = value(it, r"Default Amount for Defaulted Accounts$", "III")
    recov = value(it, r"Recovery Amount$", "III")
    net = value(it, r"Net Charge-Off \(Default Amount", "III")
    if None not in (gross, recov, net):
        out.update(gross_chargeoffs_amt=gross, recoveries_amt=recov, net_chargeoffs_amt=net)
        if abs(gross - recov - net) > TOL_AMT:
            problems.append("gross - recoveries != net")

    days = days_in_period(lines)
    for key, heading, amount in (
            ("gross_chargeoff_rate", r"Gross Charge-Off Rate \(Default Amount for Defaulted Accounts /", gross),
            ("net_chargeoff_rate", r"Net Charge-Off Rate \(Default Amount for Defaulted Accounts - Recoveries\s*/", net)):
        pct = current_after(it, heading, "III")
        if pct is None:
            continue
        out[key] = round(pct / 100, 6)
        if amount is not None and bop_prin:
            # annualized as amount * 12 / BOP principal receivables (also accept the 365/days convention)
            r12 = amount * 12 / bop_prin * 100
            rd = amount * 365 / days / bop_prin * 100 if days else r12
            if min(abs(r12 - pct), abs(rd - pct)) > RATE_TOL + pct * 0.0005:
                problems.append(f"{key} {pct}% != amount-based {r12:.4f}% (x12) / {rd:.4f}% (x365/days)")

    # delinquency table: accounts | % of accounts | total receivables | % of receivables
    rows = {}
    for k, rx in DQ_BUCKETS.items():
        i = get(it, rx, "III")
        if i is not None and len(it[i]["values"]) >= 4:
            rows[k] = it[i]["values"][:4]
    i_1 = get(it, r"1\s*-\s*29 Days", "III")
    i_tot = get(it, r"Total$", "III", i_1 or 0)
    d1 = it[i_1]["values"][:4] if i_1 is not None else []
    tot = it[i_tot]["values"][:4] if i_tot is not None else []
    if len(rows) == len(DQ_BUCKETS) and eop_total:
        pct = {k: rows[k][3] for k in rows}
        amt = {k: rows[k][2] for k in rows}
        out.update(dq_30=round(pct["d30"] / 100, 6), dq_60=round(pct["d60"] / 100, 6),
                   dq_90plus=round(sum(pct[k] for k in ("d90", "d120", "d150", "d180")) / 100, 6),
                   dq_30plus=round(sum(pct.values()) / 100, 6))
        for k in rows:
            if abs(amt[k] / eop_total * 100 - pct[k]) > TOL_PCT:
                problems.append(f"{k} pct != amount / EOP total receivables")
        if len(tot) == 4 and len(d1) == 4 and abs(sum(amt.values()) + d1[2] - tot[2]) > TOL_AMT:
            problems.append("dq buckets != printed total")
    elif eop_total:
        problems.append("delinquency table not found")

    # payment rate and yield, each checked against the amounts the report prints
    pay = current_after(it, r"Payment Rate \(Principal Collections", "III")
    prin_coll = value(it, r"Total Trust Principal Collections$", "III")
    if prin_coll is None:  # Card Issuance Trust: section V 'Principal Collections' (first column = trust)
        prin_coll = value(it, r"Principal Collections$", "V")
    if pay is not None:
        out["principal_payment_rate"] = round(pay / 100, 6)
        if prin_coll is not None and bop_prin and abs(prin_coll / bop_prin * 100 - pay) > TOL_PCT:
            problems.append("payment rate != principal collections / BOP principal receivables")
    yld = current_after(it, r"Gross Trust Yield", "III")
    if yld is not None:
        out["portfolio_yield"] = round(yld / 100, 6)
        fc = value(it, r"Total Trust Finance Charge Collections$", "III")
        if fc is None:
            fc = value(it, r"Finance Charge Collections", "V")
        if fc is not None and bop_prin:
            # MNT prints FC collections excluding recoveries (add them); SIT's already include them
            cands = [fc * 12 / bop_prin * 100, (fc + (recov or 0)) * 12 / bop_prin * 100]
            if days:
                cands += [c * 365 / days / 12 for c in cands]
            if min(abs(c - yld) for c in cands) > RATE_TOL + yld * 0.0005:
                problems.append(f"yield {yld}% not reproduced from finance charge collections")
    return out, problems


REQUIRED = ["period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
            "gross_chargeoff_rate", "net_chargeoff_rate", "dq_30", "dq_60", "dq_90plus", "dq_30plus",
            "principal_payment_rate", "portfolio_yield"]


def extract_filing(client: EdgarClient, filing) -> Row | None:
    urls = [u for u in filing["ex99_urls"].split(";") if u]
    for url in urls:
        lines = html_lines(client.get_text(url))
        if not any(re.search(r"Trust Performance", l) for l in lines):
            continue
        data, problems = build(lines)
        if (filing["trust"], data.get("period_end")) in KNOWN_EVENTS:
            # the prorated rate checks are expected to fail; any other problem is still reported
            expected = ("gross_chargeoff_rate", "net_chargeoff_rate", "payment rate", "yield")
            problems = [KNOWN_EVENTS[(filing["trust"], data["period_end"])]] + \
                [q for q in problems if not q.startswith(expected)]
        problems += [f"missing {k}" for k in REQUIRED if data.get(k) is None]
        return Row(trust=filing["trust"], accession=filing["accessionNumber"], filing_date=filing["filingDate"],
                   source_url=url, note="; ".join(problems), **data)
    if urls:
        raise ValueError(f"Synchrony {filing['filingDate']}: exhibits present but no 'Trust Performance' section")
    return None
