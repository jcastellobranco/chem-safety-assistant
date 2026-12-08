"""Minimal OpenAI-compatible chat client (OpenAI, Ollama, vLLM, LM Studio).

HTTPS is required unless the host is loopback, so a local Ollama works without a key.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # imported lazily so the core runs in a browser without httpx
    import httpx

LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class LLMError(RuntimeError):
    pass


@dataclass
class ChatClient:
    model: str
    base_url: str = "http://localhost:11434/v1"
    api_key: str = ""
    timeout_s: float = 60.0
    transport: httpx.BaseTransport | None = None

    def __post_init__(self):
        parsed = urlsplit(self.base_url)
        if parsed.username or parsed.password or not parsed.hostname:
            raise ValueError("Invalid base URL")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in LOOPBACK):
            raise ValueError("Use HTTPS unless the endpoint is on localhost")
        self.base_url = self.base_url.rstrip("/")

    @classmethod
    def from_env(cls, model: str | None = None, base_url: str | None = None) -> "ChatClient":
        return cls(model or os.getenv("CHEMSAFE_MODEL", "qwen2.5:7b-instruct"),
                   base_url or os.getenv("CHEMSAFE_BASE_URL", "http://localhost:11434/v1"),
                   os.getenv("CHEMSAFE_API_KEY", ""))

    def complete(self, system: str, user: str) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        import httpx

        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            with httpx.Client(timeout=self.timeout_s, transport=self.transport, trust_env=False) as client:
                response = client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError("Model request failed") from exc
