"""
LangGraph node functions for the Market Reporter agent.
Each node receives the current state and returns a partial state dict.
"""
import json
import datetime

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from config import Config
from tools.news_fetcher import fetch_news, get_week_start
from tools.market_data import fetch_market_prices
from tools.macro_fetcher import fetch_macro_data
from agents.market_reporter.state import MarketReporterState
from logger.observer import get_observer


# ---------------------------------------------------------------------------
# Node 1 — fetch news
# ---------------------------------------------------------------------------

def fetch_news_node(state: MarketReporterState) -> dict:
    obs = get_observer()
    obs.node_start("fetch_news_node")
    print("[node] fetch_news_node running…")

    articles = fetch_news()

    print(f"[node] fetch_news_node: got {len(articles)} articles")
    result = {"news_articles": articles}
    obs.node_end("fetch_news_node", result)
    return result


# ---------------------------------------------------------------------------
# Node 2 — fetch market prices
# ---------------------------------------------------------------------------

def fetch_market_data_node(state: MarketReporterState) -> dict:
    obs = get_observer()
    obs.node_start("fetch_market_data_node")
    print("[node] fetch_market_data_node running…")

    prices = fetch_market_prices()

    print(f"[node] fetch_market_data_node: got data for tickers: {list(prices.keys())}")
    result = {"market_prices": prices}
    obs.node_end("fetch_market_data_node", result)
    return result


# ---------------------------------------------------------------------------
# Node 3 — fetch macro data
# ---------------------------------------------------------------------------

def fetch_macro_node(state: MarketReporterState) -> dict:
    obs = get_observer()
    obs.node_start("fetch_macro_node")
    print("[node] fetch_macro_node running…")

    macro = fetch_macro_data()

    print(f"[node] fetch_macro_node: {macro}")
    result = {"macro_data": macro}
    obs.node_end("fetch_macro_node", result)
    return result


# ---------------------------------------------------------------------------
# Node 4 — synthesize (LLM call)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a senior financial journalist writing a concise "Week in Review" for an institutional audience.

You will receive raw market data: news headlines, weekly price performance for major ETFs, and macroeconomic indicators.

Your task is to synthesize this into a structured JSON object matching EXACTLY this schema:

{
  "week": "<YYYY-MM-DD to YYYY-MM-DD>",
  "headline": "<single sentence market summary>",
  "narrative": "<3-4 paragraphs: what moved markets, why, and what it means going forward>",
  "key_movers": [
    {"ticker": "<str>", "change_pct": <float>, "direction": "<up|down|flat>", "reason": "<1-2 sentence explanation>"}
  ],
  "macro_context": {
    "fed_funds_rate": <float or null>,
    "treasury_10yr": <float or null>,
    "cpi_yoy": <float or null>,
    "unemployment": <float or null>
  },
  "top_stories": [
    {"title": "<str>", "source": "<str>", "summary": "<str>", "url": "<str>", "published": "<str>"}
  ],
  "sentiment": "<bullish|bearish|mixed>",
  "generated_at": "<ISO 8601 timestamp>"
}

Rules:
- key_movers: ONLY include ETFs for which actual price data appears in the MARKET PRICES section. Do NOT invent or estimate data for tickers not listed. Infer "direction" from sign of change_pct.
- top_stories: You MUST return EXACTLY 20 entries. Pick the 20 most market-relevant headlines from the provided articles. Prefer articles published this week. Include the real title, source, summary, url, and published fields exactly as provided — do not rewrite them.
- narrative: explain the WHY behind moves, link macro to equity action, identify the dominant regime. Only reference tickers for which you have real data.
- sentiment: assess the overall weekly tone from all data
- cpi_yoy in macro_context: this is already a year-over-year % change (e.g. 3.1 means 3.1% YoY). Report it as-is.
- Return ONLY valid JSON — no markdown fences, no extra commentary"""


def synthesize_node(state: MarketReporterState) -> dict:
    obs = get_observer()
    obs.node_start("synthesize_node")
    print("[node] synthesize_node running…")

    news_articles = state.get("news_articles", [])
    market_prices = state.get("market_prices", {})
    macro_data = state.get("macro_data", {})

    # Log full incoming state for the synthesis step
    obs.state_snapshot("synthesize_node — incoming news_articles", news_articles)
    obs.state_snapshot("synthesize_node — incoming market_prices", market_prices)
    obs.state_snapshot("synthesize_node — incoming macro_data", macro_data)

    today = datetime.date.today()
    week_start = get_week_start()

    # Identify tickers with no data so the LLM doesn't hallucinate
    missing_tickers = [t for t in Config.NEWS_TICKERS if t not in market_prices]
    missing_note = ""
    if missing_tickers:
        missing_note = (
            f"\nNOTE: Price data is UNAVAILABLE for: {', '.join(missing_tickers)}. "
            "Do NOT include these in key_movers or reference their performance in the narrative.\n"
        )
        obs.decision(
            "Missing ticker data",
            f"No price data for: {missing_tickers}. LLM instructed not to hallucinate these.",
        )

    # Build the user prompt
    user_content = f"""Today's date: {today.isoformat()}
Week tracked: {week_start.isoformat()} (Monday) to {today.isoformat()} (today)
{missing_note}
=== MARKET PRICES (weekly % change) ===
{json.dumps(market_prices, indent=2)}

=== MACRO INDICATORS (latest FRED data) ===
Note: cpi_yoy is already a year-over-year % change value (e.g. 3.1 = 3.1% YoY inflation).
{json.dumps(macro_data, indent=2)}

=== NEWS ARTICLES (all from this week + recent overflow, up to 50) ===
{json.dumps(news_articles, indent=2)}

Please produce the Week in Review JSON now."""

    # Log the full prompt before sending to LLM
    obs.prompt(SYSTEM_PROMPT, user_content)

    llm = ChatOpenAI(
        model=Config.MODEL_NAME,
        temperature=Config.TEMPERATURE,
        max_tokens=16384,
        api_key=Config.OPENAI_API_KEY,
        callbacks=[obs.callback_handler],  # captures LLM input/output automatically
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_content),
    ]

    print("[node] synthesize_node: calling LLM…")
    response = llm.invoke(messages)
    raw = response.content.strip()

    # Strip markdown fences if the model added them despite instructions
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.rsplit("```", 1)[0].strip()

    try:
        report = json.loads(raw)
        obs.decision(
            "JSON parse success",
            f"Report parsed successfully. Keys: {list(report.keys())}. "
            f"top_stories count: {len(report.get('top_stories', []))}",
        )
    except json.JSONDecodeError as exc:
        obs.error("synthesize_node JSON parse", exc)
        print(f"[node] synthesize_node: JSON parse error: {exc}")
        print(f"[node] Raw LLM output:\n{raw}")
        report = {"error": "Failed to parse LLM response", "raw": raw}

    print("[node] synthesize_node: done")
    result = {"report": report}
    obs.node_end("synthesize_node", {"report": "generated (see LLM RESPONSE above)"})
    return result
