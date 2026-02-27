"""
Report writer — renders the final report dict to a clean markdown file.
Saved to: output/YYYY-MM-DD_week_review.md
"""
import datetime
from pathlib import Path

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)


def save_report(report: dict) -> Path:
    """Render report dict to markdown and save it. Returns the file path."""
    week = report.get("week", datetime.date.today().isoformat())
    # Use the start date of the week for the filename
    date_part = week.split(" ")[0] if " " in week else week.split("to")[0].strip()
    path = OUTPUT_DIR / f"{date_part}_week_review.md"
    path.write_text(_render(report), encoding="utf-8")
    print(f"[report_writer] Report saved → {path}")
    return path


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def _fmt(val) -> str:
    if val is None:
        return "N/A"
    try:
        return str(round(float(val), 2))
    except (TypeError, ValueError):
        return str(val)


def _render(r: dict) -> str:
    lines: list[str] = []

    # ── Header ────────────────────────────────────────────────────────
    sentiment = r.get("sentiment", "n/a").capitalize()
    sentiment_emoji = {"Bullish": "🟢", "Bearish": "🔴", "Mixed": "🟡"}.get(sentiment, "⚪")

    lines += [
        f"# Week in Review: {r.get('week', 'N/A')}",
        "",
        f"> {r.get('headline', '')}",
        "",
        f"**Sentiment:** {sentiment_emoji} {sentiment} &nbsp;|&nbsp; "
        f"**Generated:** {r.get('generated_at', 'N/A')}",
        "",
        "---",
        "",
    ]

    # ── Narrative ─────────────────────────────────────────────────────
    lines += [
        "## Market Narrative",
        "",
        r.get("narrative", ""),
        "",
        "---",
        "",
    ]

    # ── Key Movers ────────────────────────────────────────────────────
    lines += [
        "## Key Movers",
        "",
        "| Ticker | Change | Direction | Reason |",
        "|:------:|:------:|:---------:|--------|",
    ]
    for m in r.get("key_movers", []):
        pct = m.get("change_pct", 0) or 0
        sign = "+" if pct > 0 else ""
        direction = (m.get("direction") or "").capitalize()
        arrow = "▲" if direction == "Up" else ("▼" if direction == "Down" else "→")
        lines.append(
            f"| **{m.get('ticker', '')}** | `{sign}{pct}%` "
            f"| {arrow} {direction} | {m.get('reason', '')} |"
        )
    lines += ["", "---", ""]

    # ── Macro Context ─────────────────────────────────────────────────
    macro = r.get("macro_context", {})
    lines += [
        "## Macro Context",
        "",
        "| Indicator | Value |",
        "|-----------|------:|",
        f"| 🏦 Fed Funds Rate | **{_fmt(macro.get('fed_funds_rate'))}%** |",
        f"| 📈 10-Year Treasury Yield | **{_fmt(macro.get('treasury_10yr'))}%** |",
        f"| 💹 CPI YoY Inflation | **{_fmt(macro.get('cpi_yoy'))}%** |",
        f"| 👷 Unemployment Rate | **{_fmt(macro.get('unemployment'))}%** |",
        "",
        "---",
        "",
    ]

    # ── Top Stories ───────────────────────────────────────────────────
    stories = r.get("top_stories", [])
    lines += [f"## Top Stories ({len(stories)})", ""]
    for i, story in enumerate(stories, 1):
        lines += [
            f"### {i}. {story.get('title', '')}",
            f"**{story.get('source', '')}** &nbsp;·&nbsp; *{story.get('published', '')}*",
            "",
            story.get("summary", ""),
            "",
        ]
        if url := story.get("url"):
            lines += [f"[Read more →]({url})", ""]

    return "\n".join(lines)
