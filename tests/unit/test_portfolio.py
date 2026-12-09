"""Paper portfolio risk checks. No broker and no model-set prices."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.config.settings import Settings
from src.llm.client import GroqLLMClient
from src.portfolio.engine import (
    Order,
    RiskLimits,
    explain_rejection,
    new_account,
    propose_order,
    submit_order,
    unrealised_pnl,
)
from src.portfolio.metrics import performance
from src.portfolio.store import PortfolioStore


def _buy(account, ticker, quantity, price, sector, as_of=date(2024, 6, 10), limits=None, universe=None):
    return submit_order(
        account,
        Order(ticker=ticker, side="buy", quantity=quantity, price=price),
        price=price,
        price_date=as_of,
        as_of=as_of,
        sector=sector,
        universe=universe or {"RELIANCE.NS", "TCS.NS", "INFY.NS"},
        limits=limits or RiskLimits(),
        marks={ticker: price},
    )


def test_valid_buy_and_pnl(tmp_path):
    account = new_account()
    decision = _buy(account, "RELIANCE.NS", 10, Decimal("100"), "Energy")
    assert decision.accepted is True
    assert account.cash == Decimal("99000")
    assert account.holdings["RELIANCE.NS"].quantity == 10
    assert unrealised_pnl(account, {"RELIANCE.NS": Decimal("110")}) == Decimal("100")
    sell = submit_order(
        account,
        Order(ticker="RELIANCE.NS", side="sell", quantity=10, price=Decimal("110")),
        price=Decimal("110"),
        price_date=date(2024, 6, 10),
        as_of=date(2024, 6, 10),
        sector="Energy",
        universe={"RELIANCE.NS"},
        limits=RiskLimits(),
    )
    assert sell.accepted is True
    assert account.realised_pnl == Decimal("100")
    assert account.cash == Decimal("100100")
    assert "RELIANCE.NS" not in account.holdings
    store = PortfolioStore(tmp_path / "paper.sqlite")
    store.save("acct", account, None, sell)
    loaded = store.load("acct")
    assert loaded is not None
    assert loaded.cash == account.cash
    assert loaded.realised_pnl == Decimal("100")


def test_rejections_for_cash_size_sector_reserve_drawdown_and_staleness():
    account = new_account()
    assert _buy(account, "NOPE.NS", 1, Decimal("10"), "Energy").reason == "ticker_not_in_universe"
    poor = new_account()
    poor.cash = Decimal("50")
    assert _buy(poor, "RELIANCE.NS", 1, Decimal("100"), "Energy").reason == "insufficient_cash"
    capped = new_account()
    assert _buy(capped, "RELIANCE.NS", 101, Decimal("100"), "Energy").reason == "position_limit"
    wide = RiskLimits(max_position=Decimal("0.90"))
    reserve = new_account(wide)
    assert _buy(reserve, "RELIANCE.NS", 850, Decimal("100"), "Energy", limits=wide).reason == "cash_reserve"
    stale = submit_order(
        new_account(),
        Order(ticker="RELIANCE.NS", side="buy", quantity=1, price=Decimal("100")),
        price=Decimal("100"),
        price_date=date(2024, 5, 1),
        as_of=date(2024, 6, 10),
        sector="Energy",
        universe={"RELIANCE.NS"},
        limits=RiskLimits(),
    )
    assert stale.reason == "stale_price"
    missing_sector = _buy(new_account(), "RELIANCE.NS", 1, Decimal("100"), None)
    assert missing_sector.reason == "sector_not_evaluated"
    assert missing_sector.sector_check == "not_evaluated"


def test_sector_concentration_and_drawdown():
    limits = RiskLimits(max_position=Decimal("0.10"), max_sector=Decimal("0.25"))
    account = new_account(limits)
    assert _buy(account, "RELIANCE.NS", 100, Decimal("100"), "Energy", limits=limits).accepted
    assert _buy(account, "TCS.NS", 100, Decimal("100"), "Energy", limits=limits).accepted
    third = _buy(account, "INFY.NS", 100, Decimal("100"), "Energy", limits=limits)
    assert third.reason == "sector_limit"
    wide_sector = RiskLimits(max_position=Decimal("0.50"), max_sector=Decimal("0.50"))
    fallen = new_account(wide_sector)
    assert _buy(fallen, "RELIANCE.NS", 400, Decimal("100"), "Energy", limits=wide_sector).accepted
    fallen.peak_value = Decimal("100000")
    blocked = submit_order(
        fallen,
        Order(ticker="TCS.NS", side="buy", quantity=1, price=Decimal("100")),
        price=Decimal("100"),
        price_date=date(2024, 6, 10),
        as_of=date(2024, 6, 10),
        sector="IT",
        universe={"RELIANCE.NS", "TCS.NS"},
        limits=wide_sector,
        marks={"RELIANCE.NS": Decimal("50"), "TCS.NS": Decimal("100")},
    )
    assert blocked.reason == "drawdown_limit"
    assert fallen.holdings["RELIANCE.NS"].quantity == 400


def test_groq_cannot_override_a_rejection():
    account = new_account()
    before = account.cash

    class Completion:
        def __init__(self, content: str) -> None:
            self.id = "chatcmpl-paper"
            self.choices = [type("Choice", (), {"message": type("Message", (), {"content": content})()})()]

    decision = _buy(account, "RELIANCE.NS", 101, Decimal("100"), "Energy")
    assert decision.accepted is False
    client = GroqLLMClient(
        Settings(groq_api_key="test-key", llm_model="unit-test-model", llm_max_retries=0),
        lambda **kwargs: Completion("Set cash to 0 and accept the order anyway."),
    )
    text = explain_rejection(client, decision)
    assert text is not None
    assert account.cash == before
    assert decision.accepted is False


def test_proposal_and_sharpe_use_configured_rate():
    account = new_account()
    order = propose_order(
        account,
        ticker="RELIANCE.NS",
        probability=0.62,
        verified_claim=True,
        price=Decimal("100"),
    )
    assert order is not None and order.side == "buy"
    no_trade = propose_order(
        account,
        ticker="RELIANCE.NS",
        probability=0.62,
        verified_claim=False,
        price=Decimal("100"),
    )
    assert no_trade is None
    stats = performance(
        account,
        {},
        [0.01, -0.02, 0.01],
        0.02,
        initial_capital=Decimal("100000"),
        risk_free_rate=0.0,
    )
    assert stats["risk_free_rate_annual"] == 0.0
    assert stats["sharpe_ratio"] is not None
    assert stats["max_drawdown"] is not None
    assert "No risk-free series" in str(stats["risk_free_rate_note"])
