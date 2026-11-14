# Credit card trust 10-D filings as an early credit-risk signal

*NC State, Financial Risk Management in Commercial Banks. Every number below is produced by `notebooks/final.ipynb` (figures in `figures/`) or the committed result tables in `data/processed/results_*.csv`.*

## Question
Credit-card issuers securitize receivables into master trusts that file a monthly servicer report (SEC Form 10-D, Exhibit 99) with charge-offs, recoveries, delinquencies, payment rate and yield. The reports are public about 2-4 weeks after month end. Do they give an earlier read on issuer credit risk than earnings, and does the equity market price it?

## Data and method
- **Trusts:** Amex Credit Account Master Trust, Capital One Multi-asset Execution Trust (COMET), Discover Card Execution Note Trust, Synchrony (Master Note Trust + Card Issuance Trust, summed) and World Financial Network / Bread Financial. Dec 2015 - Sep 2026, 631 issuer-months (Discover ends Nov 2025 after the Capital One merger; WFN has no published statement Sep 2022 - May 2023).
- **Extraction:** one extractor per trust behind a common schema, each validated against the report's own identities (bucket sums, gross - recoveries = net, rates reproduced from amounts) and re-parsed 100% by an independent reviewer with its own parser; 126 tests.
- **Signal:** `stress` = mean of two expanding-window z-scores (past data only) of the 12-month change in net charge-off rate and 30+ day delinquency. Higher = worse credit. Levels are not comparable across issuers; only within-issuer changes are used.
- **Market data (WRDS):** CRSP daily returns (to Dec 2024), Compustat earnings dates, IBES consensus.
- **Tests:** issuer fixed effects, errors clustered by month (returns) or quarter (earnings).

## Findings
1. **Timing.** The report for the first, second and third month of a quarter is public a median of 67.5, 37.5 and 7 days before the earnings release (Fig. 2).
2. **No detectable price reaction.** Excess returns per +1 unit of stress (n = 337 filings): before the filing -0.61% (se 0.46), at the filing +0.06% (0.18), in the following month -0.37% (0.52); earnings day -0.19% (0.29, n = 114). None is significant; the tests can only detect effects of about 1.5% per unit of stress (80% power) (Fig. 3). Alternative signals, extreme-stress sorts, regimes, long-short portfolios and non-overlapping monthly returns were all null (independent reviewer, about 57 tests, minimum Holm-adjusted p = 1.0).
3. **The signal lines up with EPS surprises, but as a credit-cycle effect.** The EPS surprise (% of price) falls 0.29% per unit of stress (p = 0.003, 24 quarters, 114 events); one sd of stress is about 0.40% of price, roughly 47% of the mean absolute surprise; the highest-stress tercile misses consensus in 44% of quarters vs 22-30%. It is the only result that survives multiple-testing correction (Holm 0.009). However (Fig. 4): with quarter fixed effects it falls to -0.23% (p = 0.15); it is carried by 2020 (2020-only -1.38%, p = 0.014; excluding 2020 -0.22%, p = 0.046, wild-bootstrap p = 0.14); and it is absent from 2022 on. Percent-of-consensus surprise is fragile (near-zero EPS in Q2 2020), revisions after the filing are small and only significant excluding 2020, and the 2025+ sample is three quarters.

## Conclusion (honest version)
The filings reach investors weeks ahead of earnings and carry real credit information, which moves with analyst earnings surprises over 2018-2025. We find no reliable evidence that the market's reaction to them is detectable around the filing, nor that they predict surprises across issuers within a quarter or after 2020. With five issuers and about 70 months each, modest underpricing cannot be ruled out.

## Limitations
Five issuers and one dominant episode (2020); the trusts cover only part of each issuer's book (Synchrony's securitized pool is roughly $16B); definitions differ by issuer; Synchrony combines two trusts with composition breaks (2018-09, 2023-05); about 80 specifications were examined across reviewers, so everything beyond the price-scaled surprise is exploratory; CRSP ends Dec 2024; filing acceptance times are unknown; WRDS has no reported net charge-offs or provisions for these issuers, so we could not test whether the trust data lead *reported* credit metrics. **Next:** FFIEC call-report card charge-offs by issuing bank, bond/ABS spreads, EDGAR acceptance timestamps.

## Reproduce
See `README.md`. WRDS/CRSP/Compustat/IBES extracts are licensed and git-ignored; rerun `python -m commrisk market` and `ibes` with your own WRDS login.
