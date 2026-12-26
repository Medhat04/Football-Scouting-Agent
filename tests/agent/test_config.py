"""Config and prompt construction; secrets never leak."""

from __future__ import annotations

import pytest

from scoutai.agent import AgentConfigError, build_prompt, load_agent_config, require_api_key


def test_load_config_reads_env_and_hides_key() -> None:
    config = load_agent_config(env_file=None, environ={"GEMINI_API_KEY": "secret-value", "GEMINI_MODEL": "test-model"})
    assert config.model == "test-model"
    assert config.api_key == "secret-value"
    assert "secret-value" not in str(config.describe())
    assert "secret-value" not in repr(config)
    assert require_api_key(config) == "secret-value"


def test_missing_key_raises_clear_error() -> None:
    with pytest.raises(AgentConfigError) as error:
        require_api_key(load_agent_config(env_file=None, environ={}))
    assert "GEMINI_API_KEY" in str(error.value)


def test_load_config_from_dotenv_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=from-file\n", encoding="utf-8")
    config = load_agent_config(env_file=env_file, environ={})
    assert config.api_key == "from-file"
    assert config.model


def test_build_prompt_grounds_numbers_and_strict_mode() -> None:
    payload = {"players": [{"player_name": "Striker 01", "score": 96.0}]}
    prompt = build_prompt("مين أحسن مهاجم؟", "men_club_2015_16", "rank_role", payload, [{"title": "Roles", "text": "ST"}])
    assert "TOOL OUTPUT" in prompt
    assert "96.0" in prompt
    assert "Do not compute" in prompt
    strict = build_prompt("مين أحسن مهاجم؟", "men_club_2015_16", "rank_role", payload, [], strict=True)
    assert "NO numbers at all" in strict
