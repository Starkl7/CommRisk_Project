from . import discover

# trust key -> extract_filing(client, filing_row) -> Row | None
EXTRACTORS = {
    "discover": discover.extract_filing,
}
