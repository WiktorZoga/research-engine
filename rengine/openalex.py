"""Public citation metadata. Adapted from math-research a841f77 scripts/lit."""
import json
import re
from urllib.parse import urlencode

from .literature import ARXIV_ID, Unavailable, fetch

HOST = "api.openalex.org"
WORK = re.compile(r"W[1-9][0-9]{0,20}")
DOI = re.compile(r"10\.[0-9]{4,9}/[a-zA-Z0-9._;()/:+<>-]{1,190}")
METADATA = "id,doi,display_name,publication_year"


def work_id(value):
    identifier = value.removeprefix("https://openalex.org/")
    return identifier if WORK.fullmatch(identifier) else None


def request(path, stop, **params):
    return json.loads(fetch(HOST, f"{path}?{urlencode(params)}", 128_000, stop))


def public_work(identifier, stop):
    if work := work_id(identifier):
        return request(f"/works/{work}", stop, select=f"{METADATA},referenced_works,related_works")
    doi = identifier.removeprefix("https://doi.org/").removeprefix("doi:")
    arxiv = identifier.removeprefix("arXiv:").removeprefix("arxiv:")
    if ARXIV_ID.fullmatch(arxiv):
        doi = f"10.48550/arXiv.{re.sub(r'v[0-9]+$', '', arxiv)}"
    if not DOI.fullmatch(doi):
        raise ValueError("Expected an OpenAlex ID, DOI or arXiv ID")
    reply = request("/works", stop, filter=f"doi:https://doi.org/{doi}", per_page=1,
                    select=f"{METADATA},referenced_works,related_works")
    if not reply["results"]:
        raise Unavailable("OpenAlex has no record for this identifier")
    return reply["results"][0]


def summary(row):
    identifier = work_id(row["id"])
    if not identifier:
        raise ValueError("Invalid OpenAlex work identifier")
    doi = (row.get("doi") or "").removeprefix("https://doi.org/")
    return {"id": identifier, "url": f"https://openalex.org/{identifier}",
            "title": (row.get("display_name") or "")[:500], "year": row.get("publication_year"),
            **({"doi": doi} if DOI.fullmatch(doi) else {})}


def citations(identifier, relation, stop):
    """Return one bounded page of leads from a fixed public identifier."""
    root = public_work(identifier, stop)
    source = summary(root)
    if relation == "citing":
        filters = f"cites:{source['id']}"
    else:
        key = {"references": "referenced_works", "related": "related_works"}[relation]
        ids = [identifier for value in root.get(key, [])[:8] if (identifier := work_id(value))]
        if not ids:
            return {"work": source, "relation": relation, "citations": []}
        filters = f"openalex_id:{'|'.join(ids)}"
    rows = request("/works", stop, filter=filters, sort="publication_date:desc",
                   per_page=8, select=METADATA)["results"]
    return {"work": source, "relation": relation, "citations": [summary(row) for row in rows[:8]]}
