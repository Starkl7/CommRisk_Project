# CommRisk: Credit Card Trust 10-D Filings as an Early Credit Risk Signal

Team: Dhrubojeet Haldar, Subham Khinchi, Paras Gupta · NC State, Financial Risk Management in Commercial Banks

See [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) for the research question and plan.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SEC_USER_AGENT="Your Name your@email"   # required for EDGAR; never commit this
```

**Submission note:** the zip omits the licensed WRDS extracts (`data/processed/market_*.csv`: CRSP returns, Compustat earnings dates, IBES consensus) and the 649 MB EDGAR cache (`data/raw/`). The SEC-derived panels, result tables, figures and the executed notebook are included; rerunning the market and earnings stages needs your own WRDS login.

WRDS access (equity data) uses your own WRDS credentials via the `wrds` library; they are not stored here.

## Pipeline

```bash
python -m commrisk resolve "<name>"      # look up and verify a trust CIK
python -m commrisk discover              # list 10-D filings and Exhibit 99 URLs -> data/processed/filings_10d.csv
python -m commrisk download              # cache every Exhibit 99 (<= 8 requests/s)
for t in discover comet amex wfn synchrony synchrony_sit; do python -m commrisk extract $t; done
python -m commrisk panel                 # combine trusts -> data/processed/panel.csv (QA printed)
WRDS_USERNAME=<you> python -m commrisk market   # CRSP daily returns + Compustat earnings dates (git-ignored)
WRDS_USERNAME=<you> python -m commrisk ibes     # IBES consensus (git-ignored)
python -m commrisk.analysis              # event-window tests
python -m commrisk.earnings_info         # EPS surprise / revision tests
pytest                                   # 126 tests
```

Then run `notebooks/final.ipynb`. Results: see [WRITEUP.md](WRITEUP.md) and `figures/`.

## Layout

- `commrisk/extractors/` one extractor per trust behind a common schema (`base.py`); `panel.py` combines them; `analysis.py`, `earnings_info.py` the signal study.
- `data/processed/` SEC-derived panels (tracked), regression result tables (tracked), WRDS extracts (git-ignored, licensed).
- Each extractor was validated against the report's own identities and then re-parsed in full by a separate AI reviewer with its own parser (Discover, COMET, Amex, WFN and both Synchrony trusts); see the commit history.
