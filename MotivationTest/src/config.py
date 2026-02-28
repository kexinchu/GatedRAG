from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal


ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.yaml"
OUTPUT_DIR = ROOT_DIR / "outputs"
LOG_DIR = OUTPUT_DIR / "logs"
FIG_DIR = OUTPUT_DIR / "figures"


LOG_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)


DatasetName = Literal["hotpotqa", "fever", "toy"]
TestName = Literal["mot1", "mot2", "mot3"]
WritePolicyName = Literal["write_nothing", "always_write", "litegate"]
LLMBackendName = Literal["auto", "local", "openai"]


@dataclass
class LLMConfig:
    """LLM 配置，从 config.yaml 的 llm 段读取；未配置的项为 None 或默认值。"""

    # 本地 Qwen 等服务（OpenAI 兼容 API，如 vLLM / 自建）
    local_base_url: str | None = None  # e.g. http://localhost:8000/v1
    local_model: str | None = None     # e.g. Qwen2.5-4B-Instruct 或服务端模型名

    # 在线 OpenAI 兼容 API（OpenAI / 代理）
    openai_api_key: str | None = None
    openai_base_url: str | None = None  # 可选，代理时填写
    openai_model: str | None = None     # e.g. gpt-4o-mini


@dataclass
class LiteGateConfig:
    use_phase: bool = True
    use_conflict: bool = True
    use_ttl: bool = True


@dataclass
class ExperimentConfig:
    test: TestName
    dataset: DatasetName = "hotpotqa"
    num_episodes: int = 50
    max_turns: int = 5
    seed: int = 42

    llm_backend: LLMBackendName = "auto"

    write_policy: WritePolicyName = "litegate"
    litegate: LiteGateConfig = LiteGateConfig()

    # For MotTest-2 / MotTest-3
    inject_turn: int | None = None
    update_turn: int | None = None


def load_llm_config() -> LLMConfig:
    """从 config.yaml 读取 llm 配置；文件不存在或缺少字段时使用默认值。"""
    defaults = LLMConfig(
        local_base_url="http://localhost:8000/v1",
        local_model="Qwen2.5-4B-Instruct",
        openai_api_key=None,
        openai_base_url=None,
        openai_model="gpt-4o-mini",
    )
    if not CONFIG_PATH.exists():
        return defaults
    try:
        import yaml
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            data: dict[str, Any] = yaml.safe_load(f) or {}
        llm = data.get("llm") or {}

        def _opt(s: Any) -> str | None:
            if s is None or not isinstance(s, str):
                return None
            return s.strip() or None

        return LLMConfig(
            local_base_url=_opt(llm.get("local_base_url")) or defaults.local_base_url,
            local_model=_opt(llm.get("local_model")) or defaults.local_model,
            openai_api_key=_opt(llm.get("openai_api_key")) or defaults.openai_api_key,
            openai_base_url=_opt(llm.get("openai_base_url")) or defaults.openai_base_url,
            openai_model=_opt(llm.get("openai_model")) or defaults.openai_model,
        )
    except Exception:
        return defaults


def default_experiment(test: TestName, dataset: DatasetName, num_episodes: int) -> ExperimentConfig:
    cfg = ExperimentConfig(test=test, dataset=dataset, num_episodes=num_episodes)

    # Test-specific defaults
    if test == "mot1":
        cfg.max_turns = 5
    elif test == "mot2":
        cfg.max_turns = 5
        cfg.inject_turn = 3
    elif test == "mot3":
        cfg.max_turns = 6
        cfg.inject_turn = 2
        cfg.update_turn = 4

    return cfg


