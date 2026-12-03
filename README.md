# Credit Card Trust 10-D Filings as an Early Credit Risk Signal

Team: Dhrubojeet Haldar, Subham Khinchi, Paras Gupta · NC State, Financial Risk Management in Commercial Banks

[WRITEUP.md](WRITEUP.md) has the background, data, model and results. [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) is the initial plan.

## Setup

Tested on Python 3.13 (pandas segfaults on 3.15, so `pyproject.toml` caps `requires-python` below 3.15).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SEC_USER_AGENT="Your Name your@email"   # required for EDGAR; never commit this
```

WRDS access (equity data) uses your own WRDS credentials via the `wrds` library (`WRDS_USERNAME` env var); they are never stored in the repo.

## Pipeline

**What runs from the submission zip.** The zip omits the licensed WRDS extracts (`data/processed/market_*.csv`: CRSP returns, Compustat earnings dates, IBES consensus) and the 649 MB EDGAR cache (`data/raw/`). Only `pytest` and `python -m commrisk panel` run offline from the zip. `resolve`, `discover`, `download` and `extract` need SEC network access (and re-download the cache). `market`, `ibes`, `commrisk.analysis`, `commrisk.earnings_info` and cells 5-11 of the notebook need your own WRDS login. The shipped result tables, figures and notebook outputs come from the full run.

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
- Each extractor is checked against the report's own identities (bucket sums, gross - recoveries = net) and has hand-read tests; a second, independently written parser re-checked every row.
- `deck/` slide source and the PPTX; `notebooks/final.ipynb` is the main deliverable notebook.
