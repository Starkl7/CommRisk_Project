"""Discover: Exhibit 99.1 '2007-CC Investor Certificateholders' Monthly Statement' (Master Trust level).

The 99.2 DiscoverSeries noteholder statement has no collateral performance data, so it is ignored.
Metrics are the Master Trust totals (first dollar column), not the series-investor column.
Reports from 2026 (defeasance of the Note Trust) contain no performance data and yield no row.

Definitions (verified against the source reports):
  * receivables  total Master Trust receivables at month end (principal + finance charges), ~1% above the
                 Principal Receivables that the reported charge-off rates use, so amt*12/receivables runs
                 ~1% below the reported rate. Use the reported *_rate fields for rates.
  * portfolio_yield  Group One investor-level finance-charge-collections yield, annualized, net of principal
                 recoveries. It describes the investor slice (shrinking to ~11% of the Master Trust by 2025),
                 not the whole trust.
  * principal_payment_rate  monthly principal collections / beginning Master Trust receivables.
  * period_end comes from 'Month Ending' in the report; never use EDGAR's reportDate for Discover.
The Dec-2020 certificate (filed 2021-01-14) is four JPG images on EDGAR, not text; its row comes from
data/manual/discover_manual.json (hand-transcribed, identity-checked, flagged in `note`).
"""
import itertools
import json
import re
from datetime import datetime

from .. import config
from ..edgar import EdgarClient
from .base import Row, find_line, html_lines, numbers_after

TRUST = "discover"
BUCKETS = {"30-59": "dq_30", "60-89": "dq_60"}
NINETY_PLUS = ["90-119", "120-149", "150-179", "180\\+"]


def _date(text: str) -> str | None:
    m = re.search(r"Month Ending:\s*([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    m = m or re.search(r"Due Period:.*? to ([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    return datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat() if m else None


def _chargeoff_block(lines: list[str], label: str) -> list[float]:
    """[master trust amount, investor amount, annualized rate] following a wrapped label."""
    i = find_line(lines, label)
    if i is None:
        return []
    j = find_line(lines, r"applicable Principal Receivables", i)
    return numbers_after(lines, j) if j is not None else []


def parse(lines: list[str]) -> dict:
    out: dict = {}
    text = " ".join(lines[:60])
    out["period_end"] = _date(text)

    i = find_line(lines, r"Master Trust Receivables Outstanding at the end of")
    recv = numbers_after(lines, i)[0] if i is not None and numbers_after(lines, i) else None
    out["receivables"] = recv

    start = find_line(lines, r"^Delinquency\s*Summary")
    if start is not None and recv:
        amounts = {}
        for key in list(BUCKETS) + NINETY_PLUS:
            k = find_line(lines, rf"^{key}\s+Days", start)
            nums = numbers_after(lines, k) if k is not None else []
            amounts[key] = nums[1] if len(nums) >= 3 else None  # [accounts, amount, pct]
        for key, field in BUCKETS.items():
            out[field] = amounts[key] / recv if amounts[key] is not None else None
        nine = [amounts[k] for k in NINETY_PLUS]
        out["dq_90plus"] = sum(nine) / recv if all(v is not None for v in nine) else None
        if out.get("dq_30") is not None and out.get("dq_60") is not None and out["dq_90plus"] is not None:
            out["dq_30plus"] = out["dq_30"] + out["dq_60"] + out["dq_90plus"]

    for label, amt, rate in [
        (r"^Gross Charge-offs", "gross_chargeoffs_amt", "gross_chargeoff_rate"),
        (r"^Recoveries \(rate", "recoveries_amt", None),
        (r"^Net Charge-offs", "net_chargeoffs_amt", "net_chargeoff_rate"),
    ]:
        v = _chargeoff_block(lines, label)
        if len(v) >= 3:
            out[amt] = v[0]
            if rate:
                out[rate] = v[2] / 100
    i = find_line(lines, r"Group One Portfolio Yield")
    v = numbers_after(lines, i) if i is not None else []
    out["portfolio_yield"] = v[0] / 100 if v else None
    i = find_line(lines, r"Principal Collections as a monthly percentage of Master Trust")
    v = numbers_after(lines, i) if i is not None else []
    out["principal_payment_rate"] = v[0] / 100 if v else None
    return out


# --- Scrambled layout (filings from 2017-02 on) -------------------------------------------------
# Labels and values are no longer adjacent, so values are matched to labels by the report's own
# arithmetic identities. A field that fails its identity is left empty and flagged in `note`.

def _amts(text: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"\$([\d,]+\.\d\d)", text)]


def _pcts(text: str) -> list[float]:
    """Percentages written either '%1.07' (2017-18 layout) or '1.07%' (later layout)."""
    rx = r"%\s*(\d+\.\d{2})(?![\d%])|(?<![\d.,$])(\d+\.\d{2})\s*%"
    return [float(a or b) for a, b in re.findall(rx, text)]


def _section(text: str, start: str, end: str, after: int = 0) -> tuple[str, int] | None:
    m = re.search(start, text[after:])
    if not m:
        return None
    s0 = after + m.start()
    e = re.search(end, text[s0 + 1:])
    return (text[s0: s0 + 1 + e.start()], s0) if e else None


def _assign_by_printed_order(chosen: list[float], bucket_pcts: list[float], recv: float):
    """Give each printed bucket pct (label order: 30-59 ... 180+) the amount that matches it best."""
    left = list(chosen)
    out = []
    for p in bucket_pcts:
        a = min(left, key=lambda x: abs(x / recv * 100 - p))
        if abs(a / recv * 100 - p) > 0.0051:
            return None
        left.remove(a)
        out.append(a)
    return out


def _delinquency_scrambled(T: str) -> tuple[dict, str]:
    got = _section(T, r"Delinquency\s*Summary", r"Delinquency\s*Percentage\s*\(60\+")
    if not got:
        return {}, "delinquency section not found"
    amts, pcts = _amts(got[0]), _pcts(got[0])
    if len(amts) < 8:
        return {}, "delinquency amounts not found"
    recv = max(amts)
    rest = list(amts)
    rest.remove(recv)

    def result(amt, total, note=""):
        return {"receivables": recv, "dq_30": amt[0] / recv, "dq_60": amt[1] / recv,
                "dq_90plus": sum(amt[2:]) / recv, "dq_30plus": total / recv}, note

    # The total is the amount equal to the sum of six others (the six age buckets; one may be 0.00).
    for ti, total in enumerate(rest):
        others = rest[:ti] + rest[ti + 1:]
        subsets = [sorted((others[i] for i in c), reverse=True)
                   for c in itertools.combinations(range(len(others)), 6)
                   if abs(sum(others[i] for i in c) - total) <= 0.02]
        if not subsets or total < 50 or total > recv / 2:
            continue
        total_pct = round(total / recv * 100, 2)
        if len(pcts) < 6:
            # Genuinely no percentages in the report: assign by magnitude (assumes 30-59 is the largest bucket).
            return result(subsets[0], total, "dq buckets assigned by magnitude (no pct in report)")
        # Printed bucket pcts are in label order. The total's pct is either present (drop it) or fused to
        # its amount (absent); the '60+ days' pct may also be present (drop the one fitting total - 30-59).
        base = list(pcts)
        hit = [p for p in base if abs(p - total_pct) <= 0.011]
        if hit:
            base.remove(hit[0])
        variants = [base] if len(base) == 6 else []
        if len(base) == 7:
            for p in set(base):
                rest_p = list(base)
                rest_p.remove(p)
                if abs(p - (total_pct - rest_p[0])) <= 0.011:  # 60+ pct = total - 30-59 pct
                    variants.append(rest_p)
        for bucket_pcts in variants:
            for chosen in subsets:
                amt = _assign_by_printed_order(chosen, bucket_pcts, recv)
                if amt:
                    return result(amt, total)
    return {}, "delinquency amounts did not reconcile to total"


def _chargeoffs_scrambled(T: str) -> tuple[dict, str]:
    got = _section(T, r"Delinquency\s*Percentage\s*\(60\+", r"\(1\) For Section 1")
    if not got:
        return {}, "charge-off section not found"
    body = re.sub(r"^Delinquency\s*Percentage\s*\(60\+ Days\):\s*%?\s*\d+\.\d+%?", "", got[0])
    amts, pcts = _amts(body), _pcts(body)
    triples = {(g, r, n) for g, r, n in itertools.permutations(amts, 3) if r > 0 and n > 0 and abs(g - r - n) < 0.011}
    if len(pcts) != 3 or not triples:
        return {}, "charge-off values did not reconcile"
    # Rates print in label order: gross, recoveries, net (NOT sorted: recoveries can exceed net).
    gr, rr, nr = pcts
    if abs(gr - rr - nr) > 0.011:
        return {}, "charge-off rates did not reconcile"
    # Master Trust amounts are the larger set (investor amounts are a ~75-78% share). gross - recoveries = net
    # is symmetric in (recoveries, net), so pair the two amounts with the two rates by ratio to gross.
    g = max(t[0] for t in triples)
    scored = sorted((abs(r / g - rr / gr) + abs(n / g - nr / gr), r, n) for gg, r, n in triples if gg == g)
    best = scored[0]
    if best[0] > 0.02:
        return {}, "charge-off amounts did not match rates"
    if len(scored) > 1 and scored[1][0] - best[0] < 0.004:
        # Rates too close to tell recoveries from net: leave both blank (validate() will flag it) rather than guess.
        return {"gross_chargeoffs_amt": g, "gross_chargeoff_rate": gr / 100,
                "net_chargeoff_rate": nr / 100}, "recoveries/net amounts ambiguous (rates nearly equal)"
    note = ""
    _, r, n = best
    return {"gross_chargeoffs_amt": g, "recoveries_amt": r, "net_chargeoffs_amt": n,
            "gross_chargeoff_rate": gr / 100, "net_chargeoff_rate": nr / 100}, note


def _collections_scrambled(T: str) -> tuple[dict, str]:
    got = _section(T, r"Portfolio Yield", r"Investor Charged\s*-?\s*Off Amount")
    if not got:
        return {}, "collections section not found"
    vals = _pcts(got[0])
    sols = set()
    for j, l in itertools.product(set(vals), repeat=2):
        for k in set(vals):
            if k <= 0 or abs(j + k - l) > 0.011:
                continue
            for h, i in itertools.permutations(set(vals), 2):
                if h > i and abs(h + i - j) <= 0.011:
                    sols.add((h, i, j, k, l))
    if len(sols) != 1:
        return {}, f"payment-rate identities gave {len(sols)} solutions"
    h, i, j, k, l = next(iter(sols))
    rest = list(vals)
    for v in (h, i, j, k, l):
        rest.remove(v)
    if not rest or not (0.05 <= max(rest) / 100 <= 0.30):
        return {"principal_payment_rate": h / 100}, "portfolio yield not identified"
    return {"principal_payment_rate": h / 100, "portfolio_yield": max(rest) / 100}, ""


def parse_scrambled(lines: list[str]) -> tuple[dict, str]:
    T = " ".join(lines)
    out = {"period_end": _date(T[:4000])}
    notes = []
    for fn in (_delinquency_scrambled, _chargeoffs_scrambled, _collections_scrambled):
        part, note = fn(T)
        out.update(part)
        if note:
            notes.append(note)
    return out, "; ".join(notes)


REQUIRED = ["period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
            "gross_chargeoff_rate", "net_chargeoff_rate", "dq_30", "dq_60", "dq_90plus", "principal_payment_rate",
            "portfolio_yield"]


def validate(d: dict) -> list[str]:
    """Identity and range checks applied to the output of either parsing path."""
    missing = [k for k in REQUIRED if d.get(k) is None]
    if missing:
        return ["missing: " + ",".join(missing)]
    bad = []
    if abs(d["gross_chargeoffs_amt"] - d["recoveries_amt"] - d["net_chargeoffs_amt"]) > 0.02:
        bad.append("gross-recoveries!=net")
    if abs(d["dq_30"] + d["dq_60"] + d["dq_90plus"] - d["dq_30plus"]) > 1e-9:
        bad.append("dq buckets!=total")
    if not 0.05 <= d["portfolio_yield"] <= 0.30:
        bad.append("yield out of range")
    if not 0.10 <= d["principal_payment_rate"] <= 0.40:
        bad.append("payment rate out of range")
    return bad


def manual_row(filing) -> Row | None:
    """A hand-transcribed record for a filing whose certificate is an image (see data/manual/)."""
    path = config.ROOT / "data" / "manual" / "discover_manual.json"
    rec = json.loads(path.read_text()).get(filing["accessionNumber"]) if path.exists() else None
    if not rec:
        return None
    recv, dq = rec["receivables"], rec["dq_amounts"]
    data = {k: rec[k] for k in ("period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt",
                                "net_chargeoffs_amt", "gross_chargeoff_rate", "net_chargeoff_rate",
                                "principal_payment_rate", "portfolio_yield")}
    data.update(dq_30=dq["30-59"] / recv, dq_60=dq["60-89"] / recv,
                dq_90plus=(dq["90-119"] + dq["120-149"] + dq["150-179"] + dq["180+"]) / recv,
                dq_30plus=rec["dq_total_amount"] / recv)
    note = "; ".join(["transcribed from image", *validate(data)])
    return Row(trust=TRUST, accession=filing["accessionNumber"], filing_date=filing["filingDate"],
               source_url=rec["source_url"], note=note, **data)


def extract_filing(client: EdgarClient, filing) -> Row | None:
    """filing: a row of filings_10d.csv. Returns None when no performance statement is present."""
    for url in [u for u in filing["ex99_urls"].split(";") if u]:
        lines = html_lines(client.get_text(url))
        if find_line(lines, r"Delinquency\s*Summary") is None:
            continue
        data, note = parse(lines), ""
        if validate(data):  # the adjacent-label parser only works on the 2016 layout; anything else is scrambled
            data, note = parse_scrambled(lines)
        problems = validate(data)
        note = "; ".join(x for x in [note, *problems] if x)
        return Row(trust=TRUST, accession=filing["accessionNumber"], filing_date=filing["filingDate"],
                   source_url=url, note=note, **data)
    return manual_row(filing)
