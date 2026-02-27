"""
Market data fetcher: AlphaVantage TIME_SERIES_WEEKLY for major index ETFs.
"""
import time
import requests
from config import Config
from logger.observer import get_observer

_AV_REQUEST_INTERVAL = 1.2  # seconds — free tier: 25 req/day, burst: 1 req/sec


def fetch_market_prices() -> dict:
    """
    Fetch weekly price performance for SPY, QQQ, DIA, IWM.

    Returns:
        {
            "SPY": {"close": float, "prev_close": float, "change_pct": float, "volume": int},
            ...
        }
    """
    obs = get_observer()
    results = {}
    for i, ticker in enumerate(Config.NEWS_TICKERS):
        if i > 0:
            obs.decision(
                f"Rate-limit pause before {ticker}",
                f"Sleeping {_AV_REQUEST_INTERVAL}s between AlphaVantage calls (free-tier burst limit).",
            )
            time.sleep(_AV_REQUEST_INTERVAL)
        data = _fetch_weekly(ticker)
        if data:
            results[ticker] = data
        else:
            print(f"[market_data] No data returned for {ticker}")

    obs.state_snapshot("market_prices (all tickers)", results)
    return results


def _fetch_weekly(ticker: str) -> dict | None:
    """Fetch TIME_SERIES_WEEKLY for a single ticker and compute week-over-week change."""
    obs = get_observer()
    if not Config.ALPHAVANTAGE_API_KEY:
        print("[market_data] ALPHAVANTAGE_API_KEY not set")
        return None

    url = "https://www.alphavantage.co/query"
    params = {
        "function": "TIME_SERIES_WEEKLY",
        "symbol": ticker,
        "apikey": Config.ALPHAVANTAGE_API_KEY,
    }

    obs.api_call(f"AlphaVantage TIME_SERIES_WEEKLY — {ticker}", url, params)

    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        obs.error(f"AlphaVantage TIME_SERIES_WEEKLY {ticker}", exc)
        print(f"[market_data] AlphaVantage request failed for {ticker}: {exc}")
        return None

    weekly_series = data.get("Weekly Time Series")
    if not weekly_series:
        if "Information" in data:
            msg = data["Information"]
            obs.api_response(f"AlphaVantage — {ticker}", "rate-limited", msg)
            print(f"[market_data] AlphaVantage rate-limited: {msg}")
        elif "Note" in data:
            obs.api_response(f"AlphaVantage — {ticker}", "note", data["Note"])
            print(f"[market_data] AlphaVantage note: {data['Note']}")
        else:
            obs.api_response(f"AlphaVantage — {ticker}", "unexpected", str(list(data.keys())))
            print(f"[market_data] Unexpected AlphaVantage response for {ticker}: {list(data.keys())}")
        return None

    # Most-recent two weekly entries
    dates = sorted(weekly_series.keys(), reverse=True)
    if len(dates) < 2:
        print(f"[market_data] Not enough weekly data for {ticker}")
        return None

    latest = weekly_series[dates[0]]
    prior = weekly_series[dates[1]]

    close = float(latest["4. close"])
    prev_close = float(prior["4. close"])
    change_pct = round((close - prev_close) / prev_close * 100, 2)
    volume = int(latest["5. volume"])

    result = {
        "close": close,
        "prev_close": prev_close,
        "change_pct": change_pct,
        "volume": volume,
        "as_of": dates[0],
    }

    obs.api_response(
        f"AlphaVantage — {ticker}",
        "200 OK",
        f"close={close}, prev_close={prev_close}, change_pct={change_pct}%, as_of={dates[0]}",
    )
    return result
