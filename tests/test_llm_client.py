"""Tests for the local Ollama-compatible LLM client configuration."""

import os
import unittest
from unittest.mock import patch

from agent.llm_client import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LOCAL_OLLAMA_API_KEY,
    OpenAICompatibleClient,
)


class LLMClientTests(unittest.TestCase):
    def test_ollama_local_model_is_the_default(self) -> None:
        with patch.dict(
            os.environ,
            {"LLM_BASE_URL": "", "LLM_MODEL": "", "LLM_API_KEY": ""},
        ):
            client = OpenAICompatibleClient()

        self.assertEqual(client.model, DEFAULT_MODEL)
        self.assertEqual(client.base_url, DEFAULT_BASE_URL)
        self.assertEqual(client.api_key, LOCAL_OLLAMA_API_KEY)

    def test_payload_uses_non_streaming_tool_call_request(self) -> None:
        client = OpenAICompatibleClient(
            api_key="ollama",
            base_url="http://localhost:11434/v1",
            model="qwen3:8b",
        )

        payload = client.build_payload([], [])

        self.assertEqual(payload["model"], "qwen3:8b")
        self.assertEqual(payload["stream"], False)
        self.assertEqual(payload["tool_choice"], "auto")
        self.assertEqual(payload["temperature"], 0)

    def test_environment_configuration_can_override_local_defaults(self) -> None:
        client = OpenAICompatibleClient(
            api_key="custom-key",
            base_url="http://127.0.0.1:1234/v1/",
            model="custom-model",
        )

        self.assertEqual(client.api_key, "custom-key")
        self.assertEqual(client.base_url, "http://127.0.0.1:1234/v1")
        self.assertEqual(client.model, "custom-model")
