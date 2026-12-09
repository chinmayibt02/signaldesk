"""Source category comes from provenance, not from wording inside the document."""

from __future__ import annotations

from datetime import date
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel

SourceCategory = Literal[
    "exchange_filing",
    "company_ir",
    "government_rbi",
    "established_news",
    "other_news",
    "social",
    "unverified_third_party",
]

_ESTABLISHED = {
    "reuters.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "economictimes.indiatimes.com",
    "livemint.com",
    "business-standard.com",
    "thehindu.com",
}


class SourceRecord(BaseModel):
    source_id: str
    category: SourceCategory
    publisher: str
    publication_date: date | None
    provenance: str
    text: str
    synthetic: bool = False


def category_from_provenance(provenance: str) -> SourceCategory:
    host = urlparse(provenance).netloc.lower().removeprefix("www.")
    if host.endswith(("nseindia.com", "bseindia.com")):
        return "exchange_filing"
    if host.endswith("rbi.org.in"):
        return "government_rbi"
    if host.endswith(("twitter.com", "x.com", "facebook.com")):
        return "social"
    if any(host == name or host.endswith("." + name) for name in _ESTABLISHED):
        return "established_news"
    if host.endswith((".com", ".in", ".org")) and host:
        return "other_news"
    return "unverified_third_party"


def describe_source(record: SourceRecord) -> dict[str, str | None | bool]:
    """Keep the parts of reliability separate. There is no truth score."""
    return {
        "source_id": record.source_id,
        "category": record.category,
        "publisher": record.publisher,
        "publication_date": record.publication_date.isoformat() if record.publication_date else None,
        "provenance": record.provenance,
        "synthetic": record.synthetic,
    }
