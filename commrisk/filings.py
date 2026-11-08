"""Filing discovery: submissions JSON -> 10-D list -> Exhibit 99 documents."""
import io

import pandas as pd

from .edgar import EdgarClient

SUBMISSIONS = "https://data.sec.gov/submissions/{name}"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{name}"


def pad_cik(cik: int | str) -> str:
    return f"{int(cik):010d}"


def list_filings(client: EdgarClient, cik: int | str, refresh: bool = True) -> pd.DataFrame:
    """All filings for a CIK, including the older pages referenced under filings.files.

    Submissions JSON changes monthly, so it is re-fetched by default (cheap); index pages stay cached.
    """
    cik10 = pad_cik(cik)
    root = client.get_json(SUBMISSIONS.format(name=f"CIK{cik10}.json"), refresh)
    frames = [pd.DataFrame(root["filings"]["recent"])]
    for page in root["filings"].get("files", []):
        frames.append(pd.DataFrame(client.get_json(SUBMISSIONS.format(name=page["name"]), refresh)))
    df = pd.concat(frames, ignore_index=True)
    df["cik"] = cik10
    return df.drop_duplicates("accessionNumber").reset_index(drop=True)


def only_10d(filings: pd.DataFrame, form: str = "10-D") -> pd.DataFrame:
    """Exact form match. 10-D/A amendments are fetched separately with form="10-D/A"."""
    out = filings[filings["form"] == form].copy()
    out["filingDate"] = pd.to_datetime(out["filingDate"])
    return out.sort_values("filingDate").reset_index(drop=True)


def exhibit99_files(client: EdgarClient, cik: int | str, accession: str) -> list[str]:
    """Names of Exhibit 99 documents, from the Type column of the filing's index page.

    File names are unreliable (e.g. 'exhibit9912002-ccseptember.htm'), so we use the declared type.
    """
    acc = accession.replace("-", "")
    url = ARCHIVE.format(cik=int(cik), acc=acc, name=f"{accession}-index.html")
    tables = pd.read_html(io.StringIO(client.get_text(url)))
    for t in tables:
        if {"Document", "Type"} <= set(t.columns):
            docs = t[t["Type"].astype(str).str.upper().str.startswith("EX-99")]
            return [str(d).split()[0] for d in docs["Document"]]
    raise ValueError(f"No document table found on index page: {url}")


def exhibit99_urls(client: EdgarClient, cik: int | str, accession: str) -> list[str]:
    acc = accession.replace("-", "")
    return [ARCHIVE.format(cik=int(cik), acc=acc, name=n) for n in exhibit99_files(client, cik, accession)]


def primary_doc_url(cik: int | str, accession: str, primary_document: str) -> str:
    """The 10-D body itself; some filings (e.g. WFN 2022-23) embed the servicer report here."""
    return ARCHIVE.format(cik=int(cik), acc=accession.replace("-", ""), name=primary_document)
