"""Signal study: does the trust-level credit signal (public on the 10-D filing date) move issuer equity, and when?

Signal (per issuer, per month, known on `public_date`):
    stress = mean of two expanding-window z-scores of 12-month changes: (net charge-off rate, 30+ day delinquency).
Using year-over-year changes removes seasonality; the z-scores use only data up to that month (no look-ahead).
Higher stress = worse credit, so a market that prices it should show NEGATIVE excess returns.

Windows (trading days relative to d0 = first trading day on/after public_date; excess = stock - CRSP value-weighted):
    pre   [-21, -1]  stock already moved before the filing  -> market anticipated it (priced early)
    event [ 0, +1]   reaction to the filing itself          -> priced on release
    post  [+2, +21]  drift after the filing                 -> NOT yet priced (tradable lead)
Inference: OLS with issuer fixed effects, standard errors clustered by calendar month (issuers file on similar days).
CRSP ends 2024-12-31, so equity tests use filings through 2024-11.

Findings (independently reproduced): no statistically significant evidence that equity anticipates (pre), reacts to
(event) or drifts after (post) the signal, nor that earnings-day returns correlate with it. Estimates are mostly
negative but imprecise (minimum detectable effect ~1.5% per unit of stress, 80% power); WFN's post-window result
(p .035) does not survive correction for 15 tests; excluding 2020 shrinks all estimates toward zero. Pre and post
windows of consecutive months overlap (stress is persistent), so they are not independent tests. The reliable
finding is timing: reports are public a median ~68, ~38 and ~7 days before the earnings release (months 1-3 of the quarter).
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from . import config

WINDOWS = {"pre": (-21, -1), "event": (0, 1), "post": (2, 21)}


def signal(panel: pd.DataFrame) -> pd.DataFrame:
    p = panel.sort_values(["issuer", "month"]).copy()
    p["pm"] = pd.PeriodIndex(p["month"], freq="M")
    out = []
    for issuer, g in p.groupby("issuer"):
        g = g.set_index("pm")
        full = g.reindex(pd.period_range(g.index.min(), g.index.max(), freq="M"))
        d = pd.DataFrame(index=full.index)
        for c in ("net_chargeoff_rate", "dq_30plus"):
            chg = full[c] - full[c].shift(12)
            mu = chg.expanding(min_periods=24).mean().shift(1)   # only past data
            sd = chg.expanding(min_periods=24).std().shift(1)
            d[f"z_{c}"] = (chg - mu) / sd
            d[f"d12_{c}"] = chg
        d["stress"] = d[["z_net_chargeoff_rate", "z_dq_30plus"]].mean(axis=1, skipna=False)
        d["issuer"], d["month"] = issuer, d.index.astype(str)
        out.append(d.reset_index(drop=True))
    s = pd.concat(out)
    return panel.merge(s, on=["issuer", "month"], how="left")


def window_returns(sig: pd.DataFrame, rets: pd.DataFrame) -> pd.DataFrame:
    rets = rets.copy()
    rets["date"] = pd.to_datetime(rets["date"])
    rets["ex"] = np.log1p(rets["ret"]) - np.log1p(rets["vwretd"])
    rows = []
    for issuer, r in rets.groupby("issuer"):
        r = r.sort_values("date").reset_index(drop=True)
        dates = r["date"].values
        for s in sig[sig.issuer == issuer].itertuples():
            pdt = pd.Timestamp(s.public_date)
            i = int(np.searchsorted(dates, np.datetime64(pdt)))
            if i + 21 >= len(r) or i - 21 < 0:
                continue
            row = {"issuer": issuer, "month": s.month, "public_date": s.public_date, "stress": s.stress}
            for name, (a, b) in WINDOWS.items():
                row[name] = r["ex"].iloc[i + a: i + b + 1].sum()
            rows.append(row)
    return pd.DataFrame(rows)


def regress(df: pd.DataFrame, y: str):
    d = df.dropna(subset=["stress", y]).copy()
    m = smf.ols(f"{y} ~ stress + C(issuer)", data=d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["month"])[0]})
    # per +1 UNIT of stress (average of two z-scores; its out-of-sample sd is ~1.5 because the z-scores use
    # expanding windows, so per-sd effects are ~1.5x larger)
    return {"window": y, "n": int(m.nobs), "beta_pct_per_unit": 100 * m.params["stress"],
            "se": 100 * m.bse["stress"], "t": m.tvalues["stress"], "p": m.pvalues["stress"],
            "stress_sd": d["stress"].std()}


def earnings_day(sig: pd.DataFrame, rets: pd.DataFrame, earn: pd.DataFrame) -> pd.DataFrame:
    """Excess return on [0, +1] around each earnings announcement vs the stress known BEFORE it: the quarter's last
    month (public 1-23 days before the release). If the market had already priced the trust data, this is ~0."""
    rets = rets.copy()
    rets["date"] = pd.to_datetime(rets["date"])
    rets["ex"] = np.log1p(rets["ret"]) - np.log1p(rets["vwretd"])
    rows = []
    e = earn.dropna(subset=["rdq"]).copy()
    e["rdq"], e["datadate"] = pd.to_datetime(e["rdq"]), pd.to_datetime(e["datadate"])
    for q in e.itertuples():
        m = q.datadate.strftime("%Y-%m")
        s = sig[(sig.issuer == q.issuer) & (sig.month == m)]
        if s.empty or pd.Timestamp(s.public_date.iloc[0]) > q.rdq:
            continue  # the quarter-end report must be public before the earnings release
        r = rets[rets.issuer == q.issuer].sort_values("date").reset_index(drop=True)
        i = int(np.searchsorted(r["date"].values, np.datetime64(q.rdq)))
        if i + 1 >= len(r):
            continue
        rows.append({"issuer": q.issuer, "month": f"{q.rdq:%Y-%m}", "qtr": m, "stress": s.stress.iloc[0],
                     "earn_day": r["ex"].iloc[i:i + 2].sum()})
    return pd.DataFrame(rows)


def timing(panel: pd.DataFrame, earnings: pd.DataFrame) -> pd.DataFrame:
    """Days between a month's public_date and the next earnings announcement (rdq), by month-in-quarter."""
    e = earnings.dropna(subset=["rdq"]).copy()
    e["rdq"] = pd.to_datetime(e["rdq"])
    rows = []
    for s in panel.itertuples():
        pdt = pd.Timestamp(s.public_date)
        nxt = e[(e.issuer == s.issuer) & (e.rdq >= pdt)]["rdq"]
        if len(nxt):
            rows.append({"issuer": s.issuer, "month": s.month, "month_in_quarter": (int(s.month[5:]) - 1) % 3 + 1,
                         "days_before_earnings": (nxt.min() - pdt).days})
    return pd.DataFrame(rows)


def main():
    panel = pd.read_csv(config.PROCESSED_DIR / "panel.csv")
    rets = pd.read_csv(config.PROCESSED_DIR / "market_returns_daily.csv")
    earn = pd.read_csv(config.PROCESSED_DIR / "market_earnings.csv")
    sig = signal(panel)
    sig = sig[(sig.month >= "2016-01") & (sig.public_date <= "2024-11-30")]
    w = window_returns(sig, rets)
    res = pd.DataFrame([regress(w, y) for y in WINDOWS])
    res.to_csv(config.PROCESSED_DIR / "results_pooled.csv", index=False)
    by = pd.DataFrame([{"issuer": i, **regress(g, "post")} for i, g in w.groupby("issuer")])
    ed = earnings_day(sig, rets, earn)
    ed = ed[ed.qtr >= "2016-03"]
    ed_res = {**regress(ed.rename(columns={"qtr": "m"}).assign(month=ed["qtr"]), "earn_day"), "window": "earnings day [0,+1]"}
    # robustness of the post-filing window to the signal definition
    rob = []
    for name, cols in {"net charge-offs only": ["z_net_chargeoff_rate"], "delinquency only": ["z_dq_30plus"]}.items():
        alt = sig.copy()
        alt["stress"] = alt[cols].mean(axis=1, skipna=False)
        rob.append({**regress(window_returns(alt[(alt.month >= "2016-01") & (alt.public_date <= "2024-11-30")], rets), "post"), "variant": name})
    t = timing(sig, earn)
    tm = t.groupby("month_in_quarter")["days_before_earnings"].describe()[["count", "mean", "min", "max"]]
    pd.set_option("display.width", 200)
    print("Pooled (beta = excess return in % per +1 unit of stress):\n", res.round(3).to_string(index=False))
    print("\nEarnings-day test:\n", pd.DataFrame([ed_res]).round(3).to_string(index=False))
    print("\nRobustness (post window):\n", pd.DataFrame(rob).drop(columns="window").round(3).to_string(index=False))
    print("\nPost-window by issuer:\n", by.drop(columns="window").round(3).to_string(index=False))
    print("\nDays the report is public BEFORE the earnings release:\n", tm.round(1).to_string())
    return w, res, by, tm


if __name__ == "__main__":
    main()
