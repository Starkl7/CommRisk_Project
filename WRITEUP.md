# Credit card trust 10-D filings as an early credit-risk signal

*Dhrubojeet Haldar, Subham Khinchi, Paras Gupta · NC State, Financial Risk Management in Commercial Banks. Numbers come from the saved outputs of `notebooks/final.ipynb` (figures in `figures/`) and the result tables `data/processed/results_*.csv`.*

## Background and question
Large card issuers fund part of their receivables by selling them into securitization trusts (for example the Capital One Multi-asset Execution Trust). Each month the servicer, which is the issuing bank, files a Form 10-D with the SEC. Exhibit 99 of that filing is a servicer report with the trust's gross charge-offs, recoveries, 30/60/90+ day delinquencies, principal payment rate and portfolio yield. The trust holds a large pool of the bank's own card loans, so these figures should track the bank's card credit quality. The reports are public about two weeks after month end (median lag 15 days, maximum 27), while the bank's credit results reach equity investors in quarterly earnings roughly three weeks after quarter end.

That timing gap gives two questions. Do the filings give an earlier read on issuer credit risk than earnings? And does the equity market already price what they show? We frame this as a signal study, from filing data to equity price, rather than as credit monitoring alone.

## Data
- **Trusts:** Amex Credit Account Master Trust, Capital One Multi-asset Execution Trust (COMET), Discover Card Execution Note Trust, Synchrony (Master Note Trust and Card Issuance Trust, summed) and World Financial Network / Bread Financial. Five issuers, six trusts, 631 issuer-months from Dec 2015 to Sep 2026. Discover's filings end Nov 2025, and WFN published no statement from Sep 2022 to May 2023.
- **Extraction:** the reports are free-form HTML or text and every issuer formats them differently, so there is one extractor per trust behind a common schema (`commrisk/extractors/`). Each extractor is checked against the report's own identities (delinquency buckets sum to the total, gross minus recoveries equals net, rates reproduce from the dollar amounts), has hand-read test cases, and was also re-parsed with a second implementation (not included) and compared row by row. Discover Dec 2020 was filed as images and was transcribed from the image files. We used an AI assistant (Claude) to write and cross-check the parsers; 126 tests pass.
- **Units:** dollar amounts in dollars; delinquencies as a fraction of receivables; charge-off rates annualized; payment rate monthly; yield annualized. Levels are not comparable across issuers (definitions and private-label portfolios differ), so every test uses within-issuer changes.
- **Market data (WRDS):** CRSP daily returns and the CRSP value-weighted index (data end Dec 2024), Compustat earnings announcement dates, and IBES analyst consensus. These are licensed and not included in the submission.

## Model
**Signal.** For each issuer and month, `stress` is the mean of two expanding-window z-scores: the 12-month change in the net charge-off rate and the 12-month change in the 30+ day delinquency rate. Each z-score uses only data available before that month (an expanding window shifted by one month, at least 24 observations), so there is no look-ahead. Higher stress means worse credit. The sample standard deviation of stress is 1.54.

**Price tests.** Event time is the first trading day on or after the filing's public date (day 0). Excess return is log(1 + stock return) minus log(1 + CRSP value-weighted return), cumulated over three windows: before [-21, -1], at the filing [0, +1] and after [+2, +21]. We also test the earnings-announcement day. Each window return is regressed on stress with issuer fixed effects and standard errors clustered by calendar month: `excess_return(i,t) = a_i + b * stress(i,t) + e`. If the market priced the signal, b would be negative (higher stress, lower return) in the window where the information arrives.

**Earnings tests.** An event is an issuer-quarter. The signal is the stress from the quarter-end report (and, separately, the first-month report). The EPS surprise is the actual EPS minus the last IBES consensus mean before the announcement, scaled either by the absolute consensus (percent surprise) or by the stock price (price-scaled surprise, available through Dec 2024). The analyst revision is the change in the consensus mean from the last snapshot before the filing to the last snapshot within 35 days after it and before the announcement, scaled by the base consensus. Each outcome is regressed on stress with issuer fixed effects and standard errors clustered by fiscal quarter, since issuers announce around the same dates. We also report permutation p-values (stress shuffled across quarters within issuer), specifications with quarter fixed effects, and a Holm adjustment over a four-test family (price-scaled surprise, beat dummy, revision on all reports, revision on first-month reports). That family was defined after seeing the results.

## Results
1. **Timing.** The first, second and third month reports of a quarter are public a median of 67.5, 37.5 and 7 days before the earnings release (Fig. 2). The quarter-end report lands 0-23 days before earnings.
2. **No detectable price reaction (Fig. 3).** Excess return per +1 unit of stress, n = 337 filings:

   | Window | Estimate | Std. error |
   |---|---|---|
   | Before the filing [-21, -1] | -0.61% | 0.46 |
   | At the filing [0, +1] | +0.06% | 0.18 |
   | After the filing [+2, +21] | -0.37% | 0.52 |
   | Earnings day (n = 114) | -0.19% | 0.29 |

   None is significant. The minimum detectable effect (80% power) is about 1.5% per unit of stress in the after-filing window and about 0.5% at the filing. Windows of consecutive filings overlap, so the month-clustered standard errors, and hence these minimum detectable effects, are probably somewhat too small.
3. **The signal co-moves with EPS surprises (Fig. 4).** The price-scaled EPS surprise is 0.29% of price lower per unit of stress (p = 0.003; 114 events, 24 quarters, 2018Q4-2024Q3). One standard deviation of stress is about 0.45% of price, roughly 52% of the mean absolute surprise (0.87%). Among 143 issuer-quarters with a percent surprise, the highest within-issuer stress tercile misses or only meets consensus in 44% of quarters, against 22-30% for the others (descriptive; the sample is broader than the 114 price-scaled events).
4. **That result is fragile.**
   - Price scaling is the best of several scalings (percent-of-consensus p = 0.15, beat dummy p = 0.09). The Holm-adjusted p of 0.013 covers only the post-hoc four-test family, which does not include the percent-of-consensus specification.
   - With quarter fixed effects the estimate is -0.23% (p = 0.15), similar in size but not distinguishable from zero, so we cannot separate issuer-specific information from the common credit cycle.
   - Excluding 2020 it is -0.22% (p = 0.046). 2020 alone is -1.38% (p = 0.014), but that rests on four quarters, so its p-value is not reliable.
   - Percent-of-consensus surprise is distorted by near-zero EPS in Q2 2020.
5. **Analyst revisions.** Revisions after the filing are small and not significant pooled (p = 0.65). They are significant excluding 2020 (p = 0.03) and from 2022 on (p = 0.003), but these are uncorrected, post-hoc subsamples outside the Holm family.
6. **Newest quarters.** The six quarters from 2025 on (percent surprise only) give +10.8 percentage points of consensus per unit of stress (p = 0.49), the opposite sign from the pooled estimate (-6.5 points, p = 0.15) and too few quarters to conclude anything.
7. **Other specifications.** We examined roughly 80 other specifications (alternative signals, extreme-stress sorts, regimes, long-short portfolios, non-overlapping returns). They are not reported or included here, so all results beyond the headline test should be read as exploratory.

## Conclusion
The filings are public weeks before earnings, and their credit metrics co-move with analyst EPS surprises over 2018-2024. We find no detectable market reaction around the filing. The surprise relationship is not distinguishable from zero once common quarter shocks are removed, so we cannot show that the filings carry issuer-specific information beyond the common cycle. With five issuers and 53-71 test months each, modest underpricing cannot be ruled out.

## Limitations
- Five issuers, 53-71 test months each, and one dominant episode (2020).
- The trusts cover only part of each issuer's book (Synchrony's two trusts hold $8-18B, median $12.7B), and definitions differ by issuer. Synchrony combines two trusts with composition breaks (2018-09, 2023-05); that they hold separate pools is our inference, not stated in the filings.
- The post-hoc Holm family, the choice of price scaling, and the subsample results make everything beyond the headline test exploratory.
- WRDS has no reported net charge-offs or provisions for these issuers, so whether the trust data lead reported credit metrics is untested. Issuers may also publish monthly credit statistics elsewhere; we did not check, and if they do the filings' information advantage is smaller.
- CRSP ends Dec 2024, so price tests use filings through Nov 2024. Filing acceptance times are unknown, so the filing event window is [0, +1].
- Next steps: FFIEC call-report card charge-offs by issuing bank, bond and ABS spreads, and EDGAR acceptance timestamps.

## Reproduce
See `README.md`. Only `pytest` and `python -m commrisk panel` run offline from the submission zip. Rebuilding the filings and extracts needs SEC network access, and the market, IBES, analysis and notebook stages need your own WRDS login (the WRDS extracts and the 649 MB EDGAR cache are not included). The notebook's saved outputs come from the full run.
