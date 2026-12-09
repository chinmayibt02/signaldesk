"""Typed desk-service response contracts for the Streamlit UI."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from src.forecasting.schemas import Forecast
from src.portfolio.engine import Account
from src.research.schemas import ResearchReport


class ResearchResult(TypedDict, total=False):
    status: str
    report: ResearchReport | None
    detail: str


class ForecastFitResult(TypedDict):
    status: Literal["ok", "insufficient"]
    detail: str
    forecast: Forecast | None


class OrderDecisionPayload(TypedDict):
    accepted: bool
    reason: str
    sector_check: str


class OrderPayload(TypedDict):
    ticker: str
    side: str
    quantity: int
    price: str


class PlaceOrderResult(TypedDict, total=False):
    status: Literal["accepted", "rejected"]
    decision: OrderDecisionPayload
    order: OrderPayload
    account: Account


class PortfolioView(TypedDict):
    account: Account
    stats: dict[str, Any]
    prices: dict[str, str]
    transactions: list[dict[str, str]]
    rejections: list[dict[str, str]]
    sectors: dict[str, str]


class EvidenceHit(TypedDict):
    evidence_id: str
    company_id: str
    source_type: str
    source_title: str
    source_url: str
    publication_date: str
    page_number: str
    section: str
    text: str
