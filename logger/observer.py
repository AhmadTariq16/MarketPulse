"""
MarketPulse Pipeline Observer
==============================
Passive logger — observes and records everything; performs no pipeline actions.

Captures:
  - Node start / end + state deltas
  - Every API call (URL, params stripped of keys) and response summary
  - Full prompt construction (system + user) before LLM invocation
  - LLM input messages and raw output via LangChain callbacks
  - Token usage per LLM call
  - Agent decisions and reasoning notes
  - Errors at any stage

Output: one markdown file per run in  logs/YYYY-MM-DD_HHMMSS_run.md
"""
import json
import datetime
from pathlib import Path
from typing import Any

from langchain_core.callbacks.base import BaseCallbackHandler

LOGS_DIR = Path("logs")
LOGS_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# LangChain callback shim
# ---------------------------------------------------------------------------

class _LangChainCallbackHandler(BaseCallbackHandler):
    """Forwards LangChain/LangGraph LLM events to PipelineObserver."""

    def __init__(self, observer: "PipelineObserver") -> None:
        super().__init__()
        self.obs = observer

    # Chat models (ChatOpenAI) fire on_chat_model_start, not on_llm_start
    def on_chat_model_start(
        self, serialized: dict, messages: list, **kwargs: Any
    ) -> None:
        model = (serialized.get("kwargs") or {}).get("model_name", "unknown")
        self.obs._write(f"### [{self.obs._ts()}] LLM CALL — `{model}`\n")
        self.obs._write("**Messages sent to LLM:**\n")
        for msg_list in messages:
            for msg in msg_list:
                role = type(msg).__name__.replace("Message", "")
                content = (
                    msg.content
                    if isinstance(msg.content, str)
                    else json.dumps(msg.content, indent=2)
                )
                self.obs._write(f"\n**[{role}]**\n```\n{content}\n```\n")

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        text = ""
        usage: dict = {}
        if response.generations:
            gen = response.generations[0][0]
            text = getattr(gen, "text", None) or getattr(
                getattr(gen, "message", None), "content", ""
            )
        if response.llm_output:
            usage = response.llm_output.get("token_usage", {})

        self.obs._write(
            f"### [{self.obs._ts()}] LLM RESPONSE\n\n"
            f"- **Token usage:** `{usage}`\n\n"
            f"**Raw output:**\n```\n{text}\n```\n"
        )

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        self.obs._write(
            f"### [{self.obs._ts()}] LLM ERROR\n```\n{type(error).__name__}: {error}\n```\n"
        )


# ---------------------------------------------------------------------------
# Main observer class
# ---------------------------------------------------------------------------

class PipelineObserver:
    """
    Central passive observer for the MarketPulse pipeline.
    Import get_observer() anywhere in the codebase to log events.
    """

    def __init__(self) -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
        self.log_path = LOGS_DIR / f"{ts}_run.md"
        self.callback_handler = _LangChainCallbackHandler(self)
        self._start = datetime.datetime.now()

        self._write(
            f"# MarketPulse Pipeline Observer Log\n\n"
            f"**Run started:** {self._start.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"---\n"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ts(self) -> str:
        return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]

    def _write(self, text: str) -> None:
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(text + "\n")

    # ------------------------------------------------------------------
    # Public logging API
    # ------------------------------------------------------------------

    def node_start(self, name: str) -> None:
        self._write(f"\n## [{self._ts()}] NODE START — `{name}`\n")

    def node_end(self, name: str, state_update: dict) -> None:
        summary: dict = {}
        for k, v in state_update.items():
            if isinstance(v, list):
                summary[k] = f"list({len(v)} items)"
            elif isinstance(v, dict):
                summary[k] = f"dict(keys={list(v.keys())})"
            else:
                summary[k] = str(v)[:200]

        self._write(
            f"## [{self._ts()}] NODE END — `{name}`\n\n"
            f"**State update:**\n"
            f"```json\n{json.dumps(summary, indent=2)}\n```\n\n"
            f"---\n"
        )

    def api_call(self, source: str, url: str, params: dict) -> None:
        # Redact any key that looks like an API key
        safe = {
            k: ("***" if any(s in k.lower() for s in ("key", "apikey", "token", "secret")) else v)
            for k, v in params.items()
        }
        self._write(
            f"### [{self._ts()}] API CALL — **{source}**\n"
            f"- **URL:** `{url}`\n"
            f"- **Params:** `{safe}`\n"
        )

    def api_response(self, source: str, status: str, summary: str) -> None:
        self._write(
            f"### [{self._ts()}] API RESPONSE — **{source}**\n"
            f"- **Status:** {status}\n"
            f"- **Summary:** {summary}\n"
        )

    def api_data(self, source: str, data: Any) -> None:
        """Log a sample of the raw data returned by an API call."""
        text = (
            json.dumps(data, indent=2, default=str)
            if isinstance(data, (dict, list))
            else str(data)
        )
        # Truncate very large payloads
        if len(text) > 3000:
            text = text[:3000] + "\n... [truncated]"
        self._write(
            f"### [{self._ts()}] API DATA — **{source}**\n"
            f"```json\n{text}\n```\n"
        )

    def prompt(self, system: str, user: str) -> None:
        """Log the full prompt before it is sent to the LLM."""
        self._write(
            f"### [{self._ts()}] PROMPT CONSTRUCTED\n\n"
            f"<details><summary>▶ System Prompt ({len(system):,} chars)</summary>\n\n"
            f"```\n{system}\n```\n\n</details>\n\n"
            f"<details><summary>▶ User Prompt ({len(user):,} chars)</summary>\n\n"
            f"```\n{user}\n```\n\n</details>\n"
        )

    def state_snapshot(self, label: str, data: Any) -> None:
        text = (
            json.dumps(data, indent=2, default=str)
            if isinstance(data, (dict, list))
            else str(data)
        )
        if len(text) > 4000:
            text = text[:4000] + "\n... [truncated]"
        self._write(
            f"### [{self._ts()}] STATE SNAPSHOT — {label}\n"
            f"```json\n{text}\n```\n"
        )

    def decision(self, label: str, detail: str) -> None:
        """Log an agent decision or reasoning note."""
        self._write(f"### [{self._ts()}] DECISION — {label}\n\n{detail}\n")

    def error(self, context: str, exc: Exception) -> None:
        self._write(
            f"### [{self._ts()}] ERROR — {context}\n"
            f"```\n{type(exc).__name__}: {exc}\n```\n"
        )

    def finalize(self) -> None:
        duration = (datetime.datetime.now() - self._start).total_seconds()
        self._write(
            f"\n---\n\n## Run Complete\n\n"
            f"- **Total duration:** {duration:.1f}s\n"
            f"- **Log file:** `{self.log_path}`\n"
        )
        print(f"[observer] Full run log → {self.log_path}")


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_instance: PipelineObserver | None = None


def init_observer() -> PipelineObserver:
    """Call once at startup (in main.py) to create the observer for this run."""
    global _instance
    _instance = PipelineObserver()
    return _instance


def get_observer() -> PipelineObserver:
    """Retrieve the active observer from anywhere in the codebase."""
    global _instance
    if _instance is None:
        _instance = PipelineObserver()
    return _instance
