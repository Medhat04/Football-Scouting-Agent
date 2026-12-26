"""Thin Gemini adapter: one prompt in, one text answer out.

The adapter deliberately has no tool definitions and no numeric logic. All
numbers the model is allowed to mention are handed to it inside the prompt as
tool output, and the workflow verifies the answer before returning it.
"""

from __future__ import annotations

from typing import Protocol

from scoutai.agent.config import AgentConfig, require_api_key


class LLMError(RuntimeError):
    """Raised when the language model is unavailable or returns no text."""


class TextGenerator(Protocol):
    def generate(self, prompt: str) -> str: ...


class GeminiClient:
    """Calls Google Gemini through ``google-genai`` with a free-tier friendly config."""

    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        require_api_key(config)

    def generate(self, prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as error:  # pragma: no cover - only if dependency missing
            raise LLMError("google-genai is not installed; run `make install`") from error

        try:
            client = genai.Client(api_key=self.config.api_key)
            response = client.models.generate_content(
                model=self.config.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=self.config.temperature,
                    max_output_tokens=self.config.max_output_tokens,
                ),
            )
        except Exception as error:
            raise LLMError(f"Gemini request failed: {type(error).__name__}: {error}") from error

        text = getattr(response, "text", None)
        if not text or not text.strip():
            raise LLMError("Gemini returned an empty answer")
        return text.strip()


def build_prompt(
    question: str,
    pool: str,
    tool_name: str,
    tool_result: dict,
    knowledge: list[dict],
    *,
    strict: bool = False,
) -> str:
    """Build a grounded prompt that forbids any number not in the tool output."""
    import json

    knowledge_text = "\n\n".join(
        f"## {chunk['title']}\n{chunk['text']}" for chunk in knowledge
    )
    extra_rule = (
        "STRICT: Write one short paragraph in Egyptian Arabic with NO numbers at all, "
        "only names and qualitative descriptions."
        if strict
        else (
            "Write a short scouting report in simple Egyptian Arabic. "
            "You may use ONLY numbers that appear verbatim in the TOOL OUTPUT below "
            "(rounding to 2 decimal places is allowed). Do not compute, estimate or "
            "invent any number, player, team, age or metric. State the pool, role and "
            "the 900-minute rule. Include any warnings from the tool output. "
            "If a number is unknown, say it is unknown."
        )
    )
    return (
        "You are a football scouting report writer. You do not do arithmetic and you "
        "never invent facts.\n\n"
        f"{extra_rule}\n\n"
        f"QUESTION: {question}\n"
        f"ACTIVE POOL: {pool}\n"
        f"TOOL CALLED: {tool_name}\n\n"
        "QUALITATIVE KNOWLEDGE (definitions and limits only, NO player numbers):\n"
        f"{knowledge_text}\n\n"
        "TOOL OUTPUT (the ONLY source of player names and numbers):\n"
        f"{json.dumps(tool_result, ensure_ascii=False, indent=2)}\n\n"
        "REPORT:"
    )
