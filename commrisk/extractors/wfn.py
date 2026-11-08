"""World Financial Network Credit Card Master Note Trust (Comenity / Bread Financial): Exhibit 99 'Monthly
Noteholder's Statement'.

Sections III 'Receivables in the Trust' and IV 'Receivables Performance Summary' are trust-level (they print once,
ahead of the per-series sections). Items are lettered '(a) label'. The yield table is per series.

No statement exists for Sep-2022 .. May-2023 (10-Ds filed 2022-10 .. 2023-06): the 10-D body says the last public
series matured, 'there is no Monthly Noteholder's Statement attached hereto'. Those filings yield no row.

Definitions (WFN's own, which differ from the other trusts):
  * receivables  End of Month PRINCIPAL receivables, the base of WFN's delinquency percentages (others use total)
  * dq_*         31-60, 61-90 and 91+ (91-120, 121-150, 151+) days as a share of end principal receivables;
                 the 1-30 day bucket is excluded so dq_30plus is comparable with the other trusts (WFN's printed
                 'Total delinquencies' includes 1-30 days)
  * gross/net charge-off rate   as printed: amount * 12 / end-of-month principal receivables (annualized)
  * principal_payment_rate   principal collections / (beginning principal + any positive net addition of principal
                 receivables), computed here, as COMET does ('adjusted beginning principal'). WFN's printed 'Monthly
                 Payment Rate' is TOTAL collections (principal + finance charge) over that same base: it equals
                 total/beginning in 115 months and total/(beginning + net addition) in the 5 months with a large
                 addition (2017-12, 2018-09, 2020-07, 2021-06, 2025-08). 2016-12 prints 17.12% against 17.92% by either
                 base (unexplained; flagged). Not day-normalized (Amex normalizes to 30 days).
  * portfolio_yield   'Gross Portfolio Yield (current month)': finance-charge collections allocable to a series /
                 its collateral amount, annualized. Individual series can deviate (new or amortizing
                 series), so the median across series is used and compared with a trust-level estimate
                 (finance-charge collections * 12 / average principal), which it tracks to ~0.8 pt (sd). A series'
                 yield equals Floating Allocation of Finance Charges * 12 / collateral amount, except in its first
                 month, when it is prorated (so months with a new series read low and are flagged).
"""
import calendar
import re
import statistics
from datetime import date

from ..edgar import EdgarClient
from .base import Row, find_line, first_line_value_cells, glue_markers, html_lines, item_fields, split_inline_items

TRUST = "wfn"
M = r"\([a-z]{1,2}\)"
TOL_PCT = 0.0051  # printed percentages carry 2 decimals
YIELD_VS_TRUST = 1.5  # pt: flag a median series yield this far from the trust-level estimate

ITEMS = {
    "beg_prin": r"Beginning of the Month Principal Receivables",
    "end_prin": r"End of Month Principal Receivables",
    "coll_prin": r"Collection of Principal Receivables",          # section III (b)
    "coll_prin_iv": r"Collections of Principal Receivables",     # section IV (a)
    "coll_fc": r"Collections of Finance Charge",
    "tot_coll": r"Total Collections",
    "mpr": r"Monthly Payment Rate",
    "d1": r"1-30 days", "d31": r"31-60 days", "d61": r"61-90 days", "d91": r"91-120 days",
    "d121": r"121-150 days", "d151": r"151\+ days", "dtot": r"Total delinquencies",
    "gross_co": r"Gross Charge-Offs", "recov": r"Recoveries \(includes", "net_co": r"Net Principal Charge-Offs",
    "recov_iii": r"Recoveries of previously",
    "defaulted": r"Defaulted Receivables", "dilution": r"Dilution", "sales": r"Sales",
}


def period_end(lines: list[str]) -> str | None:
    text = " ".join(lines[:60])
    m = re.search(r"during the month of ([A-Za-z]+) (\d{4})", text)
    if m:
        month, year = list(calendar.month_name).index(m.group(1).title()), int(m.group(2))
    elif m := re.search(r"Monthly Period:\s*\|?\s*([A-Za-z]{3})-(\d{2})", text):  # 'Jun-23' form
        month, year = list(calendar.month_abbr).index(m.group(1).title()), 2000 + int(m.group(2))
    else:
        return None
    return date(year, month, calendar.monthrange(year, month)[1]).isoformat()


def signed_amount(lines: list[str], label: str) -> float | None:
    """Amount of a '(f) Net (Removal)/Addition ...' item: negative when printed in parentheses '$(92,481.00)'."""
    i = find_line(lines, rf"^{M}\s*\|?\s*{label}")
    if i is None:
        return None
    end = i + 1
    while end < len(lines) and end - i < 6 and not re.match(rf"^{M}", lines[end]):
        end += 1
    text = " ".join(first_line_value_cells(lines[i], M) + lines[i + 1:end])
    m = re.search(r"(\()?\s*([\d,]*\d\.\d\d)\s*(\))?", text)
    if not m:
        return None
    v = float(m.group(2).replace(",", ""))
    return -v if m.group(1) or m.group(3) else v


def current_rate(lines: list[str], label: str) -> float | None:
    """The '(i) Current' sub-item under a '(s)/(u) ... Rate' heading, as a percentage."""
    i = find_line(lines, label)
    if i is None:
        return None
    got = item_fields(lines, r"Current", start=i, marker=M)
    return got["pct"] if got else None


def series_yields(lines: list[str]) -> list[float]:
    """All 'Gross Portfolio Yield (current month)' values (one per series in the statement)."""
    i = find_line(lines, r"^\([a-z]{1,2}\)\s*\|?\s*Gross Portfolio Yield \(current")
    if i is None:
        return []
    end = i + 1
    while end < len(lines) and end - i < 120 and not re.match(r"^\([a-z]{1,2}\)", lines[end]):
        end += 1
    cells = first_line_value_cells(lines[i], M) + [c.strip() for c in " | ".join(lines[i + 1:end]).split(" | ")]
    toks = re.findall(r"%|[\d,]*\d(?:\.\d+)?", " ".join(c for c in cells if c and not re.search(r"[A-Za-z]", c)))
    return [float(t) for t, nxt in zip(toks, toks[1:] + [""]) if nxt == "%" and t != "%"]


def build(lines: list[str]) -> tuple[dict, list[str], dict]:
    it = {k: item_fields(lines, v, marker=M) for k, v in ITEMS.items()}
    a = lambda k: it[k]["amount"] if it.get(k) else None
    p = lambda k: it[k]["pct"] if it.get(k) else None
    problems: list[str] = []
    out: dict = {"period_end": period_end(lines)}
    end_prin, beg_prin = a("end_prin"), a("beg_prin")
    out["receivables"] = end_prin
    buckets = [a(k) for k in ("d31", "d61", "d91", "d121", "d151")]
    if end_prin and None not in buckets and None not in (a("d1"), a("dtot")):
        if abs(a("d1") + sum(buckets) - a("dtot")) > 0.02:
            problems.append("dq buckets != printed total")
        out.update(dq_30=buckets[0] / end_prin, dq_60=buckets[1] / end_prin,
                   dq_90plus=sum(buckets[2:]) / end_prin, dq_30plus=sum(buckets) / end_prin)
        for k in ("d1", "d31", "d61", "d91", "d121", "d151", "dtot"):
            if p(k) is not None and abs(a(k) / end_prin * 100 - p(k)) > TOL_PCT:
                problems.append(f"{k} pct != amount/end principal")
    gross, recov, net = a("gross_co"), a("recov"), a("net_co")
    if None not in (gross, recov, net):
        out.update(gross_chargeoffs_amt=gross, recoveries_amt=recov, net_chargeoffs_amt=net)
        if abs(gross - recov - net) > 0.02:
            problems.append("gross - recoveries != net")
    if a("recov_iii") is not None and recov is not None and abs(a("recov_iii") - recov) > 0.02:
        problems.append("recoveries differ between sections III and IV")
    for key, label, amount in (("gross_chargeoff_rate", r"Gross Principal Charge-Off Rate", gross),
                               ("net_chargeoff_rate", r"Net Principal Charge-Off Rate", net)):
        rate = current_rate(lines, label)
        if rate is not None:
            out[key] = round(rate / 100, 6)
            if end_prin and amount is not None and abs(amount * 12 / end_prin * 100 - rate) > TOL_PCT:
                problems.append(f"{key} != amount*12/end principal")
    net_add = signed_amount(lines, r"Net \(Removal\)/Addition")
    parts = [beg_prin, a("coll_prin"), a("defaulted"), a("dilution"), a("sales"), net_add]
    if end_prin is not None and None not in parts:
        roll = parts[0] - parts[1] - parts[2] - parts[3] + parts[4] + parts[5]
        if abs(roll - end_prin) > 0.05:  # the report's own roll-forward: (g) = a - b - c - d + e + f
            problems.append("principal roll-forward does not reconcile")
    if a("coll_prin") is not None and a("coll_prin_iv") is not None and abs(a("coll_prin") - a("coll_prin_iv")) > 0.02:
        problems.append("principal collections differ between sections III and IV")
    if a("coll_prin_iv") is not None and a("coll_fc") is not None and a("tot_coll") is not None and \
            abs(a("coll_prin_iv") + a("coll_fc") - a("tot_coll")) > 0.02:
        problems.append("total collections != principal + finance charge")
    if beg_prin and a("coll_prin") is not None:
        base = beg_prin + (net_add if net_add and net_add > 0 else 0.0)  # adjusted beginning principal receivables
        out["principal_payment_rate"] = round(a("coll_prin") / base, 6)
        if p("mpr") is not None and a("tot_coll") is not None:
            cands = [base, beg_prin]  # the printed rate uses the widened base in net-addition months, else beginning
            if min(abs(a("tot_coll") / c * 100 - p("mpr")) for c in cands) > TOL_PCT:
                problems.append(f"printed payment rate {p('mpr')}% not reproduced by total collections / "
                                f"(beginning principal [+ net addition])")
    ys = series_yields(lines)
    if ys:
        out["portfolio_yield"] = round(statistics.median(ys) / 100, 6)
        if not 5 <= statistics.median(ys) <= 60:
            problems.append("yield out of range")
        fc = a("coll_fc")
        if fc is not None and beg_prin and end_prin:
            est = fc * 12 / ((beg_prin + end_prin) / 2) * 100  # trust-level finance-charge yield on average principal
            if abs(statistics.median(ys) - est) > YIELD_VS_TRUST:
                problems.append(f"series yield {statistics.median(ys):.2f}% vs trust-level estimate {est:.2f}% "
                                "(single amortizing series, a new series with a prorated first month, or a large receivables transfer)")
    return out, problems, {"yields": ys, "net_add": net_add, **{k: v for k, v in it.items()}}


REQUIRED = ["period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
            "gross_chargeoff_rate", "net_chargeoff_rate", "dq_30", "dq_60", "dq_90plus", "dq_30plus",
            "principal_payment_rate", "portfolio_yield"]


def extract_filing(client: EdgarClient, filing) -> Row | None:
    urls = [u for u in filing["ex99_urls"].split(";") if u]
    for url in urls:
        lines = split_inline_items(glue_markers(html_lines(client.get_text(url))))
        if find_line(lines, r"RECEIVABLES IN THE TRUST") is None:
            continue
        data, problems, _ = build(lines)
        problems += [f"missing {k}" for k in REQUIRED if data.get(k) is None]
        return Row(trust=TRUST, accession=filing["accessionNumber"], filing_date=filing["filingDate"],
                   source_url=url, note="; ".join(problems), **data)
    if urls:  # exhibits exist but none holds the statement: a layout change must not silently drop a month
        raise ValueError(f"WFN {filing['filingDate']}: exhibits present but no 'Receivables in the Trust' section")
    return None  # body-only 10-D: no Monthly Noteholder's Statement was published (Sep-2022 .. May-2023)
