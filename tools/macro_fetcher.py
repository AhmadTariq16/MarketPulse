"""
Macro data fetcher: FRED API for key economic indicators.
"""
import requests
from config import Config
from logger.observer import get_observer

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# Series IDs → friendly names
# CPIAUCSL is handled separately: it's an index level, so we compute YoY % change
FRED_SERIES = {
    "FEDFUNDS": "fed_funds_rate",
    "DGS10": "treasury_10yr",
    "UNRATE": "unemployment",
}


def fetch_macro_data() -> dict:
    """
    Fetch latest FRED observations for key macro indicators.

    Returns:
        {
            "fed_funds_rate": float,
            "treasury_10yr": float,
            "cpi_yoy": float,   # year-over-year % change
            "unemployment": float,
        }
    """
    results = {}
    for series_id, key in FRED_SERIES.items():
        results[key] = _fetch_latest(series_id)

    results["cpi_yoy"] = _fetch_cpi_yoy()

    obs = get_observer()
    obs.state_snapshot("macro_data (final)", results)
    return results


def _fetch_latest(series_id: str) -> float | None:
    """Fetch the most recent observation value for a FRED series."""
    obs = get_observer()
    if not Config.FRED_API_KEY:
        print("[macro_fetcher] FRED_API_KEY not set")
        return None

    params = {
        "series_id": series_id,
        "api_key": Config.FRED_API_KEY,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 2,
    }

    obs.api_call(f"FRED — {series_id}", FRED_BASE_URL, params)

    try:
        resp = requests.get(FRED_BASE_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        obs.error(f"FRED {series_id}", exc)
        print(f"[macro_fetcher] FRED request failed for {series_id}: {exc}")
        return None

    observations = data.get("observations", [])
    if not observations:
        obs.api_response(f"FRED — {series_id}", "200 OK", "no observations returned")
        print(f"[macro_fetcher] No observations returned for {series_id}")
        return None

    # Return the most recent non-null value
    for obs_item in observations:
        raw = obs_item.get("value", ".")
        if raw != ".":
            try:
                value = float(raw)
                obs.api_response(
                    f"FRED — {series_id}",
                    "200 OK",
                    f"latest value = {value} (date: {obs_item.get('date')})",
                )
                return value
            except ValueError:
                continue

    obs.api_response(f"FRED — {series_id}", "200 OK", "all observations were null")
    print(f"[macro_fetcher] All observations were null for {series_id}")
    return None


def _fetch_cpi_yoy() -> float | None:
    """
    Compute CPI year-over-year % change from CPIAUCSL.
    CPIAUCSL is a monthly index level — YoY = (current - 12-months-ago) / 12-months-ago * 100.
    """
    obs = get_observer()
    if not Config.FRED_API_KEY:
        return None

    params = {
        "series_id": "CPIAUCSL",
        "api_key": Config.FRED_API_KEY,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 15,  # extra buffer for missing/unreleased months; need 13 valid values
    }

    obs.api_call("FRED — CPIAUCSL (YoY)", FRED_BASE_URL, params)

    try:
        resp = requests.get(FRED_BASE_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        obs.error("FRED CPIAUCSL", exc)
        print(f"[macro_fetcher] FRED CPI request failed: {exc}")
        return None

    observations = data.get("observations", [])
    values = []
    dates = []
    for obs_item in observations:
        raw = obs_item.get("value", ".")
        if raw != ".":
            try:
                values.append(float(raw))
                dates.append(obs_item.get("date", ""))
            except ValueError:
                pass

    if len(values) < 13:
        obs.api_response(
            "FRED — CPIAUCSL",
            "200 OK",
            f"only {len(values)} valid observations (need 13 for YoY) — returning null",
        )
        print(f"[macro_fetcher] Not enough CPI observations for YoY (got {len(values)})")
        return None

    current = values[0]
    year_ago = values[12]
    yoy = round((current - year_ago) / year_ago * 100, 2)

    obs.api_response(
        "FRED — CPIAUCSL",
        "200 OK",
        f"current={current} ({dates[0]}), year_ago={year_ago} ({dates[12]}), YoY={yoy}%",
    )
    obs.decision(
        "CPI YoY calculation",
        f"Formula: ({current} - {year_ago}) / {year_ago} × 100 = **{yoy}%**",
    )
    return yoy
