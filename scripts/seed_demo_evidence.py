"""Ingest labelled demo documents into the evidence ledger.

Documented command, from the repository root:

    python scripts/seed_demo_evidence.py

Sources live under demo/evidence/ and are synthetic walkthrough content,
not live exchange filings or published news.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import load_settings
from src.evidence.ingestion import DocumentIngestor
from src.evidence.ledger import EvidenceLedger

DOCUMENTS = (
    {
        "path": "demo/evidence/RELIANCE_NS_demo_annual_excerpt.txt",
        "company_id": "RELIANCE.NS",
        "publication_date": date(2024, 7, 15),
        "title": "DEMO — Reliance annual excerpt (synthetic)",
    },
    {
        "path": "demo/evidence/TCS_NS_demo_quarterly_excerpt.txt",
        "company_id": "TCS.NS",
        "publication_date": date(2024, 10, 10),
        "title": "DEMO — TCS quarterly excerpt (synthetic)",
    },
    {
        "path": "demo/evidence/INFY_NS_demo_earnings_call.txt",
        "company_id": "INFY.NS",
        "publication_date": date(2024, 10, 17),
        "title": "DEMO — Infosys earnings-call excerpt (synthetic)",
    },
    {
        "path": "demo/evidence/rbi_policy_demo_excerpt.html",
        "company_id": "RELIANCE.NS",
        "publication_date": date(2024, 8, 8),
        "title": "DEMO — Synthetic RBI policy tone excerpt",
    },
    {
        "path": "demo/evidence/sector_it_services_demo.html",
        "company_id": "TCS.NS",
        "publication_date": date(2024, 9, 5),
        "title": "DEMO — Synthetic IT services sector note",
    },
)


def main() -> int:
    settings = load_settings(ROOT)
    ledger = EvidenceLedger(settings.signal_desk_db_path)
    ingestor = DocumentIngestor(
        ledger,
        settings.signal_desk_data_dir,
        universe=settings.universe(),
    )
    ok = 0
    for item in DOCUMENTS:
        path = ROOT / item["path"]
        if not path.is_file():
            print(f"missing {path}")
            continue
        result = ingestor.ingest_file(
            path,
            company_id=item["company_id"],
            publication_date=item["publication_date"],
            title=item["title"],
            source_url=f"demo://{path.name}",
        )
        status = result.status
        print(
            f"{path.name} company={item['company_id']} status={status} "
            f"type={result.document_type} evidence={len(result.evidence_ids)} "
            f"duplicate={result.duplicate} error={result.error or ''}"
        )
        if status == "ok":
            ok += 1
    print(f"ingested_ok={ok}/{len(DOCUMENTS)}")
    return 0 if ok == len(DOCUMENTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
