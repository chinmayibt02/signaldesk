"""Single sector map for paper-portfolio risk checks."""

from __future__ import annotations

UNIVERSE_SECTORS: dict[str, str] = {
    "RELIANCE.NS": "Energy",
    "TCS.NS": "Information Technology",
    "INFY.NS": "Information Technology",
    "HDFCBANK.NS": "Financials",
    "ICICIBANK.NS": "Financials",
    "SBIN.NS": "Financials",
    "ITC.NS": "Consumer Staples",
    "LT.NS": "Industrials",
    "BHARTIARTL.NS": "Communication Services",
    "TATAMOTORS.NS": "Consumer Discretionary",
    "SUNPHARMA.NS": "Health Care",
    "AXISBANK.NS": "Financials",
    "MARUTI.NS": "Consumer Discretionary",
    "TATASTEEL.NS": "Materials",
    "WIPRO.NS": "Information Technology",
}


def sector_for(ticker: str) -> str | None:
    return UNIVERSE_SECTORS.get(ticker)
