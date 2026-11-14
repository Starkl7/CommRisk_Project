# Credit card trust 10-D filings as an early credit-risk signal

*Dhrubojeet Haldar, Subham Khinchi, Paras Gupta · NC State, Financial Risk Management in Commercial Banks. Numbers come from `notebooks/final.ipynb` (figures in `figures/`) and the committed result tables in `data/processed/results_*.csv`, except items marked "reviewer scratch", which come from independent reviewers' analyses whose scripts are not in this repo.*

## Question
Credit-card issuers securitize receivables into master trusts that file a monthly servicer report (SEC Form 10-D, Exhibit 99) with charge-offs, recoveries, delinquencies, payment rate and yield. The reports are public about two weeks after month end (median lag 15 days, maximum 27). Do they give an earlier read on issuer credit risk than earnings, and does the equity market price it?

## Data and method
- **Trusts:** Amex Credit Account Master Trust, Capital One Multi-asset Execution Trust (COMET), Discover Card Execution Note Trust, Synchrony (Master Note Trust + Card Issuance Trust, summed) and World Financial Network / Bread Financial. Dec 2015 - Sep 2026, 631 issuer-months (Discover's filings end Nov 2025; WFN has no published statement Sep 2022 - May 2023).
- **Extraction:** one extractor per trust behind a common schema, each validated against the report's own identities (bucket sums, gross - recoveries = net, rates reproduced from amounts) and then re-parsed in full by a separate reviewer (an AI agent) with its own parser; 126 tests.
- **Signal:** `stress` = mean of two expanding-window z-scores (past data only) of the 12-month change in net charge-off rate and 30+ day delinquency. Higher = worse credit. Levels are not comparable across issuers; only within-issuer changes are used.
- **Market data (WRDS):** CRSP daily returns (to Dec 2024), Compustat earnings dates, IBES consensus.
- **Tests:** issuer fixed effects, errors clustered by month (returns) or quarter (earnings).

## Findings
1. **Timing.** The report for the first, second and third month of a quarter is public a median of 67.5, 37.5 and 7 days before the earnings release (Fig. 2).
2. **No detectable price reaction.** Excess returns per +1 unit of stress (n = 337 filings): before the filing -0.61% (se 0.46), at the filing +0.06% (0.18), in the following month -0.37% (0.52); earnings day -0.19% (0.29, n = 114). None is significant. The minimum detectable effect (80% power) is about 1.5% per unit of stress in the following month and about 0.5% at the filing (Fig. 3). Reviewer scratch (not in this repo): alternative signals, extreme-stress sorts, regimes, long-short portfolios and non-overlapping monthly returns were also null (about 57 tests, minimum Holm-adjusted p = 1.0).
3. **The signal co-moves with EPS surprises, largely through the common credit cycle.** The EPS surprise (% of price) is 0.29% lower per unit of stress (p = 0.003, 24 quarters, 114 events, 2018Q4-2024Q3); one sd of stress (1.54) is about 0.45% of price, roughly 52% of the mean absolute surprise (0.87%); the highest-stress tercile misses consensus in 44% of quarters vs 22-30%. Price scaling is the best of several scalings (percent-of-consensus surprise p = 0.15, beat dummy p = 0.09), so the Holm-adjusted p of 0.013 is within a four-test family defined after the fact. Fig. 4 and the robustness checks: with quarter fixed effects the estimate is similar in size (-0.23%) but no longer distinguishable from zero (p = 0.15), so we cannot rule out issuer-specific information; excluding 2020 it is -0.22% (p = 0.046); 2020 alone is -1.38% (p = 0.014); from 2022 on the price-scaled sample is thin. Percent-of-consensus surprise is fragile (near-zero EPS in Q2 2020). Analyst revisions after the filing are small: not significant pooled (p = 0.65), significant excluding 2020 (p = 0.03) and from 2022 on (p = 0.003). The 2025+ sample is six quarters, percent surprise only (p = 0.49).

## Conclusion (honest version)
The filings reach investors weeks ahead of earnings and contain credit metrics that which move with analyst earnings surprises over 2018-2024. We find no detectable market reaction around the filing, and no evidence that they predict surprises across issuers within a quarter (the estimate is not distinguishable from zero with quarter fixed effects). Lead over *reported* credit is untested. With five issuers and about 70 months each, modest underpricing cannot be ruled out.

## Limitations
Five issuers, 53-71 test months each, and one dominant episode (2020); the trusts cover only part of each issuer's book (Synchrony's two trusts hold $8-18B, median $12.7B); definitions differ by issuer; Synchrony combines two trusts with composition breaks (2018-09, 2023-05); roughly 80 specifications were examined across reviewers (scripts not in this repo), so everything beyond the price-scaled surprise is exploratory; CRSP ends Dec 2024; filing acceptance times are unknown; WRDS has no reported net charge-offs or provisions for these issuers, so we could not test whether the trust data lead *reported* credit metrics. **Next:** FFIEC call-report card charge-offs by issuing bank, bond/ABS spreads, EDGAR acceptance timestamps.

## Reproduce
See `README.md`. WRDS/CRSP/Compustat/IBES extracts are licensed and git-ignored; rerun `python -m commrisk market` and `ibes` with your own WRDS login.
