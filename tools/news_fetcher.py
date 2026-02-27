"""
News fetcher — multiple free sources, current-week filtering, deduplication.

Sources (no paid keys required beyond what's already in the project):
  1. AlphaVantage NEWS_SENTIMENT API  — financial-specific, uses existing ALPHAVANTAGE_API_KEY
  2. Yahoo Finance RSS                — broad market headlines
  3. MarketWatch RSS                  — top financial stories
  4. CNBC Markets RSS                 — markets-focused feed

ALL articles from the current week (Monday → today) are returned so the LLM
can select the most relevant ones. Older articles are appended as a fallback
tail (capped at 10) in case the week is sparse. Total hard cap: 50 articles.
"""
import datetime
from email.utils import parsedate_to_datetime

import requests
import feedparser

from config import Config
from logger.observer import get_observer

# ---------------------------------------------------------------------------
# RSS source registry  (name, url)
# ---------------------------------------------------------------------------
RSS_SOURCES = [
    (
        "Yahoo Finance",
        "https://feeds.finance.yahoo.com/rss/2.0/headline"
        "?s=^GSPC,^DJI,^IXIC&region=US&lang=en-US",
    ),
    (
        "MarketWatch",
        "https://feeds.marketwatch.com/marketwatch/topstories/",
    ),
    (
        "CNBC Markets",
        "https://search.cnbc.com/rs/search/combinedcms/view.xml"
        "?partnerId=wrss01&id=100003114",
    ),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_week_start() -> datetime.date:
    """Return Monday of the current ISO week."""
    today = datetime.date.today()
    return today - datetime.timedelta(days=today.weekday())


def fetch_news() -> list[dict]:
    """
    Aggregate articles from all sources, deduplicate by URL, and return
    all this-week articles + up to 10 older ones (hard cap: 50 total).
    The LLM downstream selects the top 20 most relevant stories.
    """
    obs = get_observer()
    all_articles: list[dict] = []

    # AlphaVantage NEWS_SENTIMENT (financial-focused, single API call)
    all_articles.extend(_fetch_alphavantage_news())

    # RSS feeds
    for name, url in RSS_SOURCES:
        all_articles.extend(_fetch_rss(name, url))

    # Deduplicate by URL
    seen: set[str] = set()
    unique: list[dict] = []
    for article in all_articles:
        url = article.get("url", "")
        if url and url not in seen:
            seen.add(url)
            unique.append(article)

    week_start = get_week_start()
    this_week = [a for a in unique if _is_on_or_after(a, week_start)]
    older     = [a for a in unique if not _is_on_or_after(a, week_start)]

    # Return ALL this-week articles; pad with older ones only if needed
    result = this_week + older[:10]
    result = result[:50]  # hard cap to keep LLM prompt size reasonable

    summary = (
        f"{len(unique)} unique articles total; "
        f"{len(this_week)} from this week (since {week_start}); "
        f"sending {len(result)} to LLM"
    )
    print(f"[news_fetcher] {summary}")
    obs.decision(
        "News aggregation complete",
        f"- Total fetched: {len(unique)}\n"
        f"- This week (since {week_start}): {len(this_week)}\n"
        f"- Older articles appended: {min(len(older), 10)}\n"
        f"- Sending to LLM: {len(result)}",
    )
    return result


# ---------------------------------------------------------------------------
# AlphaVantage NEWS_SENTIMENT
# ---------------------------------------------------------------------------

def _fetch_alphavantage_news() -> list[dict]:
    obs = get_observer()
    if not Config.ALPHAVANTAGE_API_KEY:
        print("[news_fetcher] ALPHAVANTAGE_API_KEY not set — skipping AV news")
        return []

    url = "https://www.alphavantage.co/query"
    params = {
        "function": "NEWS_SENTIMENT",
        "topics": "financial_markets,economy_macro,economy_monetary,technology",
        "limit": 50,
        "sort": "LATEST",
        "apikey": Config.ALPHAVANTAGE_API_KEY,
    }

    obs.api_call("AlphaVantage NEWS_SENTIMENT", url, params)

    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        obs.error("AlphaVantage NEWS_SENTIMENT", exc)
        print(f"[news_fetcher] AlphaVantage news request failed: {exc}")
        return []

    feed = data.get("feed", [])
    if not feed:
        reason = (
            "rate-limited" if ("Information" in data or "Note" in data)
            else f"empty feed (keys: {list(data.keys())})"
        )
        obs.api_response("AlphaVantage NEWS_SENTIMENT", f"200 but {reason}", "0 articles")
        print(f"[news_fetcher] AlphaVantage news {reason}; skipping")
        return []

    articles = []
    for item in feed:
        articles.append({
            "title": item.get("title", ""),
            "source": item.get("source", "AlphaVantage News"),
            "summary": item.get("summary", ""),
            "url": item.get("url", ""),
            "published": _av_time_to_iso(item.get("time_published", "")),
        })

    obs.api_response(
        "AlphaVantage NEWS_SENTIMENT",
        f"200 OK",
        f"{len(articles)} articles returned",
    )
    obs.api_data("AlphaVantage NEWS_SENTIMENT (sample, first 3)", articles[:3])
    print(f"[news_fetcher] AlphaVantage news: {len(articles)} articles")
    return articles


def _av_time_to_iso(raw: str) -> str:
    """Convert AlphaVantage timestamp '20260226T120000' → '2026-02-26T12:00:00'."""
    if len(raw) == 15 and raw[8] == "T":
        d, t = raw[:8], raw[9:]
        return f"{d[:4]}-{d[4:6]}-{d[6:8]}T{t[:2]}:{t[2:4]}:{t[4:6]}"
    return raw


# ---------------------------------------------------------------------------
# RSS helpers
# ---------------------------------------------------------------------------

def _fetch_rss(source_name: str, url: str) -> list[dict]:
    obs = get_observer()
    obs.api_call(f"RSS — {source_name}", url, {})

    try:
        feed = feedparser.parse(url)
    except Exception as exc:
        obs.error(f"RSS {source_name}", exc)
        print(f"[news_fetcher] RSS parse failed for {source_name}: {exc}")
        return []

    articles = []
    for entry in feed.entries:
        articles.append({
            "title": entry.get("title", ""),
            "source": source_name,
            "summary": entry.get("summary", ""),
            "url": entry.get("link", ""),
            "published": entry.get("published", ""),
        })

    obs.api_response(f"RSS — {source_name}", "parsed", f"{len(articles)} articles")
    obs.api_data(f"RSS — {source_name} (sample, first 3)", articles[:3])
    print(f"[news_fetcher] {source_name} RSS: {len(articles)} articles")
    return articles


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def _is_on_or_after(article: dict, cutoff: datetime.date) -> bool:
    """Return True if the article's published date is >= cutoff."""
    pub = article.get("published", "")
    if not pub:
        return False

    # ISO format (AlphaVantage after normalisation)
    try:
        return datetime.datetime.fromisoformat(pub).date() >= cutoff
    except ValueError:
        pass

    # RFC 2822 format (RSS feeds)
    try:
        return parsedate_to_datetime(pub).date() >= cutoff
    except Exception:
        pass

    return False
