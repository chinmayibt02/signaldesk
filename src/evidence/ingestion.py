"""Ingest PDF, text, HTML, and RSS into the evidence ledger.

A failed extraction is stored as a failed document. It does not become evidence.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import date, datetime, timezone
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup

from src.evidence.chunking import chunk_pages, content_hash, normalize_text
from src.evidence.classification import classify_document
from src.evidence.ledger import EvidenceLedger, new_id
from src.evidence.models import DocumentRecord, EvidenceRecord, IngestResult, PageText
from src.llm.client import GroqLLMClient

logger = logging.getLogger("signal_desk.evidence")


class ExtractionError(Exception):
    pass


class DocumentIngestor:
    def __init__(
        self,
        ledger: EvidenceLedger,
        data_dir: Path,
        *,
        client: GroqLLMClient | None = None,
        universe: list[str] | None = None,
    ) -> None:
        self.ledger = ledger
        self.data_dir = data_dir
        self.client = client
        self.universe = universe or []

    def ingest_file(
        self,
        path: Path,
        *,
        company_id: str,
        source_url: str | None = None,
        publication_date: date | None = None,
        title: str | None = None,
    ) -> IngestResult:
        suffix = path.suffix.lower()
        retrieved_at = datetime.now(timezone.utc)
        saved = self._save_original(path, suffix or ".bin")
        try:
            if suffix == ".pdf":
                pages, extracted_title = _read_pdf(path)
                source_kind = "pdf"
            elif suffix == ".txt":
                pages, extracted_title = _read_text(path)
                source_kind = "txt"
            elif suffix in {".html", ".htm"}:
                pages, extracted_title = _read_html(path.read_text(encoding="utf-8"))
                source_kind = "html"
            else:
                raise ExtractionError(f"unsupported_format:{suffix or 'none'}")
        except ExtractionError as exc:
            return self._fail(company_id, saved, suffix.lstrip(".") or "file", retrieved_at, source_url, publication_date, str(exc))
        return self._store_pages(
            pages,
            company_id=company_id,
            title=title or extracted_title,
            source_kind=source_kind,
            source_url=source_url,
            publication_date=publication_date,
            retrieved_at=retrieved_at,
            file_path=saved,
        )

    def ingest_html(
        self,
        html: str,
        *,
        company_id: str,
        source_url: str | None = None,
        publication_date: date | None = None,
        title: str | None = None,
        source_kind: str = "html",
    ) -> IngestResult:
        retrieved_at = datetime.now(timezone.utc)
        saved = self._save_bytes(html.encode("utf-8"), ".html")
        try:
            pages, extracted_title = _read_html(html)
        except ExtractionError as exc:
            return self._fail(company_id, saved, "html", retrieved_at, source_url, publication_date, str(exc))
        return self._store_pages(
            pages,
            company_id=company_id,
            title=title or extracted_title,
            source_kind=source_kind,
            source_url=source_url,
            publication_date=publication_date,
            retrieved_at=retrieved_at,
            file_path=saved,
        )

    def ingest_rss(
        self,
        source: str,
        *,
        company_id: str | None = None,
        source_url: str | None = None,
    ) -> list[IngestResult]:
        parsed = feedparser.parse(source)
        if not parsed.entries:
            reason = "rss_has_no_entries"
            if getattr(parsed, "bozo", False):
                reason = f"rss_parse_failed:{type(getattr(parsed, 'bozo_exception', Exception())).__name__}"
            return [
                IngestResult(status="failed", error=reason),
            ]
        results: list[IngestResult] = []
        for entry in parsed.entries:
            body_html = ""
            if getattr(entry, "content", None):
                body_html = entry.content[0].get("value", "")
            elif getattr(entry, "summary", None):
                body_html = entry.summary
            title = getattr(entry, "title", None)
            link = getattr(entry, "link", None) or source_url
            published = _entry_date(entry)
            text = BeautifulSoup(body_html or "", "lxml").get_text("\n", strip=True)
            resolved_company = company_id or detect_company(f"{title or ''}\n{text}", self.universe)
            if not resolved_company:
                results.append(IngestResult(status="failed", error="company_unresolved"))
                continue
            results.append(
                self.ingest_html(
                    f"<html><head><title>{title or 'untitled'}</title></head><body><p>{text}</p></body></html>",
                    company_id=resolved_company,
                    source_url=link,
                    publication_date=published,
                    title=title,
                    source_kind="rss",
                )
            )
        return results

    def ingest_rss_url(self, url: str, *, company_id: str | None = None) -> list[IngestResult]:
        try:
            response = requests.get(url, timeout=20, headers={"User-Agent": "SignalDesk/0.1"})
        except requests.RequestException as exc:
            return [IngestResult(status="failed", error=f"rss_fetch_failed:{type(exc).__name__}")]
        if response.status_code != 200:
            return [IngestResult(status="failed", error=f"rss_http_{response.status_code}")]
        return self.ingest_rss(response.text, company_id=company_id, source_url=url)

    def _store_pages(
        self,
        pages: list[PageText],
        *,
        company_id: str,
        title: str | None,
        source_kind: str,
        source_url: str | None,
        publication_date: date | None,
        retrieved_at: datetime,
        file_path: Path,
    ) -> IngestResult:
        full_text = "\n".join(page.text for page in pages).strip()
        if not full_text:
            return self._fail(company_id, file_path, source_kind, retrieved_at, source_url, publication_date, "empty_text")
        document_hash = hashlib.sha256(normalize_text(full_text).casefold().encode()).hexdigest()
        existing = self.ledger.find_document_by_hash(company_id, document_hash)
        if existing is not None:
            return IngestResult(
                status="ok",
                document_id=existing.document_id,
                evidence_ids=[item.evidence_id for item in self.ledger.find_by_document(existing.document_id)],
                document_type=existing.document_type,
                duplicate=True,
            )
        classification = classify_document(title=title, text=full_text, source_kind=source_kind, client=self.client)
        document_id = new_id()
        detected = detect_company(full_text, self.universe)
        self.ledger.add_document(
            DocumentRecord(
                document_id=document_id,
                company_id=company_id,
                title=title,
                document_type=classification.document_type,
                source_kind=source_kind,
                publication_date=publication_date,
                retrieved_at=retrieved_at,
                source_url=source_url,
                file_path=str(file_path),
                classification_method=classification.method,
                classification_reason=classification.reason,
                extraction_status="ok",
            ),
            document_hash,
        )
        evidence_ids: list[str] = []
        for chunk in chunk_pages(pages):
            metadata = {
                "classification_method": classification.method,
                "source_kind": source_kind,
                "chunk_index": str(chunk.chunk_index),
                "document_hash": document_hash,
            }
            if detected and detected != company_id:
                metadata["detected_company_id"] = detected
            instrument_id = self.ledger.instrument_id(company_id)
            if instrument_id:
                metadata["instrument_id"] = instrument_id
            evidence_id, _duplicate = self.ledger.add_evidence(
                EvidenceRecord(
                    evidence_id=new_id(),
                    company_id=company_id,
                    document_id=document_id,
                    source_type=classification.document_type,
                    source_title=title,
                    source_url=source_url,
                    publication_date=publication_date,
                    retrieved_at=retrieved_at,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    text=chunk.text,
                    content_hash=content_hash(company_id, chunk.text),
                    reliability_metadata=metadata,
                )
            )
            evidence_ids.append(evidence_id)
        logger.info(
            "document_ingested document_id=%s company_id=%s type=%s chunks=%s",
            document_id,
            company_id,
            classification.document_type,
            len(evidence_ids),
        )
        return IngestResult(
            status="ok",
            document_id=document_id,
            evidence_ids=evidence_ids,
            document_type=classification.document_type,
        )

    def _fail(
        self,
        company_id: str,
        file_path: Path,
        source_kind: str,
        retrieved_at: datetime,
        source_url: str | None,
        publication_date: date | None,
        error: str,
    ) -> IngestResult:
        document_id = new_id()
        self.ledger.add_document(
            DocumentRecord(
                document_id=document_id,
                company_id=company_id,
                title=None,
                document_type="other",
                source_kind=source_kind,
                publication_date=publication_date,
                retrieved_at=retrieved_at,
                source_url=source_url,
                file_path=str(file_path),
                classification_method="unresolved",
                classification_reason="extraction_failed",
                extraction_status="failed",
                error=error,
            ),
            None,
        )
        logger.warning("document_extraction_failed document_id=%s error=%s", document_id, error)
        return IngestResult(status="failed", document_id=document_id, error=error)

    def _save_original(self, path: Path, suffix: str) -> Path:
        return self._save_bytes(path.read_bytes(), suffix)

    def _save_bytes(self, payload: bytes, suffix: str) -> Path:
        directory = self.data_dir / "raw" / "filings"
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / f"{new_id()}{suffix}"
        destination.write_bytes(payload)
        return destination


def detect_company(text: str, universe: list[str]) -> str | None:
    import re

    matches: list[str] = []
    for ticker in sorted(universe, key=len, reverse=True):
        symbol = ticker.split(".")[0]
        if re.search(rf"\b{re.escape(symbol)}\b", text, flags=re.IGNORECASE):
            matches.append(ticker)
    return matches[0] if matches else None


def _read_pdf(path: Path) -> tuple[list[PageText], str | None]:
    import pymupdf

    try:
        document = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError(f"pdf_open_failed:{type(exc).__name__}") from exc
    pages: list[PageText] = []
    try:
        if document.page_count == 0:
            raise ExtractionError("pdf_has_no_pages")
        for index, page in enumerate(document, start=1):
            pages.append(PageText(page_number=index, text=page.get_text("text") or ""))
        title = document.metadata.get("title") if document.metadata else None
    finally:
        document.close()
    if not any(page.text.strip() for page in pages):
        raise ExtractionError("pdf_text_empty")
    return pages, title or None


def _read_text(path: Path) -> tuple[list[PageText], str | None]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ExtractionError("text_decode_failed") from exc
    if not text.strip():
        raise ExtractionError("empty_text")
    first = text.strip().splitlines()[0][:120]
    return [PageText(page_number=None, text=text)], first or None


def _read_html(html: str) -> tuple[list[PageText], str | None]:
    soup = BeautifulSoup(html, "lxml")
    title = None
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(" ", strip=True)
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    if not text.strip():
        raise ExtractionError("html_text_empty")
    return [PageText(page_number=None, text=text)], title


def _entry_date(entry: object) -> date | None:
    parsed = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
    if not parsed:
        return None
    try:
        return date(parsed.tm_year, parsed.tm_mon, parsed.tm_mday)
    except (TypeError, ValueError):
        return None

