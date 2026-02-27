"""
State definition for the Market Reporter agent.
"""
from typing import TypedDict


class MarketReporterState(TypedDict, total=False):
    news_articles: list[dict]
    market_prices: dict
    macro_data: dict
    report: dict  # final structured output, populated by the synthesize node
