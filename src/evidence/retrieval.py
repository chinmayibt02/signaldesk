"""Keyword retrieval over the evidence ledger using BM25."""

from __future__ import annotations

import re
from datetime import date

from rank_bm25 import BM25Plus

from src.evidence.ledger import EvidenceLedger
from src.evidence.models import EvidenceRecord

_TOKEN = re.compile(r"[a-z0-9]+")


class EvidenceRetriever:
    def __init__(self, ledger: EvidenceLedger) -> None:
        self.ledger = ledger

    def search(
        self,
        query: str,
        *,
        company_id: str | None = None,
        source_types: list[str] | None = None,
        published_from: date | None = None,
        published_to: date | None = None,
        limit: int = 8,
    ) -> list[tuple[EvidenceRecord, float]]:
        candidates = self._filter(company_id, source_types, published_from, published_to)
        tokenized = [_tokenize(item.text) for item in candidates]
        usable = [(item, tokens) for item, tokens in zip(candidates, tokenized, strict=True) if tokens]
        query_tokens = _tokenize(query)
        if not usable or not query_tokens:
            return []
        # BM25+ keeps a positive idf when a term appears in every candidate.
        # BM25Okapi's epsilon floor becomes negative in that case and hides matches.
        model = BM25Plus([tokens for _, tokens in usable])
        scores = model.get_scores(query_tokens)
        ranked = sorted(
            ((item, float(score)) for (item, _), score in zip(usable, scores, strict=True) if score > 0),
            key=lambda pair: (-pair[1], pair[0].evidence_id),
        )
        return ranked[:limit]

    def _filter(
        self,
        company_id: str | None,
        source_types: list[str] | None,
        published_from: date | None,
        published_to: date | None,
    ) -> list[EvidenceRecord]:
        if company_id:
            rows = self.ledger.find_by_company(company_id)
        else:
            rows = self.ledger.list_all()
        if source_types is not None:
            allowed = set(source_types)
            rows = [row for row in rows if row.source_type in allowed]
        if published_from is not None or published_to is not None:
            kept: list[EvidenceRecord] = []
            for row in rows:
                if row.publication_date is None:
                    continue
                if published_from is not None and row.publication_date < published_from:
                    continue
                if published_to is not None and row.publication_date > published_to:
                    continue
                kept.append(row)
            rows = kept
        return rows


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())
