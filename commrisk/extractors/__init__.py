from . import amex, comet, discover, synchrony, wfn

# trust key -> extract_filing(client, filing_row) -> Row | None
EXTRACTORS = {
    "discover": discover.extract_filing,
    "comet": comet.extract_filing,
    "amex": amex.extract_filing,
    "wfn": wfn.extract_filing,
    "synchrony": synchrony.extract_filing,
    "synchrony_sit": synchrony.extract_filing,
}
