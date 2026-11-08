# Credit Card Master Trust 10-D Filings as an Early Credit Risk Signal

**Course:** Financial Risk Management in Commercial Banks (NC State, Dr. Wei Chen)
**Team:** Dhrubojeet Haldar, Subham Khinchi, Paras Gupta
**Presentation:** Nov 18, 2026 (70% of grade, group project option)

## Question
Do monthly credit card securitization trust data (SEC Form 10-D) give an earlier read on issuer credit risk than reported earnings, and does equity price it?

## Data
- Source: SEC EDGAR, monthly 10-D filings, Exhibit 99 servicer reports.
- Fields: gross charge-offs, recoveries, 30/60/90+ day delinquencies, principal payment rate, portfolio yield.
- Trusts (about 4-6 issuers):
  - American Express Credit Account Master Trust
  - Capital One Multi-asset Execution Trust (COMET)
  - Discover Card Execution Note Trust
  - Synchrony Credit Card Master Note Trust
  - World Financial Network Credit Card Master Note Trust (Bread Financial)
- Scale: roughly 500 documents (trusts x ~10 years x 12 months).

## EDGAR workflow
1. Look up each trust's CIK (EDGAR company search).
2. Pull filing list: `https://data.sec.gov/submissions/CIK##########.json` (CIK zero-padded to 10 digits), filter to form 10-D.
3. Fetch each filing index (`https://www.sec.gov/Archives/edgar/data/{CIK}/{accession-no-dashes}/`) and grab Exhibit 99.
4. Extract tables with `pandas.read_html` (HTML) or regex (text).
5. Output one row per trust per month.

SEC rules: send a `User-Agent` with name and contact email, max 10 requests/sec. Do not use a personal email in headers without deciding on it first.

## Main cost
Each issuer formats its servicer report differently, so expect one extractor per trust.

## Analysis ideas
- Time series of delinquency roll rates and net charge-offs by issuer.
- Lead/lag test: trust metrics vs issuer equity returns and earnings-reported credit metrics.
- Peer comparison across issuers during stress windows.
- Frame as a signal study (data to price), not just credit monitoring.

## Why this one
- Fits the course (credit risk, CECL/ECL, early warning).
- Differentiated and credible given prior card scorecard monitoring work at Wells Fargo.
- Reads as alternative-data signal research for QT/QR recruiting.

## Fallback (lighter) option
"Was SVB's risk priced in?": ~50 regional banks, FDIC Call Report metrics (unrealized securities losses/equity, uninsured deposit share, deposit beta), March 2023 event study, quintile sort. About 15-20 hours total, thin stats (one stress event).

## Deliverables
- One notebook, short writeup, 8-10 slides.
- Clean GitHub repo, LinkedIn post led by a headline number.

## Source
Claude chat "Financial risk management group project ideas" (Oct 8, 2026): https://claude.ai/chat/f8c1d99c-97b9-48ee-8702-2b7011eb43f3
