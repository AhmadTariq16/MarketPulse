import json
from dotenv import load_dotenv

load_dotenv()

from logger.observer import init_observer
from logger.report_writer import save_report
from agents.market_reporter.agent import market_reporter_graph


def main():
    # Initialize the observer for this run (must happen before any imports that call get_observer)
    obs = init_observer()

    print("=== MarketPulse: Market Reporter Agent ===\n")

    final_state = market_reporter_graph.invoke(
        {},
        config={"callbacks": [obs.callback_handler]},
    )

    report = final_state.get("report", {})

    print("\n=== WEEK IN REVIEW ===\n")
    print(json.dumps(report, indent=2))

    # Save structured markdown report
    if "error" not in report:
        save_report(report)

    # Quick verification summary
    print("\n=== DATA VERIFICATION ===")
    news = final_state.get("news_articles", [])
    prices = final_state.get("market_prices", {})
    macro = final_state.get("macro_data", {})
    print(f"  News articles:  {len(news)}")
    print(f"  Market tickers: {list(prices.keys())}")
    print(f"  Macro keys:     {list(macro.keys())}")

    obs.finalize()


if __name__ == "__main__":
    main()
