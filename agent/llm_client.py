"""Minimal OpenAI-compatible chat-completions client using the standard library."""

import json
import os
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

load_dotenv()

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen3:8b"
LOCAL_OLLAMA_API_KEY = "ollama"


class LLMClientError(RuntimeError):
    """Raised when the model cannot be called or returns an invalid response."""


class OpenAICompatibleClient:
    """Call Ollama's local server through its OpenAI-compatible endpoint."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY") or LOCAL_OLLAMA_API_KEY
        self.base_url = (
            base_url or os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL
        ).rstrip("/")
        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODEL
        self.timeout = timeout

    def create_chat_completion(
        self,
        messages: list[dict[str, str]],
        tools: list[dict[str, object]],
    ) -> Mapping[str, object]:
        """Send one tool-capable chat completion request."""
        if not self.model:
            raise LLMClientError("LLM_MODEL is not configured.")

        payload = self.build_payload(messages, tools)
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LLMClientError(
                f"LLM request failed with HTTP {exc.code}: {detail}"
            ) from exc
        except URLError as exc:
            raise LLMClientError(f"LLM request failed: {exc.reason}") from exc

        try:
            result = json.loads(body)
        except json.JSONDecodeError as exc:
            raise LLMClientError("LLM returned invalid JSON.") from exc
        if not isinstance(result, dict):
            raise LLMClientError("LLM response must be a JSON object.")
        return result

    def build_payload(
        self,
        messages: list[dict[str, str]],
        tools: list[dict[str, object]],
    ) -> dict[str, object]:
        """Build the Chat Completions payload used by the OpenAI API."""
        payload: dict[str, object] = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "stream": False,
            "temperature": 0,
        }
        return payload
