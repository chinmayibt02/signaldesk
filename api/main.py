"""FastAPI app wrapping DeskService for the React UI."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.serialize import to_jsonable
from src.services.desk import DeskService
from src.services.explain import GUARDRAIL_LINES, plain_language_research

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="Signal Desk API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_desk: DeskService | None = None


def get_desk() -> DeskService:
    global _desk
    if _desk is None:
        _desk = DeskService.from_root(ROOT)
    return _desk


class OrderBody(BaseModel):
    ticker: str
    side: Literal["buy", "sell"]
    quantity: int = Field(ge=1)
    sector: str | None = None


class ShockBody(BaseModel):
    name: Literal["rbi", "fraud", "poison"]
    company_id: str


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ui": "react", "entrypoint": "api.main:app"}


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    desk = get_desk()
    return {
        "model": desk.model_label(),
        "universe": desk.settings.universe(),
        "benchmark": desk.settings.signal_desk_benchmark,
        "guardrails": list(GUARDRAIL_LINES),
        "llm_configured": desk.settings.llm_configured(),
    }


@app.get("/api/market")
def market() -> dict[str, Any]:
    rows = get_desk().market_rows()
    return {"rows": rows, "count": len(rows)}


@app.post("/api/research/{ticker}")
def research(ticker: str) -> dict[str, Any]:
    result = get_desk().start_research(ticker)
    report = result.get("report")
    payload: dict[str, Any] = {
        "status": result.get("status"),
        "detail": result.get("detail") or "",
        "report": to_jsonable(report) if report is not None else None,
        "brief": None,
    }
    if report is not None:
        payload["brief"] = plain_language_research(report)
    return payload


@app.get("/api/evidence")
def evidence(
    q: str = Query(""),
    company: str | None = Query(None),
    source_type: str | None = Query(None),
) -> dict[str, Any]:
    company_id = None if not company or company == "All" else company
    source = None if not source_type or source_type == "All" else source_type
    rows = get_desk().search_evidence(q, company_id, source)
    return {"rows": rows, "count": len(rows)}


@app.get("/api/evidence/faithfulness")
def evidence_faithfulness() -> dict[str, Any]:
    fixture = ROOT / "tests" / "fixtures" / "evidence" / "labelled_claims.json"
    if not fixture.is_file():
        raise HTTPException(status_code=404, detail="Labelled claims fixture is missing.")
    from src.evidence.faithfulness import evaluate_labelled_claims

    report = evaluate_labelled_claims(fixture)
    return to_jsonable(report)


@app.get("/api/forecast/{ticker}")
def forecast_latest(ticker: str) -> dict[str, Any]:
    forecast = get_desk().latest_forecast(ticker)
    return {"forecast": to_jsonable(forecast) if forecast is not None else None}


@app.post("/api/forecast/{ticker}")
def forecast_fit(ticker: str) -> dict[str, Any]:
    result = get_desk().fit_forecast(ticker)
    return {
        "status": result["status"],
        "detail": result["detail"],
        "forecast": to_jsonable(result["forecast"]) if result["forecast"] is not None else None,
    }


@app.get("/api/portfolio")
def portfolio() -> dict[str, Any]:
    view = get_desk().portfolio_view()
    holdings = []
    for item in view["account"].holdings.values():
        holdings.append(
            {
                "ticker": item.ticker,
                "quantity": item.quantity,
                "average_price": format(item.average_price, "f"),
                "sector": item.sector or "",
                "mark": view["prices"].get(item.ticker, ""),
            }
        )
    return {
        "stats": to_jsonable(view["stats"]),
        "holdings": holdings,
        "prices": view["prices"],
        "transactions": view["transactions"],
        "rejections": view["rejections"],
        "sectors": view["sectors"],
        "cash": format(view["account"].cash, "f"),
    }


@app.post("/api/portfolio/orders")
def place_order(body: OrderBody) -> dict[str, Any]:
    result = get_desk().place_order(
        ticker=body.ticker,
        side=body.side,
        quantity=body.quantity,
        sector=body.sector,
    )
    return {
        "status": result.get("status"),
        "decision": result.get("decision"),
        "order": result.get("order"),
        "account_cash": format(result["account"].cash, "f") if result.get("account") else None,
    }


@app.get("/api/sectors/{ticker}")
def ticker_sector(ticker: str) -> dict[str, str | None]:
    return {"ticker": ticker, "sector": get_desk().sector_for(ticker)}


@app.post("/api/shock")
def shock(body: ShockBody) -> dict[str, Any]:
    result = get_desk().run_shock(body.name, body.company_id)
    return to_jsonable(result)


def _mount_frontend() -> None:
    """Serve the SPA from this process (Render / local single-port).

    On Vercel Services the Vite ``frontend`` service owns ``/*`` and this API
    only receives ``/api/*``, so skip the static mount there.
    """
    if os.getenv("VERCEL") == "1" and os.getenv("SIGNALDESK_SERVE_SPA", "").strip() != "1":
        return
    assets = FRONTEND_DIST / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        return

    @app.get("/")
    def spa_index() -> FileResponse:
        return FileResponse(index)

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)


_mount_frontend()
