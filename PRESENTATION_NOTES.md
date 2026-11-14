# Presentation notes (Nov 18, ~10 slides, ~10 minutes)

Numbers match `WRITEUP.md` and `notebooks/final.ipynb`. Say "co-moves with", not "predicts"; say "no detectable effect", not "not priced".

| # | Slide | Time | Say |
|---|-------|------|-----|
| 1 | Cover | 0:20 | Card issuers publish loan performance every month inside their securitization trusts. Does that give an early read on credit, and does the stock price it? |
| 2 | Question | 0:45 | Form 10-D Exhibit 99: charge-offs, delinquencies, payment rate, yield. Public about two weeks after month end; earnings about three weeks after quarter end. |
| 3 | Data | 1:00 | 631 issuer-months, six trusts, five issuers. Each issuer formats its report differently, so one extractor per format behind a common schema; each tested against the report's own arithmetic and re-parsed by a separate AI reviewer. Two caveats: Discover Dec 2020 was image-only (transcribed by hand); WFN published nothing Sep 2022 - May 2023. |
| 4 | Signal | 0:45 | Charge-offs and delinquencies move together and with the cycle (2020 dip, 2022-23 normalization). Levels are not comparable across issuers, so every test uses within-issuer changes. |
| 5 | Timing | 1:00 | The robust finding: first, second and quarter-end month reports are public a median 67.5, 37.5 and 7 days before earnings. |
| 6 | Prices | 1:30 | Stress = 12-month change in net charge-offs and 30+ day delinquency, z-scored with past data only. No significant excess return before, at, or after the filing, or on earnings day. Minimum detectable effect about 1.5% per unit next month, 0.5% at filing, so modest underpricing cannot be ruled out. |
| 7 | Earnings | 1:30 | EPS surprise (% of price) is 0.29% lower per unit of stress (p = 0.003, 114 events); top stress tercile misses 44% of quarters vs 22-30%. Right panel: stress and surprises share the 2020 swing. |
| 8 | What holds up | 1:15 | Strongest result, but: Holm p 0.013 is within a four-test family chosen after the fact; best of several scalings; with quarter fixed effects -0.23% (p = 0.15), excluding 2020 -0.22% (p = 0.046). Cannot separate issuer information from the common cycle. Reported credit untested (no WRDS data). |
| 9 | Limits | 0:45 | Five issuers, 53-71 test months, one dominant episode; trusts cover part of each book; CRSP ends Dec 2024. Next: FFIEC call-report charge-offs, bond/ABS spreads, EDGAR acceptance timestamps. |
| 10 | Takeaway | 0:30 | Early data that moves with credit and earnings surprises; no detectable mispricing at this sample size. |

## Likely questions

1. **Why not test whether it leads reported charge-offs?** WRDS has no reported NCOs or provisions for these issuers; FFIEC call reports are the next step.
2. **Is the EPS result just 2020?** Excluding 2020: -0.22% (p = 0.046), similar size. With quarter fixed effects: -0.23% (p = 0.15), inconclusive. 2020 alone is -1.38%.
3. **Was the p-value picked after the fact?** Price scaling is the best of several scalings (percent surprise p = 0.15, beat dummy p = 0.09). I report all of them; the Holm 0.013 is within a family defined afterwards.
4. **Why price-scaled surprise?** Percent-of-consensus is distorted by near-zero EPS (Q2 2020).
5. **Power?** About 1.5% per unit next month; 0.5% at the filing. Five issuers, 53-71 months.
6. **Look-ahead?** Signal z-scores use an expanding window shifted by one month; windows start at the first trading day on or after the public date; filing acceptance times are unknown, so the event window is [0, +1].
7. **Are the trusts representative?** A slice of each book (Synchrony's two trusts hold $8-18B). Coverage not quantified here.
8. **Who verified the parsers?** Separate AI reviewer agents, each with its own parser, compared every row for each trust (186 Synchrony rows, 100% of the rest).
9. **Is it tradable?** Not tested; no costs, no out-of-sample.
10. **Why Synchrony summed across two trusts?** Both filed 2018-2023; they appear to hold separate pools (inference, not stated in filings); rates weighted by beginning principal receivables.
