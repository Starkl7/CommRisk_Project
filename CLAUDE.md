# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

The repo contains only [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) (the project plan). There is no code, build system, test suite, or git history yet. Update this file with real commands and architecture once they exist.

## Project

NC State course project (Financial Risk Management in Commercial Banks), presentation Nov 18, 2026. Question: do monthly credit card securitization trust filings (SEC Form 10-D, Exhibit 99 servicer reports) give an earlier read on issuer credit risk than reported earnings, and does equity price it? Frame it as a signal study (data to price), not just credit monitoring.

Planned deliverables: one notebook, a short writeup, 8-10 slides, a clean GitHub repo.

## Planned data pipeline (EDGAR)

1. Look up each trust's CIK (Amex Credit Account Master Trust, Capital One Multi-asset Execution Trust, Discover Card Execution Note Trust, Synchrony Credit Card Master Note Trust, World Financial Network / Bread Financial).
2. Pull `https://data.sec.gov/submissions/CIK##########.json` (CIK zero-padded to 10 digits); filter to form 10-D.
3. Fetch each filing index at `https://www.sec.gov/Archives/edgar/data/{CIK}/{accession-no-dashes}/` and grab Exhibit 99.
4. Extract tables with `pandas.read_html` (HTML) or regex (text).
5. Output one row per trust per month: gross charge-offs, recoveries, 30/60/90+ day delinquencies, principal payment rate, portfolio yield. Scale is roughly 500 documents.

Architecture implication: each issuer formats its servicer report differently, so expect one extractor per trust behind a common output schema. This is the main cost of the project.

## SEC access rules

- Send a `User-Agent` with a name and contact email; stay at or under 10 requests/sec.
- Do not put the user's personal email in request headers without the user deciding on it first.

## Fallback option

If the 10-D work stalls: "Was SVB's risk priced in?", about 50 regional banks, FDIC Call Report metrics, March 2023 event study with a quintile sort.
