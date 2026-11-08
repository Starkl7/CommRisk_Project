# CommRisk: Credit Card Trust 10-D Filings as an Early Credit Risk Signal

See [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) for the research question and plan.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export SEC_USER_AGENT="Your Name your@email"   # required for EDGAR; never commit this
```

WRDS access (equity data) uses your own WRDS credentials via the `wrds` library; they are not stored here.
