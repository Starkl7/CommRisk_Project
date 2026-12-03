"""COMET (Capital One Multi-asset Execution Trust): Exhibit 99.1 'Capital One Master Trust, Series 2002-CC'
monthly statement. COMET's collateral is Series 2002-CC of the Capital One Master Trust, and the collateral
performance (delinquencies, charge-offs, collections) is reported at Master Trust level there. Exhibit 99.2
('Card Series Schedule') has no delinquency, charge-off, yield or payment-rate data; it carries only note-level
interest, principal and subordination, investor charge-off reductions and the Excess Spread Amount test.

Definitions (as reported by Capital One):
  * receivables        End of the Month Total Receivables (principal + finance charge + AMF receivables)
  * gross_chargeoffs   'Defaulted Accounts during the Month'; rates are annualized on adjusted beginning
                       principal receivables
  * dq_*               fraction of end-of-month total receivables
  * principal_payment_rate  monthly principal collections / adjusted beginning principal receivables
  * portfolio_yield    'Collections of Finance Charge Receivables' annualized on adjusted beginning principal
                       receivables. NOTE: Capital One's figure includes interchange and recoveries
                       (Discover's FCC yield excludes principal recoveries), so levels are not comparable
                       across issuers; compare changes within issuer. Because recoveries are inside this
                       yield, "yield minus net charge-offs" double counts them for COMET: use
                       yield - recoveries*12/base, or yield minus gross charge-offs.
  * base ('adjusted beginning principal receivables') = beginning principal + additional principal receivables;
                       additional principal is non-zero in 5 months (2018-02/03, 2020-07, 2022-11, 2023-06) and
                       matters in 4 (e.g. 2022-11 payment rate 46.51% on this base vs 50.89% without).
  * Printed rates are 2-decimal; they reproduce from the printed amounts within 0.011 pt in every month (the
                       observed maximum is ~0.0103 pt, for yield in 2019-05/07).
"""

# Issuer-disclosed one-offs that a signal study should not read as credit deterioration.
KNOWN_EVENTS = {
    "2018-08-31": ("includes ~$12.9M one-time net charge-offs from accelerated recognition on deceased-cardholder "
                   "accounts (~+60bp on net rate; issuer-stated ex-item net rate ~2.17%) [filing footnote (d)]"),
}
import calendar
import re
from datetime import date

from ..edgar import EdgarClient
from .base import Row, find_line, glue_markers, html_lines, item_fields

TRUST = "comet"

ITEMS = {
    "total_receivables": r"End of the Month Total Receivables",
    "beg_principal": r"Beginning of the Month Principal Receivables",
    "add_principal": r"Additional Principal Receivables",
    "d30": r"30\s*-\s*59\s*Days", "d60": r"60\s*-\s*89\s*Days", "d90": r"90\s*-\s*119\s*Days",
    "d120": r"120\s*-\s*149\s*Days", "d150": r"150\s*\+\s*Days",
    "tot30": r"Total\s*30\s*\+\s*Days", "pct30": r"Delinquencies\s*30\s*\+",
    "tot60": r"Total\s*60\s*\+\s*Days", "pct60": r"Delinquencies\s*60\s*\+",
    "defaulted": r"Defaulted Accounts during", "defrate": r"Annualized Default Rate",
    "recov": r"Recoveries of Charged-Off Accounts during", "recrate": r"Annualized Recoveries",
    "netdef": r"Defaulted Accounts, net of Recoveries", "netrate": r"Annualized Net Default Rate",
    "ppr": r"Collections of Principal Receivables and Principal",
    "yield": r"Collections of Finance Charge Receivables and",
    "recov_c": r"Recoveries of Charged Off Accounts",  # collections section; used when B-section net items are absent
}


def _period_end(lines: list[str]) -> str | None:
    for line in lines:
        m = re.search(r"MONTHLY PERIOD:\s*([A-Za-z]+)\s+(\d{4})", line)
        if m:
            month = list(calendar.month_name).index(m.group(1).title())
            return date(int(m.group(2)), month, calendar.monthrange(int(m.group(2)), month)[1]).isoformat()
    return None


def parse(lines: list[str]) -> tuple[dict, list[str]]:
    it = {k: item_fields(lines, v) for k, v in ITEMS.items()}
    problems = []

    def amt(k):
        return it[k]["amount"] if it.get(k) else None

    def pct(k):
        return it[k]["pct"] if it.get(k) else None

    recv = amt("total_receivables")
    base = (amt("beg_principal") or 0) + (amt("add_principal") or 0)  # 'adjusted beginning principal receivables'
    out = {"period_end": _period_end(lines), "receivables": recv}
    # delinquencies: five buckets must sum to the printed 30+ total
    buckets = [amt(k) for k in ("d30", "d60", "d90", "d120", "d150")]
    if recv and all(b is not None for b in buckets) and amt("tot30") is not None:
        if abs(sum(buckets) - amt("tot30")) > 0.02:
            problems.append("dq buckets != printed total")
        out.update(dq_30=buckets[0] / recv, dq_60=buckets[1] / recv, dq_90plus=sum(buckets[2:]) / recv,
                   dq_30plus=amt("tot30") / recv)
        if pct("pct30") is not None and abs(out["dq_30plus"] * 100 - pct("pct30")) > 0.0051:
            problems.append("dq 30+ pct != amount/receivables")
        # The printed 60+ pct differs from its own amounts by ~0.005-0.015 pt in three months (2018-08 prints
        # 1.29 vs 1.2844 from amounts; 2018-11 1.46 vs 1.4753; 2019-06 1.29 vs 1.3044). The amounts reconcile to
        # the bucket total and to 'Total 60+ Days', so they are used.
        if pct("pct60") is not None and abs((out["dq_60"] + out["dq_90plus"]) * 100 - pct("pct60")) > 0.03:
            problems.append("dq 60+ pct != amount/receivables")
    if amt("recov") is None and amt("recov_c") is not None and amt("defaulted") is not None:
        # The first two statements (2015-12, 2016-01) have no recoveries/net lines in the losses section:
        # recoveries come from the collections section and net = gross - recoveries (same definition as later).
        it["recov"] = {"amount": amt("recov_c"), "pct": None}
        it["netdef"] = {"amount": round(amt("defaulted") - amt("recov_c"), 2), "pct": None}
        if base:
            out["net_chargeoff_rate"] = round(it["netdef"]["amount"] * 12 / base, 4)  # printed rates carry 2 decimals
        problems.append("net charge-offs derived (gross - recoveries); not reported this month")
    for key, a, p in [("gross", "defaulted", "defrate"), ("recoveries", "recov", "recrate"), ("net", "netdef", "netrate")]:
        if amt(a) is not None:
            out[f"{'recoveries' if key == 'recoveries' else key + '_chargeoffs'}_amt"] = amt(a)
        if base and amt(a) is not None and pct(p) is not None and abs(amt(a) * 12 / base * 100 - pct(p)) > 0.011:
            problems.append(f"{key} rate != amount*12/base")
    if pct("defrate") is not None:
        out["gross_chargeoff_rate"] = pct("defrate") / 100
    if pct("netrate") is not None and "net_chargeoff_rate" not in out:
        out["net_chargeoff_rate"] = pct("netrate") / 100
    if None not in (amt("defaulted"), amt("recov"), amt("netdef")) and \
            abs(amt("defaulted") - amt("recov") - amt("netdef")) > 0.02:
        problems.append("gross - recoveries != net")
    if pct("ppr") is not None:
        out["principal_payment_rate"] = pct("ppr") / 100
        if base and amt("ppr") is not None and abs(amt("ppr") / base * 100 - pct("ppr")) > 0.011:
            problems.append("payment rate != collections/base")
    if pct("yield") is not None:
        out["portfolio_yield"] = pct("yield") / 100
        if base and amt("yield") is not None and abs(amt("yield") * 12 / base * 100 - pct("yield")) > 0.011:
            problems.append("yield != collections*12/base")
    return out, problems


REQUIRED = ["period_end", "receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt",
            "gross_chargeoff_rate", "net_chargeoff_rate", "dq_30", "dq_60", "dq_90plus", "dq_30plus",
            "principal_payment_rate", "portfolio_yield"]


def extract_filing(client: EdgarClient, filing) -> Row | None:
    for url in [u for u in filing["ex99_urls"].split(";") if u]:
        lines = glue_markers(html_lines(client.get_text(url)))
        if find_line(lines, r"DELINQUENCIES\s+AND\s*(LOSSES)?|Defaulted Accounts during") is None:
            continue
        data, problems = parse(lines)
        problems += [f"missing {k}" for k in REQUIRED if data.get(k) is None]
        if data.get("period_end") in KNOWN_EVENTS:
            problems.append(KNOWN_EVENTS[data["period_end"]])
        return Row(trust=TRUST, accession=filing["accessionNumber"], filing_date=filing["filingDate"],
                   source_url=url, note="; ".join(problems), **data)
    return None
