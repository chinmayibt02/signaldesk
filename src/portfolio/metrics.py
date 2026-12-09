"""Portfolio statistics. The risk-free rate is an input, not an inferred series."""

from __future__ import annotations

import math
from decimal import Decimal
from statistics import pstdev

from src.portfolio.engine import Account, market_value, unrealised_pnl


def performance(
    account: Account,
    prices: dict[str, Decimal],
    daily_returns: list[float],
    benchmark_return: float | None,
    *,
    initial_capital: Decimal,
    risk_free_rate: float,
) -> dict[str, float | str | None]:
    value = market_value(account, prices)
    portfolio_return = float((value / initial_capital) - Decimal(1)) if initial_capital else None
    sharpe = _sharpe(daily_returns, risk_free_rate)
    drawdown = _max_drawdown(daily_returns)
    wins = [value for value in daily_returns if value > 0]
    win_rate = (len(wins) / len(daily_returns)) if daily_returns else None
    sectors: dict[str, Decimal] = {}
    for holding in account.holdings.values():
        price = prices.get(holding.ticker, Decimal(0))
        key = holding.sector or "unknown"
        sectors[key] = sectors.get(key, Decimal(0)) + price * holding.quantity
    return {
        "portfolio_value": float(value),
        "cash": float(account.cash),
        "portfolio_return": portfolio_return,
        "benchmark_return": benchmark_return,
        "volatility": float(pstdev(daily_returns)) if len(daily_returns) > 1 else None,
        "sharpe_ratio": sharpe,
        "risk_free_rate_annual": risk_free_rate,
        "risk_free_rate_note": "No risk-free series was ingested. The configured annual rate is used, and the default is 0.",
        "max_drawdown": drawdown,
        "win_rate": win_rate,
        "realised_pnl": float(account.realised_pnl),
        "unrealised_pnl": float(unrealised_pnl(account, prices)),
        "cash_allocation": float(account.cash / value) if value else None,
        "sector_allocation": {key: float(amount / value) for key, amount in sectors.items()} if value else {},
    }


def _sharpe(daily_returns: list[float], annual_rate: float) -> float | None:
    if len(daily_returns) < 2:
        return None
    daily_rate = (1 + annual_rate) ** (1 / 252) - 1
    excess = [value - daily_rate for value in daily_returns]
    spread = pstdev(excess)
    if spread == 0:
        return None
    return (sum(excess) / len(excess) / spread) * math.sqrt(252)


def _max_drawdown(daily_returns: list[float]) -> float | None:
    if not daily_returns:
        return None
    wealth = 1.0
    peak = 1.0
    worst = 0.0
    for value in daily_returns:
        wealth *= 1 + value
        peak = max(peak, wealth)
        if peak:
            worst = min(worst, wealth / peak - 1)
    return worst
