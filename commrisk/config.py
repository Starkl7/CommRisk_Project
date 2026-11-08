"""Project configuration. No secrets live in the repo: the SEC User-Agent comes from the environment."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

# Study window: filings on or after this date (chosen 2026-11-08; skips pre-2016 formats,
# keeps 2020 stress and 2022-23 normalization).
START_DATE = "2016-01-01"

MAX_REQUESTS_PER_SEC = 8  # SEC limit is 10/s; stay under it

# CIKs are resolved and filled in during step 2 (EDGAR company search), then verified.
TRUSTS = {
    "amex": "American Express Credit Account Master Trust",
    "comet": "Capital One Multi-asset Execution Trust",
    "discover": "Discover Card Execution Note Trust",
    "synchrony": "Synchrony Credit Card Master Note Trust",
    "wfn": "World Financial Network Credit Card Master Note Trust",
    "synchrony_sit": "Synchrony Card Issuance Trust",
}


# Verified CIKs only. Filled in by hand after `python -m commrisk resolve "<name>"`.
# Each was confirmed against the entity name in data.sec.gov/submissions on 2026-11-08.
# COMET files jointly with Capital One Master Trust (922869) and Capital One Funding LLC (1162387);
# its 10-Ds bundle several Exhibit 99 statements, so the extractor must pick COMET's own.
TRUST_CIKS: dict[str, str] = {
    "amex": "0001003509",      # AMERICAN EXPRESS CREDIT ACCOUNT MASTER TRUST
    "comet": "0001163321",     # CAPITAL ONE MULTI ASSET EXECUTION TRUST
    "discover": "0001407200",  # Discover Card Execution Note Trust
    "synchrony": "0001290098", # Synchrony Credit Card Master Note Trust (fka GE Capital Credit Card Master Note Trust)
    "wfn": "0001282663",       # WORLD FINANCIAL NETWORK CREDIT CARD MASTER NOTE TRUST
    # Successor to the Master Note Trust (which filed Form 15 in 2023-06). Both filed 10-Ds from
    # 2018-10 to 2023-05, so the panel must combine them per issuer without double counting.
    "synchrony_sit": "0001724789",  # Synchrony Card Issuance Trust
}


def user_agent() -> str:
    """SEC requires a User-Agent with name and contact email, e.g. 'Jane Doe jane@example.com'."""
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    match = re.search(r"\S+@(\S+\.\S+)", ua)
    if not match or match.group(1).lower().startswith("example."):
        raise RuntimeError(
            "Set SEC_USER_AGENT to your real name and email (not stored in the repo)."
        )
    return ua
