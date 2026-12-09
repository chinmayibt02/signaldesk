"""Paper orders. Prices come from the caller, never from a language model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from src.llm.client import GroqLLMClient


class RiskLimits(BaseModel):
    initial_capital: Decimal = Decimal("100000")
    max_position: Decimal = Decimal("0.10")
    max_sector: Decimal = Decimal("0.25")
    min_cash: Decimal = Decimal("0.20")
    max_drawdown: Decimal = Decimal("0.10")
    stale_days: int = 5
    risk_free_rate: float = 0.0


class Holding(BaseModel):
    ticker: str
    quantity: int
    average_price: Decimal
    sector: str | None = None


class Account(BaseModel):
    cash: Decimal
    holdings: dict[str, Holding] = Field(default_factory=dict)
    realised_pnl: Decimal = Decimal("0")
    peak_value: Decimal


class Order(BaseModel):
    ticker: str
    side: str
    quantity: int
    price: Decimal


class Decision(BaseModel):
    accepted: bool
    reason: str
    sector_check: str


def propose_order(
    account: Account,
    *,
    ticker: str,
    probability: float | None,
    verified_claim: bool,
    price: Decimal,
) -> Order | None:
    """Deterministic proposal. The CRO does not call this."""
    held = account.holdings.get(ticker)
    if probability is None or price <= 0:
        return None
    if probability >= 0.55 and verified_claim and (held is None or held.quantity == 0):
        quantity = _buy_quantity(account, price)
        if quantity <= 0:
            return None
        return Order(ticker=ticker, side="buy", quantity=quantity, price=price)
    if probability <= 0.45 and held is not None and held.quantity > 0:
        return Order(ticker=ticker, side="sell", quantity=held.quantity, price=price)
    return None


def submit_order(
    account: Account,
    order: Order,
    *,
    price: Decimal | None,
    price_date: date | None,
    as_of: date,
    sector: str | None,
    universe: set[str],
    limits: RiskLimits,
    marks: dict[str, Decimal] | None = None,
    groq_note: str | None = None,
) -> Decision:
    """Accept or reject. `groq_note` is ignored and cannot change the account."""
    del groq_note
    if order.ticker not in universe:
        return Decision(accepted=False, reason="ticker_not_in_universe", sector_check="not_evaluated")
    if price is None or price <= 0 or price_date is None:
        return Decision(accepted=False, reason="price_unavailable", sector_check="not_evaluated")
    if (as_of - price_date).days > limits.stale_days:
        return Decision(accepted=False, reason="stale_price", sector_check="not_evaluated")
    if order.quantity <= 0:
        return Decision(accepted=False, reason="invalid_quantity", sector_check="not_evaluated")
    if order.side == "buy":
        return _buy(account, order, price, sector, limits, marks or {})
    if order.side == "sell":
        return _sell(account, order, price)
    return Decision(accepted=False, reason="invalid_side", sector_check="not_evaluated")


def explain_rejection(client: GroqLLMClient, decision: Decision) -> str | None:
    result = client.generate_text(
        system="Explain this recorded rejection. Do not change the decision or any balance.",
        user=f"accepted: {decision.accepted}\nreason: {decision.reason}\nsector_check: {decision.sector_check}",
    )
    if result.status != "ok":
        return None
    return result.text


def market_value(account: Account, prices: dict[str, Decimal]) -> Decimal:
    total = account.cash
    for ticker, holding in account.holdings.items():
        price = prices.get(ticker)
        if price is None:
            continue
        total += price * holding.quantity
    return total


def unrealised_pnl(account: Account, prices: dict[str, Decimal]) -> Decimal:
    total = Decimal("0")
    for ticker, holding in account.holdings.items():
        price = prices.get(ticker)
        if price is None:
            continue
        total += (price - holding.average_price) * holding.quantity
    return total


def _buy(
    account: Account,
    order: Order,
    price: Decimal,
    sector: str | None,
    limits: RiskLimits,
    marks: dict[str, Decimal],
) -> Decision:
    sector_check = "pending"
    if not sector:
        return Decision(accepted=False, reason="sector_not_evaluated", sector_check="not_evaluated")
    cost = price * order.quantity
    if account.cash < cost:
        return Decision(accepted=False, reason="insufficient_cash", sector_check=sector_check)
    valued = dict(marks)
    valued[order.ticker] = price
    for ticker, holding in account.holdings.items():
        valued.setdefault(ticker, holding.average_price)
    after_cash = account.cash - cost
    after_value = after_cash
    position_value = price * order.quantity
    sector_value = position_value
    for ticker, holding in account.holdings.items():
        amount = valued[ticker] * holding.quantity
        if ticker == order.ticker:
            position_value += amount
            sector_value += amount
        elif holding.sector == sector:
            sector_value += amount
        after_value += amount
    after_value += price * order.quantity
    if after_value <= 0:
        return Decision(accepted=False, reason="invalid_portfolio_value", sector_check=sector_check)
    if after_cash / after_value < limits.min_cash:
        return Decision(accepted=False, reason="cash_reserve", sector_check=sector_check)
    if position_value / after_value > limits.max_position:
        return Decision(accepted=False, reason="position_limit", sector_check=sector_check)
    if sector_value / after_value > limits.max_sector:
        return Decision(accepted=False, reason="sector_limit", sector_check="rejected")
    current = market_value(account, valued)
    if account.peak_value > 0 and (account.peak_value - current) / account.peak_value >= limits.max_drawdown:
        return Decision(accepted=False, reason="drawdown_limit", sector_check="passed")
    holding = account.holdings.get(order.ticker)
    if holding is None:
        account.holdings[order.ticker] = Holding(
            ticker=order.ticker,
            quantity=order.quantity,
            average_price=price,
            sector=sector,
        )
    else:
        total_qty = holding.quantity + order.quantity
        average = ((holding.average_price * holding.quantity) + cost) / Decimal(total_qty)
        holding.quantity = total_qty
        holding.average_price = average
        holding.sector = sector
    account.cash = after_cash
    updated = market_value(account, valued)
    if updated > account.peak_value:
        account.peak_value = updated
    return Decision(accepted=True, reason="accepted", sector_check="passed")


def _sell(account: Account, order: Order, price: Decimal) -> Decision:
    holding = account.holdings.get(order.ticker)
    if holding is None or holding.quantity < order.quantity:
        return Decision(accepted=False, reason="insufficient_quantity", sector_check="not_evaluated")
    proceeds = price * order.quantity
    account.realised_pnl += (price - holding.average_price) * order.quantity
    account.cash += proceeds
    holding.quantity -= order.quantity
    if holding.quantity == 0:
        del account.holdings[order.ticker]
    return Decision(accepted=True, reason="accepted", sector_check="not_applicable")


def _buy_quantity(account: Account, price: Decimal) -> int:
    if price <= 0:
        return 0
    budget = account.cash * Decimal("0.10")
    return int(budget / price)


def _marked_value(account: Account, prices: dict[str, Decimal]) -> Decimal:
    return market_value(account, prices)


def new_account(limits: RiskLimits | None = None) -> Account:
    limits = limits or RiskLimits()
    return Account(cash=limits.initial_capital, peak_value=limits.initial_capital)
