"""Talking to the Claude API (Anthropic), and nothing else. Used only when the owner presses
"Add to knowledge base". The key comes from config.env and is only ever sent to Anthropic, in a header;
it is not put in logs, errors or answers."""

from __future__ import annotations

import time
from typing import Any, Protocol

import httpx

from .config import AiSettings

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class AiError(Exception):
    """Something went wrong reading with the AI. The message is safe to show to the owner."""


class AiClient(Protocol):
    configured: bool
    model: str

    def call(self, *, system: str, content: list[dict[str, Any]], tool: dict[str, Any],
             max_tokens: int = 16000) -> tuple[dict[str, Any], dict[str, int]]:
        """Send one request and return (what the tool was filled in with, {"input_tokens", "output_tokens"})."""
        ...


class ClaudeClient:
    def __init__(self, settings: AiSettings, http: httpx.Client | None = None) -> None:
        self._settings = settings
        self._http = http or httpx.Client(timeout=httpx.Timeout(600.0, connect=15.0))
        self.model = settings.model

    @property
    def configured(self) -> bool:
        return self._settings.configured

    def call(self, *, system: str, content: list[dict[str, Any]], tool: dict[str, Any],
             max_tokens: int = 16000) -> tuple[dict[str, Any], dict[str, int]]:
        if not self.configured:
            raise AiError("The Claude API key isn't set. Add OWLMATE_ANTHROPIC_KEY to desktop/config.env.")
        body = {
            "model": self._settings.model, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": content}],
            "tools": [tool], "tool_choice": {"type": "tool", "name": tool["name"]},
        }
        headers = {"x-api-key": self._settings.api_key, "anthropic-version": API_VERSION, "content-type": "application/json"}
        last = "Anthropic didn't answer."
        for attempt, pause in enumerate((0, 3, 8)):
            if pause:
                time.sleep(pause)
            try:
                res = self._http.post(API_URL, json=body, headers=headers)
            except httpx.HTTPError as exc:
                last = f"Couldn't reach Anthropic ({type(exc).__name__}). Check the internet connection."
                continue
            if res.status_code in (429, 500, 502, 503, 504, 529):
                last = "Anthropic is busy or rate-limiting right now. Try again in a few minutes."
                continue
            if res.status_code in (401, 403):
                raise AiError("Anthropic refused the API key. Check OWLMATE_ANTHROPIC_KEY in desktop/config.env.")
            if res.status_code == 413:
                raise AiError("That is too much to send in one go. Choose fewer pages.")
            if res.status_code != 200:
                try:
                    said = str(res.json().get("error", {}).get("message", ""))[:300]
                except ValueError:
                    said = ""
                raise AiError(f"Anthropic couldn't read that (error {res.status_code}). {said}".strip())
            data = res.json()
            if data.get("stop_reason") == "max_tokens":
                raise AiError("That was too long to read in one go. Choose fewer pages and try again.")
            for block in data.get("content", []):
                if block.get("type") == "tool_use" and isinstance(block.get("input"), dict):
                    usage = data.get("usage") or {}
                    return block["input"], {"input_tokens": int(usage.get("input_tokens", 0)),
                                            "output_tokens": int(usage.get("output_tokens", 0))}
            raise AiError("Anthropic's answer wasn't in the expected form. Try again.")
        raise AiError(last)
