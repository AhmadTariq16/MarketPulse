import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # --- OpenAI ---
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    MODEL_NAME = "gpt-4.1-mini"
    TEMPERATURE = 0.7
    MAX_TOKENS = 1024

    # --- Data sources ---
    MBOUM_API_KEY = os.getenv("MBOUM_API_KEY")
    FRED_API_KEY = os.getenv("FRED_API_KEY")
    ALPHAVANTAGE_API_KEY = os.getenv("ALPHAVANTAGE_API_KEY")

    # Tickers used for market data and news queries
    NEWS_TICKERS = ["SPY", "QQQ", "DIA", "IWM"]
