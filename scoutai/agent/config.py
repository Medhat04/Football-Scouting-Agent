"""Settings for the Gemini-backed agent; secrets are read from ``.env`` only."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class AgentConfigError(ValueError):
    """Raised when the agent cannot be configured safely."""


@dataclass(frozen=True)
class AgentConfig:
    model: str = DEFAULT_MODEL
    api_key: str = field(default="", repr=False)
    temperature: float = 0.0
    max_output_tokens: int = 800
    knowledge_top_k: int = 3
    verify_retries: int = 1

    def describe(self) -> dict[str, object]:
        """Public configuration summary; never exposes the API key."""
        return {
            "model": self.model,
            "api_key_present": bool(self.api_key),
            "temperature": self.temperature,
            "max_output_tokens": self.max_output_tokens,
            "knowledge_top_k": self.knowledge_top_k,
            "verify_retries": self.verify_retries,
        }


def load_agent_config(
    env_file: str | Path | None = DEFAULT_ENV_FILE,
    *,
    environ: dict[str, str] | None = None,
) -> AgentConfig:
    """Load ``GEMINI_API_KEY`` from ``.env`` (or an injected environ for tests)."""
    env = dict(os.environ if environ is None else environ)
    if env_file is not None and Path(env_file).is_file():
        # Read .env into a local mapping; never mutate os.environ or leak the key.
        try:
            from dotenv import dotenv_values
        except ImportError:
            dotenv_values = None
        if dotenv_values is not None:
            file_values = dotenv_values(Path(env_file))
        else:  # pragma: no cover - fallback if python-dotenv is absent
            file_values = {}
            for line in Path(env_file).read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    name, value = line.split("=", 1)
                    file_values[name.strip()] = value.strip().strip('"').strip("'")
        for name, value in file_values.items():
            if value is not None and name not in env:
                env[name] = value

    api_key = env.get("GEMINI_API_KEY", "").strip()
    model = env.get("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    return AgentConfig(model=model, api_key=api_key)


def require_api_key(config: AgentConfig) -> str:
    if not config.api_key:
        raise AgentConfigError(
            "GEMINI_API_KEY is missing; put a free key from https://aistudio.google.com/apikey "
            "in .env (never commit .env)"
        )
    return config.api_key
