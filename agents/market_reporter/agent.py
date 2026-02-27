"""
Market Reporter agent — LangGraph StateGraph assembly.
"""
from langgraph.graph import StateGraph, START, END

from agents.market_reporter.state import MarketReporterState
from agents.market_reporter.nodes import (
    fetch_news_node,
    fetch_market_data_node,
    fetch_macro_node,
    synthesize_node,
)


def build_market_reporter_graph():
    """Assemble and compile the Market Reporter StateGraph."""
    graph = StateGraph(MarketReporterState)

    # Register nodes
    graph.add_node("fetch_news", fetch_news_node)
    graph.add_node("fetch_market_data", fetch_market_data_node)
    graph.add_node("fetch_macro", fetch_macro_node)
    graph.add_node("synthesize", synthesize_node)

    # Sequential edges: START → fetch_news → fetch_market_data → fetch_macro → synthesize → END
    graph.add_edge(START, "fetch_news")
    graph.add_edge("fetch_news", "fetch_market_data")
    graph.add_edge("fetch_market_data", "fetch_macro")
    graph.add_edge("fetch_macro", "synthesize")
    graph.add_edge("synthesize", END)

    return graph.compile()


# Singleton compiled graph — import this in main.py
market_reporter_graph = build_market_reporter_graph()
