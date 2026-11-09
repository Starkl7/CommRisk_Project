"""Combine the per-trust panels into one issuer-month panel (data/processed/panel.csv).

One row per issuer per calendar month (the month of the report's period_end; Synchrony's old trust ended periods on
the 21st until Apr-2017, which still falls in the same calendar month). Issuers: amex, comet, discover, wfn, synchrony.

Synchrony is the SUM of two registrants (Master Note Trust 'synchrony' and Card Issuance Trust 'synchrony_sit', 2018-09
to 2023-04 both report): amounts are added; dq_* are receivables-weighted (= summed dq amounts / summed receivables);
charge-off, payment and yield rates are weighted by each trust's BOP principal receivables, recovered as
gross_chargeoffs_amt * 12 / gross_chargeoff_rate (exact for the x12 convention the reports use).
Align on `public_date` (the later filing date), never on `month`: reports are filed 8-27 days after period end.
`level_break` marks months whose receivables level is not comparable with the prior month; `irregular_period` marks
Synchrony's 21st-ending periods and the 40-day 2017-05 period (amounts there are not month-comparable; rates are prorated).
Unit mix: payment rate is monthly; charge-off rates and yield are annualized. Levels are NOT comparable across issuers (yield, denominators and payment-rate bases differ); use within-issuer changes.
"""
import pandas as pd

from . import config

ISSUERS = {"amex": ["amex"], "comet": ["comet"], "discover": ["discover"], "wfn": ["wfn"],
           "synchrony": ["synchrony", "synchrony_sit"]}
AMOUNTS = ["receivables", "gross_chargeoffs_amt", "recoveries_amt", "net_chargeoffs_amt"]
DQ = ["dq_30", "dq_60", "dq_90plus", "dq_30plus"]
RATES = ["gross_chargeoff_rate", "net_chargeoff_rate", "principal_payment_rate", "portfolio_yield"]
COLS = ["issuer", "month", "period_end", "public_date", "n_trusts", "composition_change", "level_break", "irregular_period"] + AMOUNTS + DQ + RATES + ["note"]


def load(trust: str) -> pd.DataFrame:
    df = pd.read_csv(config.PROCESSED_DIR / f"panel_{trust}.csv")
    df["trust"] = trust
    df["month"] = pd.to_datetime(df["period_end"]).dt.to_period("M")
    return df


def combine(frames: list[pd.DataFrame], issuer: str) -> pd.DataFrame:
    df = pd.concat(frames, ignore_index=True)
    rows = []
    for month, g in df.groupby("month"):
        notes = [f"{r.trust} {r.period_end}: {r.note}" for r in g.itertuples() if isinstance(r.note, str) and r.note]
        row = {"issuer": issuer, "month": str(month), "period_end": g["period_end"].max(),
               "public_date": g["filing_date"].max(), "n_trusts": len(g)}  # public when the LAST trust filed
        # Synchrony's Master Note Trust periods ended on the 21st until Apr-2017 and one 40-day period ended 2017-05-31
        row["irregular_period"] = bool(((g["trust"] == "synchrony") & (g["period_end"] <= "2017-05-31")).any())
        for c in AMOUNTS:
            row[c] = g[c].sum(min_count=len(g))
        for c in DQ:
            row[c] = (g[c] * g["receivables"]).sum(min_count=len(g)) / g["receivables"].sum() if len(g) else None
        if len(g) == 1:
            for c in RATES:
                row[c] = g[c].iloc[0]
        else:
            w = g["gross_chargeoffs_amt"] * 12 / g["gross_chargeoff_rate"]  # BOP principal receivables
            for c in RATES:
                row[c] = (g[c] * w).sum(min_count=len(g)) / w.sum()
        row["note"] = " | ".join(notes)
        rows.append(row)
    out = pd.DataFrame(rows)
    # True where the set of reporting trusts differs from the previous month: receivables levels jump there
    # (Synchrony 2018-09: Card Issuance Trust starts; 2023-05: Master Note Trust stops), so use rates or changes.
    out["composition_change"] = out["n_trusts"].diff().fillna(0) != 0
    # receivables level not comparable with the previous month: trust set changed or a >30% move (account transfers)
    out["level_break"] = out["composition_change"] | (out["receivables"].pct_change().abs() > 0.30)
    return out


def build() -> pd.DataFrame:
    out = pd.concat([combine([load(t) for t in trusts], issuer) for issuer, trusts in ISSUERS.items()],
                    ignore_index=True)
    return out[COLS].sort_values(["issuer", "month"]).reset_index(drop=True)


def qa(panel: pd.DataFrame) -> list[str]:
    """Problems that must be explained before analysis: gaps, duplicates, bucket order, impossible values."""
    issues = []
    for issuer, g in panel.groupby("issuer"):
        months = pd.PeriodIndex(g["month"], freq="M")
        if months.duplicated().any():
            issues.append(f"{issuer}: duplicate months")
        gaps = [str(m) for m in pd.period_range(months.min(), months.max(), freq="M") if m not in set(months)]
        if gaps:
            issues.append(f"{issuer}: gaps {gaps[0]}..{gaps[-1]} ({len(gaps)} months)")
        if ((g["dq_30plus"] < g["dq_90plus"] - 1e-9) | (g["dq_30"] < 0)).any():
            issues.append(f"{issuer}: dq buckets out of order")
        if (abs(g["dq_30"] + g["dq_60"] + g["dq_90plus"] - g["dq_30plus"]) > 1e-5).any():
            issues.append(f"{issuer}: dq buckets do not sum")
        if (abs(g["gross_chargeoffs_amt"] - g["recoveries_amt"] - g["net_chargeoffs_amt"]) > 0.05).any():
            issues.append(f"{issuer}: gross - recoveries != net")
        if g[AMOUNTS].isna().any().any() or (g["receivables"] <= 0).any():
            issues.append(f"{issuer}: missing or non-positive amounts")
        if (g["net_chargeoff_rate"] > g["gross_chargeoff_rate"] + 1e-9).any():
            issues.append(f"{issuer}: net charge-off rate above gross")
        if ((g["portfolio_yield"] < 0.05) | (g["portfolio_yield"] > 0.6)).any():
            issues.append(f"{issuer}: yield outside 5%-60%")
        for c in RATES + DQ:
            if g[c].isna().any():
                issues.append(f"{issuer}: missing {c} in {int(g[c].isna().sum())} months")
            if ((g[c] < 0) | (g[c] > 1)).any():
                issues.append(f"{issuer}: {c} outside [0, 1]")
    ends = panel.groupby("issuer")["month"].max()
    if ends.nunique() > 1:  # informational: an unbalanced panel silently drops months in cross-issuer regressions
        issues.append("unbalanced end months: " + ", ".join(f"{k} {v}" for k, v in ends.items()))
    return issues
