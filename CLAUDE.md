# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Market Pulse** is an AI-powered financial newsletter platform that uses a multi-agent pipeline to research, write, and deliver market analysis emails to subscribers.

## Environment Setup

This project uses a Python virtual environment at `.venv/`. Activate it before running anything:

```bash
# Windows
.venv\Scripts\activate

# Then install dependencies
pip install -r requirements.txt  # (once created)
```

All API keys are loaded from `.env` via `python-dotenv`. Required keys:
- `OPENAI_API_KEY` — OpenAI (currently used in `config.py`)
- `ALPHAVANTAGE_API_KEY` — Market data
- `MBOUM_API_KEY` — Financial data
- `FRED_API_KEY` — Federal Reserve macroeconomic data
- `FINANCEAPIS_API_KEY` — Additional financial data
- `OLLAMA_API_KEY` — Local LLM (optional)

## Architecture

The system is a layered pipeline (see `workflow.txt` for the ASCII diagram):

1. **Admin Dashboard** (planned: Next.js) — content preview, scheduling, subscriber management
2. **Orchestration Layer** (planned: FastAPI + LangGraph/CrewAI) — triggers and coordinates the agent pipeline; entry point is `main.py`
3. **Agentic AI Layer** — specialized agents run in parallel, then feed an editorial pipeline:
   - *Research agents*: Market Reporter, Earnings Analyst, Macro Economist, Sector Strategist, Sentiment Analyst, Watchlist Curator
   - *Editorial agents*: Editor-in-Chief (consolidates research), Visual Storytelling Agent (charts/infographics)
4. **Content Assembly Layer** (planned) — Newsletter Composer, HTML/MJML email templates, chart generator (PNG/SVG)
5. **Publishing & Delivery Layer** (planned: SendGrid/Postmark) — email delivery, subscriber management, analytics

## Current State

The project is in early scaffolding:
- `main.py` — LangGraph `StateGraph` skeleton (imports from `langgraph`, `langchain_anthropic`)
- `config.py` — `Config` class loading env vars; currently targets `gpt-4.1-mini` at `temperature=0.7`
- No `requirements.txt` yet; packages need to be installed and pinned

## Key Design Decisions

- Agent orchestration uses **LangGraph** `StateGraph` with typed state (`TypedDict` + `Annotated` for message accumulation via `operator.add`)
- `config.py` centralizes all model parameters — change `MODEL_NAME` and `TEMPERATURE` there, not scattered in agent files
- The `.gitignore` currently only excludes `.venv/` — add `.env` to it before committing secrets


## Market Reporter Agent

Functional Scope (What It Must Be Able To Do)

1️ Market Move Attribution (The “Why” Engine)
Not just “S&P up 1.2%” — but:
- Identify key price moves:
Indices (S&P, Nasdaq, Dow)
Major sectors
Key stocks
- Attribute causes:
Macro data (CPI, jobs, Fed)
Earnings surprises
Geopolitical events
Policy announcements
Flows/sentiment shifts
- Distinguish:
Primary driver vs secondary noise
Example Output Logic:
“Markets rallied primarily on softer CPI data, which reinforced expectations of a June rate cut, driving bond yields lower and tech stocks higher.”

2️. Cross-Asset Reasoning
The agent should reason across:
Equities
Bonds (yields)
FX
Commodities
Volatility (VIX)

Scope:
Link falling yields → growth stocks up
Oil price → energy stocks
Dollar → exporters/emerging markets

3️. Signal vs Noise Filtering
The agent must:
Ignore trivial news
Prioritize market-moving catalysts
Rank them by impact
Internal Logic:
Weight by:
Price reaction
Volume
Breadth
News prominence
Recency

4️. Temporal Narrative Building
It should create a timeline narrative:
Monday: CPI surprise
Wednesday: Fed speakers walked it back
Friday: Tech earnings drove rally
📌 Scope:
Turn disjoint events into a coherent story arc
5️. Macro & Policy Interpretation
The agent should:
Interpret Fed, ECB, BoJ actions
Translate economic data into market meaning
Not:
“CPI came in at 3.2%”
But:
“The downside surprise in CPI eased fears of sticky inflation and shifted rate-cut expectations forward.”

6️. Earnings Impact Synthesis
It should:
Identify earnings that moved the tape
Explain why they mattered to the broader market
Distinguish:
Company-specific vs sector-wide implications

7️. Market Regime Detection
The agent should classify the environment:
Risk-on / Risk-off
Inflation-driven / growth-driven
Liquidity-driven
This helps shape the tone of the narrative.