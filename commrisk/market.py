"""Equity market data from WRDS: daily CRSP returns for the five issuers' parents and Compustat quarterly earnings dates.

Credentials: the `wrds` library reads ~/.pgpass (created on first interactive connect); the username comes from the
WRDS_USERNAME environment variable. Nothing secret is stored in the repo. CRSP/Compustat are licensed: the outputs
(data/processed/market_*.csv) are git-ignored and must not be redistributed.

Issuer -> parent equity (CRSP permno, checked against crsp.msenames):
  amex 59176 AXP | comet 81055 COF | discover 92121 DFS (acquired by COF 2025; CRSP data ends 2024-12-31)
  synchrony 14776 SYF | wfn 89002 ADS (Alliance Data Systems, renamed Bread Financial / BFH 2022-04; same permno).
Caveat: WFN's parent also owned other businesses (LoyaltyOne until 2021-11), and Synchrony/Amex/COF securitize only
part of their card books, so equity returns reflect the whole business, not just the trust.
CRSP in this subscription ends 2024-12-31, so equity tests cover filings through 2024-12.
"""
import os

import pandas as pd

from . import config

PERMNOS = {"amex": 59176, "comet": 81055, "discover": 92121, "synchrony": 14776, "wfn": 89002}


def connect():
    import wrds
    return wrds.Connection(wrds_username=os.environ["WRDS_USERNAME"])


def fetch_returns(db, start="2015-10-01") -> pd.DataFrame:
    ids = ",".join(str(p) for p in PERMNOS.values())
    d = db.raw_sql(f"select permno, date, ret, prc from crsp.dsf where permno in ({ids}) and date >= '{start}'",
                   date_cols=["date"])
    inv = {v: k for k, v in PERMNOS.items()}
    d["issuer"] = d["permno"].map(inv)
    mkt = db.raw_sql(f"select date, vwretd from crsp.dsi where date >= '{start}'", date_cols=["date"])
    out = d.merge(mkt, on="date", how="left")
    return out[["issuer", "permno", "date", "ret", "vwretd", "prc"]].sort_values(["issuer", "date"]).reset_index(drop=True)


def fetch_earnings(db, start="2015-01-01") -> pd.DataFrame:
    """Quarterly earnings announcement dates (rdq) and provision for loan losses (pllq) from Compustat."""
    # CRSP-Compustat link (not ticker lookups: AXP/COF/DFS/ADS tickers were reused by other firms)
    ids = ",".join(str(p) for p in PERMNOS.values())
    link = db.raw_sql(f"select distinct gvkey, lpermno as permno from crsp.ccmxpf_lnkhist where lpermno in ({ids}) "
                      "and linktype in ('LC','LU') and linkprim in ('P','C')")
    gv = ",".join(repr(g) for g in link["gvkey"])
    q = db.raw_sql(f"select gvkey, datadate, rdq, fyearq, fqtr, pllq from comp.fundq where gvkey in ({gv}) "
                   f"and datadate >= '{start}' and indfmt='INDL' and datafmt='STD' and consol='C' and popsrc='D'",
                   date_cols=["datadate", "rdq"])
    inv = {v: k for k, v in PERMNOS.items()}
    q["issuer"] = q["gvkey"].map(dict(zip(link["gvkey"], link["permno"].map(inv))))
    return q.dropna(subset=["issuer"]).sort_values(["issuer", "datadate"]).reset_index(drop=True)


def main():
    db = connect()
    r, e = fetch_returns(db), fetch_earnings(db)
    r.to_csv(config.PROCESSED_DIR / "market_returns_daily.csv", index=False)
    e.to_csv(config.PROCESSED_DIR / "market_earnings.csv", index=False)
    print(r.groupby("issuer")["date"].agg(["count", "min", "max"]).to_string())
    print(e.groupby("issuer").agg(n=("datadate", "count"), first=("datadate", "min"), last=("datadate", "max"),
                                  no_rdq=("rdq", lambda s: int(s.isna().sum()))).to_string())
