# Signal Desk — Data source register

Register of sources the historical download uses. Counts are from run `b295129c-86d1-4099-8479-a49ac7458fc3` on 2026-12-09.

## Command

From the repository root, with the project virtualenv:

```
python scripts/download_market_data.py
```

That command downloads the configured watchlist and the benchmark, validates every returned row, writes raw and processed files, builds trailing features, and refreshes `data/metadata/data_catalogue.json`.

Optional arguments: `--tickers`, `--benchmark`, `--years`, `--start`, `--end`.

## Yahoo Finance

| | |
|---|---|
| Source | Yahoo Finance, through `yfinance` 1.8.0 |
| Role | Daily historical OHLCV and adjusted close for NSE names and `^NSEI` |
| Request | `Ticker.history`, interval `1d`, `auto_adjust=False`, `repair=False`. `repair` stays off so missing sessions are not filled. |
| Auth | None |
| Status | Reachable on this run |
| Window requested | 2021-12-10 .. 2026-12-09 (five years) |
| Stored | 18,524 bars. 14 equities × 1,235 bars, benchmark 1,234 bars. |
| Freshness | `historical` on daily bars. A quote helper, if called, is labelled `delayed`. |
| Adjustment | Column `Adj Close`, stored as `adj_close`, method `yahoo_chart_adjclose`. |
| Limitations | Not an exchange live feed. Prices arrive as binary floats and are stored as the provider sent them. `^NSEI` is the Nifty 50 price index, not the official total-return index. `TATAMOTORS.NS` returned HTTP 404 (`Quote not found` / possibly delisted) and was stored as unavailable, not replaced. |

Succeeded: `^NSEI`, `RELIANCE.NS`, `TCS.NS`, `INFY.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `SBIN.NS`, `ITC.NS`, `LT.NS`, `BHARTIARTL.NS`, `SUNPHARMA.NS`, `AXISBANK.NS`, `MARUTI.NS`, `TATASTEEL.NS`, `WIPRO.NS`.

Failed: `TATAMOTORS.NS` (`symbol_unavailable`). Related Yahoo listings `TMPV.NS` and `TMCV.NS` were not added.

Validation on the stored rows:

| Code | Count | What it is |
|---|---:|---|
| `zero_volume` | 27 | Equity sessions kept with volume 0. 14 names on 2026-01-15, and 13 names on 2025-03-18 (ITC.NS is not in that set). |
| `missing_session` | 1 | `^NSEI` has no 2026-01-15 bar. No bar was inserted. |

No duplicate dates, null OHLC, null adjusted closes, negative volumes, or inconsistent time zones were found in this run. Index sessions with volume 0 are not flagged; an index volume is not a share count.

## Derived features

| | |
|---|---|
| Source | `market.daily_bars` |
| Path | `data/processed/features/market_features.csv` |
| Rows | 17,290 (the 14 equities; the benchmark series is not duplicated here) |
| Fields | Trailing `ret_5/10/20/60`, `vol_20/60`, `sma_20/60`, `price_over_sma_20/60`, `volume_change_20`, `rel_ret_20` |
| Benchmark | Used. `rel_ret_20` is the equity's trailing 20-session adjusted return minus the same return on `^NSEI`, joined on session date. It is null where either side is missing, including 2026-01-15. |
| Point in time | A feature on a session uses only bars on or before that session. |
| Status | Built |

## Upstox

| | |
|---|---|
| Source | Upstox Developer API. Quotes: `GET https://api.upstox.com/v2/market-quote/quotes`. Stream: `wss://api.upstox.com/v3/feed/market-data-feed`. |
| Auth | `UPSTOX_ACCESS_TOKEN` (and optional key, secret, redirect URI) |
| Status | Unavailable. No token is configured. The download does not call Upstox. |
| Quotes | Implemented. A 401 or 403 is `authentication_failed`. A price is `live` only when the payload includes an exchange timestamp. |
| Stream | The client can connect and subscribe. Frames are Protobuf. Prices from those frames are not decoded, so none are invented. |
| History | Not used. Daily history stays on Yahoo Finance. Yahoo tickers are not Upstox instrument keys. |
| Rows | 0 |

## Not connected in this phase

| Source | Status | Why it is absent |
|---|---|---|
| NSE filings | Not called | The site returned HTTP 403. No production filing was saved. Local PDF, TXT, and HTML can be ingested when a file is supplied. |
| GDELT / RBI | Not called | No production news or RBI page was saved. An RSS body can be ingested when the feed text is supplied. |
| Production evidence rows | None | The evidence tables are created when the ledger opens. They contain no production documents. |
| Social | Unavailable | No permitted feed is configured. |
