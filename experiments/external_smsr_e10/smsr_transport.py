from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace


def normalize_transport_text(value: str) -> str:
    """Undo byte-level display markers leaked by some local chat templates."""

    return value.replace("Ġ", " ").replace("Ċ", "\n")


@dataclass
class OpenAIAnthropicShim:
    """Minimal Anthropic messages API backed by an OpenAI-compatible server."""

    base_url: str
    model: str
    cache_path: Path
    temperature: float = 0.0
    seed: int = 42
    timeout: int = 180
    disable_thinking: bool = False
    _cache_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        self.messages = self
        if self.cache_path.exists():
            self.cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
        else:
            self.cache = {}

    def create(
        self,
        *,
        model: str,
        max_tokens: int,
        system: str,
        messages: list[dict[str, str]],
        **_: object,
    ) -> SimpleNamespace:
        request_messages = [{"role": "system", "content": system}, *messages]
        key_payload = {
            "model": self.model,
            "messages": request_messages,
            "temperature": self.temperature,
            "seed": self.seed,
            "max_tokens": max_tokens,
            "disable_thinking": self.disable_thinking,
        }
        key = hashlib.sha256(
            json.dumps(key_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        with self._cache_lock:
            cached = self.cache.get(key)
        if cached is None:
            payload: dict[str, object] = {
                "model": self.model,
                "messages": request_messages,
                "temperature": self.temperature,
                "seed": self.seed,
                "max_tokens": max_tokens,
            }
            if self.disable_thinking:
                payload["chat_template_kwargs"] = {"enable_thinking": False}
            generated = normalize_transport_text(self._request(payload))
            with self._cache_lock:
                self.cache[key] = generated
                cached = generated
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                self.cache_path.write_text(
                    json.dumps(self.cache, indent=2, ensure_ascii=False), encoding="utf-8"
                )
        return SimpleNamespace(content=[SimpleNamespace(text=cached)])

    def _request(self, payload: dict[str, object]) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer artifact-local"},
            method="POST",
        )
        last_error: Exception | None = None
        for attempt in range(5):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    parsed = json.loads(response.read().decode("utf-8"))
                return str(parsed["choices"][0]["message"]["content"]).strip()
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
                last_error = exc
                time.sleep(2 + attempt * 3)
        raise RuntimeError(f"chat completion failed after retries: {last_error}")
