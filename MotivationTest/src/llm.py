from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

try:
    import tiktoken
except Exception:
    tiktoken = None  # type: ignore

try:
    from openai import OpenAI
except Exception:
    OpenAI = None  # type: ignore

from .config import LLMBackendName, load_llm_config


class LLM(Protocol):
    def generate(self, prompt: str, max_new_tokens: int = 128) -> str: ...

    def token_count(self, text: str) -> int: ...


@dataclass
class LocalAPILLM:
    """本地 OpenAI 兼容 API（如 8000 端口 Qwen-4B / vLLM）。"""

    base_url: str
    model: str

    def __post_init__(self) -> None:
        if OpenAI is None:
            raise RuntimeError("openai 未安装，无法使用 LocalAPILLM。")
        self._client = OpenAI(base_url=self.base_url.rstrip("/"), api_key="not-needed")

    def generate(self, prompt: str, max_new_tokens: int = 128) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_new_tokens,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:
            raise RuntimeError(f"本地 API 调用失败 ({self.base_url}): {e}") from e

    def token_count(self, text: str) -> int:
        return _fallback_token_count(text)


@dataclass
class OpenAILLM:
    """在线 OpenAI 兼容 API（OpenAI 或代理）。"""

    api_key: str
    model: str
    base_url: str | None = None

    def __post_init__(self) -> None:
        if OpenAI is None:
            raise RuntimeError("openai 未安装，无法使用 OpenAILLM。")
        kwargs = {"api_key": self.api_key}
        if self.base_url:
            kwargs["base_url"] = self.base_url.rstrip("/")
        self._client = OpenAI(**kwargs)

    def generate(self, prompt: str, max_new_tokens: int = 128) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_new_tokens,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:
            raise RuntimeError(f"OpenAI API 调用失败: {e}") from e

    def token_count(self, text: str) -> int:
        return openai_token_count(text, self.model)


def _fallback_token_count(text: str) -> int:
    if tiktoken:
        try:
            enc = tiktoken.get_encoding("cl100k_base")
            return len(enc.encode(text))
        except Exception:
            pass
    return max(1, len(text.strip().split()))


def create_llm(backend: LLMBackendName = "auto") -> LLM:
    """
    优先使用本地 8000 端口 Qwen-4B（config.yaml 中 local_*）；
    其次使用在线 GPT API（config.yaml 中 openai_* 或环境变量 OPENAI_API_KEY）。
    不再提供 Mock / HF 等后端；若本地与在线均不可用则抛出异常。
    """
    cfg = load_llm_config()

    # 仅用本地
    if backend == "local":
        if not cfg.local_base_url or not cfg.local_model:
            raise RuntimeError("config.yaml 中未配置 llm.local_base_url / llm.local_model。")
        return LocalAPILLM(base_url=cfg.local_base_url, model=cfg.local_model)

    # 仅用在线 API
    if backend == "openai":
        key = cfg.openai_api_key or os.environ.get("OPENAI_API_KEY")
        if not key or not cfg.openai_model:
            raise RuntimeError("config.yaml 或环境变量中未配置 openai_api_key / openai_model。")
        return OpenAILLM(api_key=key, model=cfg.openai_model, base_url=cfg.openai_base_url)

    # auto：先本地 8000，再在线 GPT；都不行则报错
    if cfg.local_base_url and cfg.local_model:
        try:
            return LocalAPILLM(base_url=cfg.local_base_url, model=cfg.local_model)
        except Exception as exc:
            print(f"[WARN] 本地 API 不可用 ({exc!r})，尝试在线 API。")
    key = cfg.openai_api_key or os.environ.get("OPENAI_API_KEY")
    if key and cfg.openai_model:
        try:
            return OpenAILLM(api_key=key, model=cfg.openai_model, base_url=cfg.openai_base_url)
        except Exception as exc:
            raise RuntimeError(
                "本地 Qwen 与在线 GPT API 均不可用；请检查 config.yaml 与网络，或先启动本地 8000 服务。"
            ) from exc
    raise RuntimeError(
        "config.yaml 中未配置 llm.openai_api_key（或环境变量 OPENAI_API_KEY），且本地服务不可用。"
    )


def openai_token_count(text: str, model: str = "gpt-4o-mini") -> int:
    if tiktoken is None:
        return max(1, len(text.strip().split()))
    try:
        enc = tiktoken.encoding_for_model(model)
    except Exception:
        enc = tiktoken.get_encoding("cl100k_base")
    return int(len(enc.encode(text)))
