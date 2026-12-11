"""Read and run the backend. Pages do not calculate or call Groq themselves."""

from __future__ import annotations

import sqlite3
import threading
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.config.settings import Settings, load_settings
from src.data.providers.base import PriceBar
from src.data.storage.market_storage import MarketStorage
from src.data.validation.market_validation import STALE_AFTER_DAYS
from src.evidence.ledger import EvidenceLedger
from src.evidence.retrieval import EvidenceRetriever
from src.forecasting.schemas import Forecast
from src.llm.client import GroqLLMClient
from src.portfolio.engine import Order, RiskLimits, new_account, submit_order
from src.portfolio.metrics import performance
from src.portfolio.sectors import UNIVERSE_SECTORS, sector_for
from src.portfolio.store import PortfolioStore
from src.research.orchestrator import ResearchOrchestrator
from src.research.store import ResearchStore
from src.services.results import (
    EvidenceHit,
    ForecastFitResult,
    PlaceOrderResult,
    PortfolioView,
    ResearchResult,
)
from src.shock.lab import ScenarioResult


class DeskService:
    def __init__(self, settings: Settings, root: Path) -> None:
        self.settings = settings
        self.root = root
        self.db_path = settings.signal_desk_db_path
        self._running = False
        self._research_lock = threading.Lock()

    @classmethod
    def from_root(cls, root: Path) -> DeskService:
        return cls(load_settings(root), root)

    def model_label(self) -> str:
        model = self.settings.llm_model.strip()
        return model or "not configured"

    def market_rows(self) -> list[dict[str, str]]:
        if not self._table("price_bars"):
            return []
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """
                SELECT p.ticker, p.bar_date, p.close, p.volume, p.freshness
                FROM price_bars p
                INNER JOIN (
                    SELECT ticker, MAX(bar_date) AS bar_date
                    FROM price_bars
                    WHERE close IS NOT NULL AND TRIM(close) != ''
                    GROUP BY ticker
                ) latest ON latest.ticker = p.ticker AND latest.bar_date = p.bar_date
                ORDER BY p.ticker
                """
            ).fetchall()
        finally:
            connection.close()
        today = date.today()
        output: list[dict[str, str]] = []
        for row in rows:
            session = date.fromisoformat(row["bar_date"])
            age = (today - session).days
            output.append(
                {
                    "ticker": row["ticker"],
                    "close": row["close"] or "",
                    "volume": row["volume"] or "",
                    "session": row["bar_date"],
                    "freshness": "stale" if age > STALE_AFTER_DAYS else row["freshness"],
                    "age_days": str(age),
                }
            )
        return output

    def search_evidence(
        self,
        query: str,
        company_id: str | None,
        source_type: str | None,
    ) -> list[EvidenceHit]:
        if not self._table("evidence"):
            return []
        ledger = EvidenceLedger(self.db_path)
        source_types = [source_type] if source_type else None
        ranked = EvidenceRetriever(ledger).search(
            query or company_id or "revenue",
            company_id=company_id or None,
            source_types=source_types,
            limit=20,
        )
        return [
            {
                "evidence_id": item.evidence_id,
                "company_id": item.company_id,
                "source_type": item.source_type,
                "source_title": item.source_title or "",
                "source_url": item.source_url or "",
                "publication_date": item.publication_date.isoformat() if item.publication_date else "",
                "page_number": "" if item.page_number is None else str(item.page_number),
                "section": item.section or "",
                "text": item.text,
            }
            for item, _score in ranked
        ]

    def start_research(self, company_id: str) -> ResearchResult:
        if not self._research_lock.acquire(blocking=False):
            return {"status": "already_running", "report": None, "detail": ""}
        self._running = True
        try:
            if not self.settings.llm_configured():
                return {
                    "status": "not_configured",
                    "report": None,
                    "detail": "Set GROQ_API_KEY and LLM_MODEL. No research text was generated.",
                }
            if company_id not in self.settings.universe():
                return {
                    "status": "invalid_company",
                    "report": None,
                    "detail": "That ticker is not in the configured universe.",
                }
            ledger = EvidenceLedger(self.db_path)
            store = ResearchStore(self.db_path)
            bars = self._bars(company_id)
            benchmark = self._bars(self.settings.signal_desk_benchmark)
            report = ResearchOrchestrator(
                ledger,
                GroqLLMClient(self.settings),
                store,
                benchmark_ticker=self.settings.signal_desk_benchmark,
            ).run(company_id, bars=bars, benchmark_bars=benchmark)
            return {"status": report.status, "report": report, "detail": ""}
        finally:
            self._running = False
            self._research_lock.release()

    def latest_forecast(self, company_id: str) -> Forecast | None:
        if not self._table("forecasts"):
            return None
        try:
            from src.forecasting.store import ForecastStore
        except ImportError:
            return None
        return ForecastStore(self.db_path, self.settings.signal_desk_data_dir / "models").latest(company_id)

    def fit_forecast(self, company_id: str) -> ForecastFitResult:
        try:
            from src.forecasting.cross_section import enrich_cross_section
            from src.forecasting.dataset import DatasetBuild, build_dataset
            from src.forecasting.models import fit_forecast
            from src.forecasting.store import ForecastStore
        except ImportError as exc:
            return {
                "status": "insufficient",
                "detail": (
                    "Forecast Lab needs scikit-learn/pandas (not installed on this slim "
                    f"Vercel image): {exc}. Use local or Render for model fits."
                ),
                "forecast": None,
            }

        benchmark = self._bars(self.settings.signal_desk_benchmark)
        horizon = self.settings.forecast_horizon_sessions
        panel_samples = []
        dropped = 0
        for ticker in self.settings.universe():
            built = build_dataset(
                self._bars(ticker),
                benchmark,
                ticker,
                horizon=horizon,
            )
            if built.status != "ok":
                continue
            panel_samples.extend(built.samples)
            dropped += built.dropped_incomplete
        if not panel_samples:
            dataset = build_dataset(
                self._bars(company_id),
                benchmark,
                company_id,
                horizon=horizon,
            )
        else:
            enriched = enrich_cross_section(panel_samples)
            company_samples = [sample for sample in enriched if sample.company_id == company_id]
            labelled = sum(1 for sample in company_samples if sample.label is not None)
            if labelled == 0:
                # Selected name missing from the panel (e.g. no stored bars) — explain
                # that clearly instead of blaming cross-sectional enrichment.
                dataset = build_dataset(
                    self._bars(company_id),
                    benchmark,
                    company_id,
                    horizon=horizon,
                )
                if dataset.status != "ok" or dataset.labelled_rows == 0:
                    detail = dataset.reason or (
                        f"No labelled sessions for {company_id} after building the universe panel."
                    )
                    return {"status": "insufficient", "detail": detail, "forecast": None}
            else:
                dataset = DatasetBuild(
                    status="ok",
                    reason="",
                    samples=company_samples,
                    labelled_rows=labelled,
                    dropped_incomplete=dropped,
                )
        fitted = fit_forecast(
            dataset,
            benchmark=self.settings.signal_desk_benchmark,
            horizon=horizon,
            min_train=self.settings.forecast_min_train_sessions,
            seed=self.settings.forecast_random_seed,
        )
        if fitted.status != "ok" or fitted.forecast is None:
            return {"status": "insufficient", "detail": fitted.reason, "forecast": None}
        ForecastStore(self.db_path, self.settings.signal_desk_data_dir / "models").save(fitted)
        return {"status": "ok", "detail": "", "forecast": fitted.forecast}

    def sector_for(self, ticker: str) -> str | None:
        return sector_for(ticker)

    def portfolio_view(self) -> PortfolioView:
        limits = self._risk_limits()
        store = PortfolioStore(self.db_path)
        account = store.load("primary") or new_account(limits)
        prices = self._latest_prices(list(account.holdings))
        stats = performance(
            account,
            prices,
            [],
            None,
            initial_capital=limits.initial_capital,
            risk_free_rate=limits.risk_free_rate,
        )
        return {
            "account": account,
            "stats": stats,
            "prices": {key: format(value, "f") for key, value in prices.items()},
            "transactions": store.recent_transactions("primary"),
            "rejections": store.recent_rejections("primary"),
            "sectors": dict(UNIVERSE_SECTORS),
        }

    def place_order(
        self,
        *,
        ticker: str,
        side: str,
        quantity: int,
        sector: str | None = None,
    ) -> PlaceOrderResult:
        limits = self._risk_limits()
        store = PortfolioStore(self.db_path)
        account = store.load("primary") or new_account(limits)
        bar = self._latest_priced_bar(ticker)
        if bar is None or bar.close is None:
            return {
                "status": "rejected",
                "decision": {
                    "accepted": False,
                    "reason": "price_unavailable",
                    "sector_check": "not_evaluated",
                },
                "account": account,
            }
        price = bar.close
        price_date = bar.bar_date
        resolved_sector = (sector or "").strip() or self.sector_for(ticker)
        order = Order(ticker=ticker, side=side.lower(), quantity=int(quantity), price=price)
        marks = self._latest_prices(list(account.holdings) + [ticker])
        decision = submit_order(
            account,
            order,
            price=price,
            price_date=price_date,
            as_of=date.today(),
            sector=resolved_sector,
            universe=set(self.settings.universe()),
            limits=limits,
            marks=marks,
        )
        store.save("primary", account, order, decision)
        result: PlaceOrderResult = {
            "status": "accepted" if decision.accepted else "rejected",
            "decision": {
                "accepted": decision.accepted,
                "reason": decision.reason,
                "sector_check": decision.sector_check,
            },
            "order": {
                "ticker": order.ticker,
                "side": order.side,
                "quantity": order.quantity,
                "price": format(order.price, "f"),
            },
            "account": account,
        }
        return result

    def _risk_limits(self) -> RiskLimits:
        return RiskLimits(
            initial_capital=Decimal(str(self.settings.paper_starting_capital)),
            max_position=Decimal(str(self.settings.paper_max_position)),
            max_sector=Decimal(str(self.settings.paper_max_sector)),
            min_cash=Decimal(str(self.settings.paper_min_cash)),
            max_drawdown=Decimal(str(self.settings.paper_max_drawdown)),
            risk_free_rate=self.settings.signal_desk_risk_free_rate,
        )

    def run_shock(self, name: str, company_id: str) -> ScenarioResult:
        from src.shock.lab import ShockLab

        lab = ShockLab(GroqLLMClient(self.settings), self.settings.signal_desk_data_dir / "shock")
        bars = self._bars(company_id)
        benchmark = self._bars(self.settings.signal_desk_benchmark)
        if name == "rbi":
            return lab.run_rbi(company_id, bars=bars, benchmark_bars=benchmark)
        if name == "fraud":
            return lab.run_fraud(company_id, bars=bars)
        return lab.run_poison(company_id, bars=bars)

    def _bars(self, ticker: str) -> list[PriceBar]:
        if not self._table("price_bars"):
            return []
        return MarketStorage(self.settings.signal_desk_data_dir, self.db_path).load_bars(ticker)

    def _latest_prices(self, tickers: list[str]) -> dict[str, Decimal]:
        prices: dict[str, Decimal] = {}
        for ticker in tickers:
            bar = self._latest_priced_bar(ticker)
            if bar is not None and bar.close is not None:
                prices[ticker] = bar.close
        return prices

    def _latest_priced_bar(self, ticker: str) -> PriceBar | None:
        for bar in reversed(self._bars(ticker)):
            if bar.close is not None and bar.close > 0:
                return bar
        return None

    def _table(self, name: str) -> bool:
        if not self.db_path.is_file():
            return False
        connection = sqlite3.connect(self.db_path)
        try:
            row = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (name,),
            ).fetchone()
        finally:
            connection.close()
        return row is not None
