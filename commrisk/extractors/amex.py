"""American Express Credit Account Master Trust: Exhibit 99 'Monthly Servicer's Certificate'.

Section A 'Trust Activity / Trust Totals' and section D 'Trust Performance' give trust-level figures (the
certificate then repeats per-series blocks, which are ignored). Labels sit on one line with their value on the
next line(s); from 2025-11 a value and its '%' share one line ('51.1365 | %').

Definitions (as reported by American Express):
  * receivables   'Ending Total Receivables' (labelled 'Ending Total Accounts Receivable' in 2016-17)
  * dq_*          dollar amount / ending total receivables; buckets are 31-60, 61-90, 91-120 and 120+ days
                  (dq_90plus = 91-120 + 120+)
  * gross/net charge-off rate   Annualized Default Rate / '...Net of Recoveries': amount * (365 / days in period)
                  / ending principal receivables, printed to 4 decimals in the Trust Totals block
  * principal_payment_rate   'Monthly Payment Rate' = principal collections / beginning principal receivables
                  * (30 / days in period), i.e. normalized to a 30-day month (reproduces to ~1e-6)
  * portfolio_yield   'Trust Portfolio Yield', annualized, read straight off the page. It is not a function of the
                  trust totals: an independent check found it equals the invested-amount-weighted average of the
                  per-series 'Series Adjusted Portfolio Yield' (exact to 4 decimals in 111 of 121 mappable months;
                  9 months deviate by <=0.005 pt and 2025-11 by 0.062 pt, cause unknown). Here it is only
                  range-checked (5-40%).
Default rates annualize by 365 / days in period; the payment rate by 30 / days. The identity checks enforce both
for every month (observed worst-case deviation 5e-5 pt, pure 4-decimal rounding).

Portfolio transfers: in 2016-06 (+$2.98bn / -$3.57bn of principal receivables) and 2018-10 (+$7.83bn added) the
trust's receivables changed by 25%+ in one month; rates then shift mechanically through the denominators, not
through credit performance. extract_filing flags any month where additions + removals exceed 2% of beginning
principal, using the report's own 'Addition of' / 'Removal of Principal Receivables' lines.
"""
import re
from datetime import datetime

from ..edgar import EdgarClient
from .base import Row, find_line, html_lines

TRUST = "amex"
TOL = 1e-4  # pt; observed worst case is 5e-5 (4-decimal rounding)
TRANSFER_SHARE = 0.02

_NUMBER = re.compile(r"^\$?\s*(-?[\d,]*\d(?:\.\d+)?)\s*(?:\|?\s*%)?$")


def _num(line: str) -> float | None:
    m = _NUMBER.match(line.strip())
    return float(m.group(1).replace(",", "")) if m else None


def value_after(lines: list[str], i: int | None, skip: int = 0) -> float | None:
    """First number on a line following lines[i], allowing `skip` wrapped-label lines in between."""
    if i is None:
        return None
    for k in range(i + 1, min(len(lines), i + 2 + skip)):
        if lines[k] in {"$", "%"}:
            continue
        v = _num(lines[k])
        if v is not None:
            return v
    return None


def numbers_following(lines: list[str], i: int | None, limit: int = 6) -> list[float]:
    """Consecutive numeric lines after lines[i] ('$' and '%' tokens skipped), stopping at the first label."""
    out: list[float] = []
    if i is None:
        return out
    skipped = 0
    for line in lines[i + 1: i + 1 + 14]:
        if line in {"$", "%"}:
            continue
        v = _num(line)
        if v is None:
            if not out and skipped < 1:  # one wrapped-label line is allowed ('Total 30+' / 'Days Delinquent')
                skipped += 1
                continue
            break
        out.append(v)
        if len(out) == limit:
            break
    return out


def parse(lines: list[str]) -> tuple[dict, dict]:
    """Returns (panel fields, raw figures used for checks)."""
    s = find_line(lines, r"^Record Date")
    raw: dict = {}
    if s is None:
        return {}, raw

    def at(pat, skip=0, start=s):
        return value_after(lines, find_line(lines, pat, start), skip)

    raw.update(
        days=at(r"^Number of days in Monthly"), beg_prin=at(r"^Beginning Principal(?! Balance)", skip=3),
        additions=at(r"^a\. Addition of Principal"), removals=at(r"^b\. Removal of Principal"),
        fc_ex=at(r"^Finance Charge Collections \(excluding"), recov=at(r"^Recoveries$"),
        fc_tot=at(r"^Total Collections of Finance"), prin_coll=at(r"^Total Collections of Principal"),
        ppr=at(r"^Monthly Payment Rate"), defaulted=at(r"^Defaulted Amount"),
        gross_rate=at(r"^Annualized Default Rate$"), net_rate=at(r"^Annualized Default Rate, Net of Recoveries"),
        yield_=at(r"^Trust Portfolio Yield"), end_prin=at(r"^Ending Principal Receivables Balance"),
        recv=at(r"^Ending Total (Accounts )?Receivable"))
    try:
        period_end = datetime.strptime(lines[s + 1], "%B %d, %Y").date().isoformat()
    except ValueError:
        period_end = None
    d = find_line(lines, r"^Delinquencies", s)
    for key, pat in {"d31": r"^31-60 Days", "d61": r"^61-90 Days", "d91": r"^91-120 Days", "d120": r"^120\+ Days",
                     "dtot": r"^Total\s*30\s*\+"}.items():
        raw[key] = numbers_following(lines, find_line(lines, pat, d), 4) if d is not None else []
    return {"period_end": period_end}, raw


def transfer_note(raw: dict) -> str:
    """Flag months with a large addition/removal of principal receivables (rates shift via the denominators)."""
    beg, add, rem = raw.get("beg_prin"), raw.get("additions") or 0.0, raw.get("removals") or 0.0
    if beg and (add + rem) / beg > TRANSFER_SHARE:
        return (f"portfolio transfer: principal receivables +${add / 1e9:.2f}bn added / -${rem / 1e9:.2f}bn removed "
                f"({(add + rem) / beg:.0%} of beginning principal); rates shift mechanically via denominators")
    return ""


REQUIRED = ["period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
            "gross_chargeoff_rate", "net_chargeoff_rate", "dq_30", "dq_60", "dq_90plus", "dq_30plus",
            "principal_payment_rate", "portfolio_yield"]


def build(lines: list[str]) -> tuple[dict, list[str], dict]:
    base, r = parse(lines)
    out, problems = dict(base), []
    recv = r.get("recv")
    out["receivables"] = recv
    amt = {k: (r[k][0] if r.get(k) else None) for k in ("d31", "d61", "d91", "d120", "dtot")}
    if recv and None not in amt.values():
        if abs(amt["d31"] + amt["d61"] + amt["d91"] + amt["d120"] - amt["dtot"]) > 2:
            problems.append("dq buckets != printed total")
        out.update(dq_30=amt["d31"] / recv, dq_60=amt["d61"] / recv, dq_90plus=(amt["d91"] + amt["d120"]) / recv,
                   dq_30plus=amt["dtot"] / recv)
        for k, v in amt.items():  # printed 'Percentage of Ending Total Receivables' is the 2nd number
            if len(r[k]) > 1 and abs(v / recv * 100 - r[k][1]) > 0.0051:
                problems.append(f"{k} pct != amount/receivables")
    if r.get("defaulted") is not None and r.get("recov") is not None:
        out.update(gross_chargeoffs_amt=r["defaulted"], recoveries_amt=r["recov"],
                   net_chargeoffs_amt=round(r["defaulted"] - r["recov"], 2))
    for key, rate in (("gross_chargeoff_rate", "gross_rate"), ("net_chargeoff_rate", "net_rate")):
        if r.get(rate) is not None:
            out[key] = round(r[rate] / 100, 6)
    days, end_prin = r.get("days"), r.get("end_prin")
    if days and end_prin:
        for label, a, rate in (("gross", r.get("defaulted"), r.get("gross_rate")),
                               ("net", None if r.get("defaulted") is None or r.get("recov") is None
                                else r["defaulted"] - r["recov"], r.get("net_rate"))):
            if a is not None and rate is not None and abs(a * (365 / days) / end_prin * 100 - rate) > TOL:
                problems.append(f"{label} rate != amount*365/days/ending principal")
    if r.get("ppr") is not None:
        out["principal_payment_rate"] = round(r["ppr"] / 100, 6)
        if days and r.get("beg_prin") and r.get("prin_coll") and \
                abs(r["prin_coll"] / r["beg_prin"] * (30 / days) * 100 - r["ppr"]) > TOL:
            problems.append("payment rate != collections/beginning principal*30/days")
    if r.get("yield_") is not None:
        out["portfolio_yield"] = round(r["yield_"] / 100, 6)
        if not 5 <= r["yield_"] <= 40:
            problems.append("yield out of range")
    return out, problems, r


def extract_filing(client: EdgarClient, filing) -> Row | None:
    for url in [u for u in filing["ex99_urls"].split(";") if u]:
        lines = html_lines(client.get_text(url))
        if find_line(lines, r"^Trust Portfolio Yield") is None:
            continue
        data, problems, raw = build(lines)
        problems += [f"missing {k}" for k in REQUIRED if data.get(k) is None]
        if note := transfer_note(raw):
            problems.append(note)
        return Row(trust=TRUST, accession=filing["accessionNumber"], filing_date=filing["filingDate"],
                   source_url=url, note="; ".join(problems), **data)
    return None
