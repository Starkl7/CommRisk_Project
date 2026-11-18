# AGENTS.md

Guidance for AI coding agents (and humans) working in this repo. `CLAUDE.md` imports this file.

## Project

NC State course project (Financial Risk Management in Commercial Banks), presentation Nov 18, 2026. Team: Dhrubojeet Haldar, Subham Khinchi, Paras Gupta.

Question: do monthly credit card securitization trust filings (SEC Form 10-D, Exhibit 99 servicer reports) give an earlier read on issuer credit risk than earnings, and does equity price it? Five issuers (Amex, Capital One, Discover, Synchrony, Bread/WFN), six trusts, 631 issuer-months, Dec 2015 to Sep 2026.

Read first: `WRITEUP.md` (results and caveats), `PROJECT_SUMMARY.md` (plan), `PRESENTATION_NOTES.md` (script, likely questions), `README.md` (pipeline commands).

## Setup and commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SEC_USER_AGENT="Your Name your@email"   # required for EDGAR; never commit
pytest                                          # 126 tests; run a single file: pytest tests/test_synchrony.py
python -m commrisk panel                        # rebuild data/processed/panel.csv from per-trust panels
python -m commrisk.analysis                     # event-window tests (needs WRDS extracts)
python -m commrisk.earnings_info                # EPS surprise / revision tests
```

Full pipeline order is in `README.md`. Stages read and write files, so each reruns alone.

## Architecture

- `commrisk/edgar.py` rate-limited, cached SEC client; `filings.py` discovers 10-D filings and Exhibit 99 URLs; `config.py` trust CIKs.
- `commrisk/extractors/`: one extractor per trust behind a common `Row` schema in `base.py`. Each issuer formats its report differently, so do not try to share parsing logic across trusts. Synchrony has two registrants (`synchrony`, `synchrony_sit`) sharing one parser.
- `commrisk/panel.py` combines trusts into one row per issuer-month with QA flags; `market.py` and `ibes.py` pull WRDS data; `analysis.py` and `earnings_info.py` are the signal study.
- `notebooks/final.ipynb` is the deliverable notebook; `figures/` its images; `deck/` the slide source and PPTX (`deck/build_pptx.py`).
- Tests use trimmed real filings in `tests/fixtures/`; expected values were read by hand from the raw reports.

Units: dollar amounts in dollars; `dq_*` as a fraction of receivables; charge-off rates annualized; payment rate monthly; yield annualized.

## Rules that matter

- **SEC access:** send a `User-Agent` with name and contact email via the `SEC_USER_AGENT` env var; stay at or under 10 requests/sec (the client uses 8). Never hardcode or commit an email in headers or files.
- **WRDS data is licensed:** `data/processed/market_*.csv` and `data/raw/*` are git-ignored; never commit them. WRDS credentials come from your own account (`WRDS_USERNAME` env var, `.pgpass`); never store them in the repo.
- **Validate every extractor:** check the report's own identities (e.g. delinquency buckets sum, charge-off arithmetic), add a fixture and a hand-read test, and have the output independently re-parsed before trusting it. Do not "fix" a mismatch by loosening tolerances without finding its cause (see `KNOWN_EVENTS` in `synchrony.py` for a real case).
- **No look-ahead:** the stress signal uses only past data (expanding window, shifted one month); events start at the first trading day on or after the filing's public date.
- **Wording:** say "co-moves with", not "predicts"; say "no detectable effect", not "not priced". Every number in the writeup, notebook, deck and post must trace to `data/processed/results_*.csv` or the notebook. If you change a result, update all of them.
- Keep commits small and tests passing.
