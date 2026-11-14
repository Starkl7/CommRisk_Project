"""CLI: python -m commrisk <stage>. Each stage reads/writes files so it can be rerun alone."""
import argparse
import re
import sys

import pandas as pd

from . import config, filings
from .edgar import EdgarClient

SEARCH = (
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company={q}"
    "&type=10-D&owner=include&count=40"
)


def cmd_resolve(args):
    """Print candidate CIKs for a name so a human can pick the right one (never auto-picked)."""
    client = EdgarClient()
    html = client.get_text(SEARCH.format(q=args.query.replace(" ", "+")))
    # A unique match lands on the company page (CIK in the ATOM link); several matches give a list.
    ciks = sorted(set(re.findall(r"CIK=(\d{10})", html)))
    if not ciks:
        print("no match")
    for cik in ciks:
        meta = client.get_json(filings.SUBMISSIONS.format(name=f"CIK{cik}.json"))
        print(cik, "|", meta.get("name"), "|", "formerNames:", [f["name"] for f in meta.get("formerNames", [])])


def cmd_discover(args):
    """Write filings_10d.csv (10-D) and filings_10da.csv (10-D/A amendments), with Exhibit 99 URLs.

    Filings without Exhibit 99 keep their primary-document URL so the extractor can fall back to it.
    """
    ciks = {k: v for k, v in config.TRUST_CIKS.items() if v}
    if not ciks:
        sys.exit("config.TRUST_CIKS is empty; run `resolve` and fill in verified CIKs first.")
    client = EdgarClient()
    cols = ["trust", "cik", "accessionNumber", "filingDate", "reportDate", "primary_url", "ex99_urls"]
    out = {"10-D": [], "10-D/A": []}
    for trust, cik in ciks.items():
        allf = filings.list_filings(client, cik, refresh=not args.cached)
        for form in out:
            df = filings.only_10d(allf, form)
            df = df[df["filingDate"] >= config.START_DATE].reset_index(drop=True)
            urls = [filings.exhibit99_urls(client, cik, a) for a in df["accessionNumber"]]
            df["trust"] = trust
            df["ex99_urls"] = [";".join(u) for u in urls]
            df["primary_url"] = [
                filings.primary_doc_url(cik, a, d) for a, d in zip(df["accessionNumber"], df["primaryDocument"])
            ]
            out[form].append(df[cols])
            print(f"{trust} {form}: {len(df)} filings, {sum(1 for u in urls if not u)} without Ex.99")
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    pd.concat(out["10-D"]).to_csv(config.PROCESSED_DIR / "filings_10d.csv", index=False)
    pd.concat(out["10-D/A"]).to_csv(config.PROCESSED_DIR / "filings_10da.csv", index=False)
    print(f"network calls this run: {client.network_calls}")


def cmd_download(args):
    """Fetch every Exhibit 99 listed by `discover` into the cache (resumable)."""
    table = pd.read_csv(config.PROCESSED_DIR / "filings_10d.csv", dtype=str).fillna("")
    urls = [u for cell in table["ex99_urls"] for u in cell.split(";") if u]
    client = EdgarClient()
    for i, url in enumerate(urls, 1):
        client.get_bytes(url)
        if i % 25 == 0:
            print(f"{i}/{len(urls)}")
    print(f"done: {len(urls)} documents, {client.network_calls} network calls")


def cmd_extract(args):
    """Run one trust's extractor over its 10-D filings -> data/processed/panel_<trust>.csv."""
    from .extractors import EXTRACTORS
    table = pd.read_csv(config.PROCESSED_DIR / "filings_10d.csv", dtype=str).fillna("")
    table = table[table["trust"] == args.trust]
    client, rows, skipped = EdgarClient(), [], []
    for _, f in table.iterrows():
        row = EXTRACTORS[args.trust](client, f)
        (rows if row else skipped).append(row.asdict() if row else f["filingDate"])
    out = config.PROCESSED_DIR / f"panel_{args.trust}.csv"
    panel = pd.DataFrame(rows)
    panel.to_csv(out, index=False)
    # Guard against silently dropped months and unexplained flags.
    periods = pd.to_datetime(panel["period_end"]).dt.to_period("M")
    gaps = [str(m) for m in pd.period_range(periods.min(), periods.max(), freq="M") if m not in set(periods)]
    flagged = panel[panel["note"].fillna("") != ""][["period_end", "note"]]
    print(f"  month gaps: {gaps or 'none'}; duplicate periods: {int(periods.duplicated().sum())}; "
          f"rows with notes: {len(flagged)}")
    for _, r in flagged.iterrows():
        print(f"    {r['period_end']}: {r['note']}")
    print(f"{args.trust}: {len(rows)} rows -> {out.name}; no statement in {len(skipped)} filings: {skipped}")


def cmd_panel(args):
    """Combine per-trust panels into data/processed/panel.csv and print QA findings."""
    from . import panel
    out = panel.build()
    out.to_csv(config.PROCESSED_DIR / "panel.csv", index=False)
    print(out.groupby("issuer")["month"].agg(["count", "min", "max"]).to_string())
    print("QA issues:", panel.qa(out) or "none")


def main():
    p = argparse.ArgumentParser(prog="commrisk")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resolve")
    r.add_argument("query")
    r.set_defaults(fn=cmd_resolve)
    d = sub.add_parser("discover")
    d.add_argument("--cached", action="store_true", help="reuse cached submissions JSON")
    d.set_defaults(fn=cmd_discover)
    sub.add_parser("download").set_defaults(fn=cmd_download)
    e = sub.add_parser("extract")
    e.add_argument("trust")
    e.set_defaults(fn=cmd_extract)
    sub.add_parser("market").set_defaults(fn=lambda a: __import__("commrisk.market", fromlist=["main"]).main())
    sub.add_parser("ibes").set_defaults(fn=lambda a: __import__("commrisk.ibes", fromlist=["main"]).main())
    sub.add_parser("panel").set_defaults(fn=cmd_panel)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
