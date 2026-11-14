"""Do the trust reports carry information about the NEXT earnings release? (EPS surprises and analyst revisions.)

Event = (issuer, fiscal quarter). For each of the quarter's three monthly trust reports filed BEFORE the earnings
announcement (public 68 / 38 / 7 days before, on average) the signal is `stress` (commrisk.analysis.signal).
  surprise      = (actual - last consensus mean before the announcement) / |that consensus|   [percent surprise]
  surprise_px   = same numerator scaled by the stock price (CRSP, available to 2024-12 only)
  revision      = change in the consensus mean from the last snapshot BEFORE the filing's public_date to the last
                  snapshot within 35 days after it (and before the announcement), scaled by |base consensus|
  surprise_resid= actual - consensus at the end of that window, i.e. the part analysts did NOT absorb after the filing
Higher stress = worse credit, so a signal that is informative and not fully priced in consensus gives NEGATIVE betas.
FINDINGS (see results_earnings_info.csv; an independent referee reproduced the headline numbers): the price-scaled surprise
on the quarter-end report is -0.29% of price per unit of stress (p .003, 24 quarters, 114 events). One sd of stress
in this sample (1.54) is -0.45% of price, about 52% of the mean absolute surprise (0.87%). Price scaling is the best of
several scalings (percent-of-consensus p .15, beat dummy p .09), so the Holm-adjusted p in the results file (m = 4: price-
scaled surprise, beat, revision all reports, revision first-month report) is a within-family number defined after the fact.
The estimate keeps a similar size with quarter fixed effects (-0.23, p .15) and excluding 2020 (-0.22, p .046) but is not
distinguishable from zero once common quarter shocks are removed, so issuer-specific information cannot be ruled out;
2020 alone is -1.38 (p .014). Percent-of-consensus surprise is fragile (near-zero EPS in Q2 2020); revisions after the
filing are small (all reports p .65; significant excluding 2020 and from 2022 on); the 2025+ sample is six quarters
(percent surprise only, p .49). Provision data to test a reserve mechanism is unavailable.
Inference: OLS with issuer fixed effects, SEs clustered by fiscal quarter (issuers announce around the same dates);
permutation p-values shuffle stress across quarters within issuer. Percent surprises are winsorized at 1/99%.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from . import analysis, config

REV_DAYS = 35


def events(sig: pd.DataFrame, ibes: pd.DataFrame, rets: pd.DataFrame | None = None) -> pd.DataFrame:
    ibes = ibes.dropna(subset=["meanest", "anndats_act", "actual"]).copy()
    for c in ("statpers", "fpedats", "anndats_act"):
        ibes[c] = pd.to_datetime(ibes[c])
    sig = sig.copy()
    sig["pm"] = pd.PeriodIndex(sig["month"], freq="M")
    sig["pub"] = pd.to_datetime(sig["public_date"])
    px = None
    if rets is not None:
        rets = rets.copy()
        rets["date"] = pd.to_datetime(rets["date"])
        px = {i: g.sort_values("date").set_index("date")["prc"].abs() for i, g in rets.groupby("issuer")}
    rows = []
    for (issuer, fpe), g in ibes.groupby(["issuer", "fpedats"]):
        ann = g["anndats_act"].iloc[0]
        actual = g["actual"].iloc[0]
        final = g[g.statpers < ann].sort_values("statpers")
        if final.empty:
            continue
        cons = final["meanest"].iloc[-1]
        row0 = {"issuer": issuer, "fpedats": fpe, "ann": ann, "actual": actual, "cons_final": cons,
                "surprise": (actual - cons) / abs(cons) if cons else np.nan, "beat": float(actual > cons),
                "numest": final["numest"].iloc[-1]}
        if px is not None and issuer in px:
            p = px[issuer][px[issuer].index < ann]
            row0["surprise_px"] = (actual - cons) / p.iloc[-1] if len(p) and ann <= px[issuer].index.max() else np.nan
        qm = [fpe.to_period("M") - k for k in (2, 1, 0)]  # the quarter's three months
        for k, m in enumerate(qm, start=1):
            s = sig[(sig.issuer == issuer) & (sig.pm == m)]
            if s.empty or pd.isna(s["stress"].iloc[0]) or s["pub"].iloc[0] >= ann:
                continue
            pub = s["pub"].iloc[0]
            base = g[g.statpers < pub].sort_values("statpers")
            end = g[(g.statpers > pub) & (g.statpers <= pub + pd.Timedelta(REV_DAYS, unit="D")) & (g.statpers < ann)].sort_values("statpers")
            r = dict(row0, month_in_qtr=k, stress=s["stress"].iloc[0], public_date=pub, days_before=(ann - pub).days)
            if len(base) and len(end):
                b, e = base["meanest"].iloc[-1], end["meanest"].iloc[-1]
                r.update(revision=(e - b) / abs(b) if b else np.nan, surprise_resid=(actual - e) / abs(e) if e else np.nan,
                         surprise_resid_px=np.nan)
            rows.append(r)
    out = pd.DataFrame(rows)
    for c in ("surprise", "surprise_px", "revision", "surprise_resid"):
        if c in out and out[c].notna().sum() >= 50:  # winsorize only with enough observations
            lo, hi = out[c].quantile([.01, .99])
            out[c] = out[c].clip(lo, hi)
    out["qtr"] = out["fpedats"].dt.strftime("%Y-%m")
    return out.sort_values(["issuer", "fpedats", "month_in_qtr"]).reset_index(drop=True)


def ols(df: pd.DataFrame, y: str, x="stress", controls="", qfe=False):
    cols = [x, y] + [c.strip() for c in controls.split("+") if c.strip()]
    d = df.dropna(subset=cols).copy()
    if d["issuer"].nunique() < 2 or len(d) < 15:
        return None
    m = smf.ols(f"{y} ~ {x}{controls} + C(issuer)" + (" + C(qtr)" if qfe else ""), data=d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["qtr"])[0]})
    return {"n": int(m.nobs), "quarters": int(d["qtr"].nunique()), "beta": m.params[x], "se": m.bse[x], "t": m.tvalues[x],
            "p": m.pvalues[x]}


def permutation_p(df: pd.DataFrame, y: str, reps=2000, seed=0) -> float:
    """Share of within-issuer shuffles of stress whose |beta| is at least the observed one."""
    d = df.dropna(subset=["stress", y]).copy()
    rng = np.random.default_rng(seed)

    def beta(x):
        Y = d[y].to_numpy()
        iss = d["issuer"].to_numpy()
        num = den = 0.0
        for i in np.unique(iss):
            k = iss == i
            xs, ys = x[k] - x[k].mean(), Y[k] - Y[k].mean()
            num += (xs * ys).sum()
            den += (xs * xs).sum()
        return num / den
    obs = beta(d["stress"].to_numpy())
    cnt = 0
    for _ in range(reps):
        sh = d["stress"].to_numpy().copy()
        for i in d["issuer"].unique():
            k = np.where(d["issuer"].to_numpy() == i)[0]
            sh[k] = rng.permutation(sh[k])
        cnt += abs(beta(sh)) >= abs(obs) - 1e-15
    return (cnt + 1) / (reps + 1)


def run(ev: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def add(label, df, y, **kw):
        r = ols(df, y, **kw)
        if r:
            rows.append({"spec": label, "outcome": y, **r})
    q3, q1 = ev[ev.month_in_qtr == 3], ev[ev.month_in_qtr == 1]
    add("quarter-end report (7d before)", q3, "surprise")
    add("first-month report (68d before)", q1, "surprise")
    add("quarter-end, price-scaled", q3, "surprise_px")
    add("quarter-end, price-scaled, ex-2020", q3[ex20_q3 := ~q3.fpedats.between("2020-01-01", "2020-12-31")], "surprise_px")
    add("quarter-end, price-scaled, 2020 only", q3[~ex20_q3], "surprise_px")
    add("quarter-end, price-scaled, QUARTER fixed effects", q3, "surprise_px", qfe=True)
    add("quarter-end, beat dummy", q3, "beat")
    add("all 3 reports, revision after filing", ev, "revision")
    add("first-month report, revision", q1, "revision")
    add("all 3 reports, surprise net of revision", ev, "surprise_resid")
    ex20 = ~ev.fpedats.between("2020-01-01", "2020-12-31")
    add("quarter-end, ex-2020", q3[ex20[q3.index]], "surprise")
    add("quarter-end, 2022+", q3[q3.fpedats >= "2022-01-01"], "surprise")
    add("quarter-end, 2025+ (out of sample)", q3[q3.fpedats >= "2025-01-01"], "surprise")
    add("revision, ex-2020", ev[ex20], "revision")
    add("revision, 2022+", ev[ev.fpedats >= "2022-01-01"], "revision")
    # does stress add to simple earnings momentum? (prior quarter's surprise)
    prev = ev.drop_duplicates(["issuer", "fpedats"])[["issuer", "fpedats", "surprise"]].sort_values(["issuer", "fpedats"])
    prev["surprise_lag"] = prev.groupby("issuer")["surprise"].shift(1)
    q3p = q3.merge(prev[["issuer", "fpedats", "surprise_lag"]], on=["issuer", "fpedats"], how="left")
    add("quarter-end, controlling for last quarter's surprise", q3p, "surprise", controls=" + surprise_lag")
    return pd.DataFrame(rows)


def per_issuer(ev: pd.DataFrame, y="surprise") -> pd.DataFrame:
    q3 = ev[ev.month_in_qtr == 3]
    out = []
    for i, g in q3.dropna(subset=["stress", y]).groupby("issuer"):
        b = np.polyfit(g["stress"], g[y], 1)
        out.append({"issuer": i, "n": len(g), "beta": b[0], "corr": np.corrcoef(g["stress"], g[y])[0, 1]})
    return pd.DataFrame(out)


def terciles(ev: pd.DataFrame) -> pd.DataFrame:
    """Within-issuer stress terciles of the quarter-end report: mean surprise, miss rate, mean revision."""
    q3 = ev[ev.month_in_qtr == 3].dropna(subset=["stress", "surprise"]).copy()
    q3["tercile"] = q3.groupby("issuer")["stress"].transform(lambda s: pd.qcut(s.rank(method="first"), 3, labels=["low", "mid", "high"]))
    return q3.groupby("tercile", observed=True).agg(n=("surprise", "size"), mean_surprise_pct=("surprise", lambda s: 100 * s.mean()),
                                                     miss_rate=("beat", lambda s: 1 - s.mean()), mean_revision_pct=("revision", lambda s: 100 * s.mean()))


def main():
    panel = pd.read_csv(config.PROCESSED_DIR / "panel.csv")
    sig = analysis.signal(panel)
    ibes = pd.read_csv(config.PROCESSED_DIR / "market_ibes.csv")
    rets = pd.read_csv(config.PROCESSED_DIR / "market_returns_daily.csv")
    ev = events(sig, ibes, rets)
    res = run(ev)
    q3 = ev[ev.month_in_qtr == 3]
    res["perm_p"] = np.nan
    res.loc[res.spec == "quarter-end report (7d before)", "perm_p"] = permutation_p(q3, "surprise")
    res.loc[res.spec == "all 3 reports, revision after filing", "perm_p"] = permutation_p(ev, "revision")
    fam = ["quarter-end, price-scaled", "quarter-end, beat dummy", "all 3 reports, revision after filing",
           "first-month report, revision"]
    m = res.spec.isin(fam)
    res["holm_p_family4"] = np.nan
    res.loc[m, "holm_p_family4"] = (res.loc[m, "p"] * len(fam)).clip(upper=1.0).where(res.loc[m, "p"] == res.loc[m, "p"].min(),
                                                                                       np.nan)
    # Holm step-down over the 4 family p-values
    order = res.loc[m].sort_values("p").index
    run_max = 0.0
    for k, i in enumerate(order):
        run_max = max(run_max, min(1.0, (len(fam) - k) * res.loc[i, "p"]))
        res.loc[i, "holm_p_family4"] = run_max
    res.to_csv(config.PROCESSED_DIR / "results_earnings_info.csv", index=False)
    pd.set_option("display.width", 220)
    print(f"events: {ev[['issuer','fpedats']].drop_duplicates().shape[0]} issuer-quarters, {len(ev)} issuer-quarter-reports")
    print("stress sd in sample: %.2f; surprise sd: %.1f%%" % (q3.stress.std(), 100 * q3.surprise.std()))
    print(res.round(4).to_string(index=False))
    print("\nPer issuer (quarter-end report):\n", per_issuer(ev).round(3).to_string(index=False))
    print("\nBy within-issuer stress tercile:\n", terciles(ev).round(3).to_string())
    return ev, res


if __name__ == "__main__":
    main()
