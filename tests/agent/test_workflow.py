"""End-to-end workflow tests with a fake LLM; no network and no raw data."""

from __future__ import annotations

import pytest
from fixtures import MEN, WOMEN

from scoutai.agent import AgentConfig, AgentConfigError, AgentWorkflow
from scoutai.tools import ToolContext


class GroundedLLM:
    """Writes a short Arabic narrative using only values present in the prompt."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "STRICT:" in prompt:
            return "أحسن لاعب في المجموعة دي أداءه قوي في المركز، والترتيب معمول داخل نفس البول بس."
        return "اللاعب الأول في الترتيب هو Striker 01 بدرجة 96.0 بعد 1000.0 دقيقة، والحد الأدنى 900 دقيقة."


class InventingLLM:
    def generate(self, prompt: str) -> str:
        return "اللاعب سجل 87 هدف وقيمة سوقية 7.5 مليون يورو بدرجة 96.0"


class StrictOnlyLLM:
    def generate(self, prompt: str) -> str:
        if "STRICT:" in prompt:
            return "التقرير بلا أرقام: اللاعب الأول متصدر المجموعة داخل نفس البول."
        return "اللاعب سجل 87 هدف بدرجة 96.0"


def test_rank_question_end_to_end(context: ToolContext) -> None:
    llm = GroundedLLM()
    result = AgentWorkflow(context, generator=llm).ask("مين أحسن مهاجم في الرجالة؟")
    assert result.status == "ok"
    assert result.tool == "rank_role"
    assert result.pool == MEN
    assert result.intent == "rank_role"
    assert result.tool_result is not None
    assert result.tool_result["players"][0]["player_name"] == "Striker 01"
    assert result.report and "96.0" in result.report
    assert result.verification["ok"] is True
    assert result.verification["untraceable"] == []
    assert result.verification["checked"] >= 3
    assert result.knowledge
    assert result.warnings == []


def test_offline_mode_needs_no_llm(context: ToolContext) -> None:
    result = AgentWorkflow(context).ask("مين أحسن مهاجم في الرجالة؟", offline=True)
    assert result.status == "ok"
    assert result.report is None
    assert result.tool == "rank_role"
    assert any("offline mode" in warning for warning in result.warnings)


def test_missing_generator_fails_closed(context: ToolContext) -> None:
    with pytest.raises(AgentConfigError):
        AgentWorkflow(context).ask("مين أحسن مهاجم في الرجالة؟")


@pytest.mark.parametrize(
    "question",
    [
        "مين عنده أعلى قيمة سوقية في الرجالة؟",
        "رشحلي لاعب بيلعب دلوقتي في 2026",
        "مين أحسن مهاجم في الموسم الحالي؟",
    ],
)
def test_unsupported_filter_never_calls_tool(context: ToolContext, question: str) -> None:
    llm = GroundedLLM()
    result = AgentWorkflow(context, generator=llm).ask(question)
    assert result.status == "unsupported_filter"
    assert result.tool is None
    assert result.tool_result is None
    assert result.report is None
    assert llm.prompts == []


@pytest.mark.parametrize("question", ["مين أحسن لاعب؟", "مين أحسن مهاجم؟", "قارن بين الرجالة والستات مهاجم"])
def test_missing_pool_or_role_asks_for_clarification(context: ToolContext, question: str) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask(question)
    assert result.status == "needs_clarification"
    assert result.tool is None
    assert result.error


def test_small_group_tool_refusal(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask("مين أحسن مدافع في الرجالة؟")
    assert result.status == "tool_refused"
    assert result.tool_result is None
    assert result.error["error"]["code"] == "display_not_allowed"  # type: ignore[index]


def test_invented_number_is_rejected_and_table_returned(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=InventingLLM(), config=AgentConfig(verify_retries=0)).ask(
        "مين أحسن مهاجم في الرجالة؟"
    )
    assert result.status == "verification_failed"
    assert result.report is None
    assert result.tool_result is not None
    assert result.verification == {"ok": False, "untraceable": ["87", "7.5"], "checked": 3}
    assert any("اترفض" in warning for warning in result.warnings)


def test_strict_regeneration_recovers(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=StrictOnlyLLM(), config=AgentConfig(verify_retries=1)).ask(
        "مين أحسن مهاجم في الرجالة؟"
    )
    assert result.status == "ok"
    assert result.report and "42" not in result.report
    assert result.verification == {"ok": True, "untraceable": [], "checked": 0}


def test_profile_question_by_name(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask("ملف لاعب Striker 01 في الرجالة")
    assert result.status == "ok"
    assert result.tool == "get_player_profile"
    assert result.tool_result["player_id"] == 1  # type: ignore[index]


def test_compare_question_by_names(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask("قارن بين Striker 01 و Striker 02 في الرجالة")
    assert result.status == "ok"
    assert result.tool == "compare_players"
    assert [p["player_id"] for p in result.tool_result["players"]] == [1, 2]  # type: ignore[index]


def test_compare_ambiguous_names_asks_for_clarification(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask("قارن بين Striker 01 في الرجالة")
    assert result.status == "needs_clarification"
    assert result.tool is None


def test_women_pool_stays_isolated(context: ToolContext) -> None:
    rank = AgentWorkflow(context, generator=GroundedLLM()).ask("مين أحسن مهاجم في الستات؟", offline=True)
    assert rank.pool == WOMEN
    assert rank.status == "tool_refused"
    assert rank.error["error"]["code"] == "display_not_allowed"  # type: ignore[index]

    search = AgentWorkflow(context, generator=GroundedLLM()).ask("دور على لاعبة في الستات", offline=True)
    assert search.status == "ok"
    assert search.pool == WOMEN
    assert search.tool == "search_players"
    assert search.tool_result is not None
    assert all(row["primary_role"] == "ST" for row in search.tool_result["players"])


def test_empty_question_asks_for_clarification(context: ToolContext) -> None:
    result = AgentWorkflow(context, generator=GroundedLLM()).ask("   ")
    assert result.status == "needs_clarification"
    assert result.error == "اكتب سؤال أولاً"


def test_result_is_json_serialisable(context: ToolContext) -> None:
    import json

    result = AgentWorkflow(context, generator=GroundedLLM()).ask("مين أحسن مهاجم في الرجالة؟")
    assert json.loads(json.dumps(result.to_dict()))["status"] == "ok"
