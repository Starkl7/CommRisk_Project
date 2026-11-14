"""IBES analyst consensus for the five issuers' parents (quarterly EPS), from WRDS. Output is git-ignored (licensed).

Link: wrdsapps_link_crsp_ibes.ibcrsphist (permno -> IBES ticker; score 1.0 for all five): AXP, COF, SYF, DFSV (Discover),
ASD1 (Alliance Data / Bread Financial). `statsum_epsus` holds monthly consensus snapshots (statpers) per forecast
period (fpedats) and the actual with its announcement date, so one table gives consensus path, actual and timing.
fpi '6' = the current (next unreported) fiscal quarter.
"""
import os

import pandas as pd

from . import config
from .market import PERMNOS


def fetch(db, start="2015-06-01") -> pd.DataFrame:
    ids = ",".join(str(p) for p in PERMNOS.values())
    link = db.raw_sql(f"select ticker, permno from wrdsapps_link_crsp_ibes.ibcrsphist where permno in ({ids}) and score = 1")
    tick = ",".join(repr(t) for t in link["ticker"].unique())
    d = db.raw_sql(
        "select ticker, statpers, fpedats, numest, meanest, medest, stdev, actual, anndats_act "
        f"from ibes.statsum_epsus where ticker in ({tick}) and measure = 'EPS' and fiscalp = 'QTR' and fpi = '6' "
        f"and statpers >= '{start}'", date_cols=["statpers", "fpedats", "anndats_act"])
    inv = {v: k for k, v in PERMNOS.items()}
    m = dict(zip(link["ticker"], link["permno"].map(inv)))
    d["issuer"] = d["ticker"].map(m)
    return d.sort_values(["issuer", "fpedats", "statpers"]).reset_index(drop=True)


def main():
    from .market import connect
    d = fetch(connect())
    d.to_csv(config.PROCESSED_DIR / "market_ibes.csv", index=False)
    print(d.groupby("issuer").agg(rows=("statpers", "size"), quarters=("fpedats", "nunique"),
                                  first=("fpedats", "min"), last=("fpedats", "max"), no_actual=("actual", lambda s: int(s.isna().sum()))))
