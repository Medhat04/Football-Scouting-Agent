"""Deterministic agent workflow: parse → tool → qualitative RAG → draft → verify.

The LLM is used only to write an Egyptian-Arabic narrative from the tool JSON.
Tool selection, pool/role isolation, 900-minute eligibility and number
verification are all enforced in code. If a report contains a number that is not
in the tool output, it is rejected (one strict regeneration, then fail closed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from scoutai.agent.config import AgentConfig, AgentConfigError
from scoutai.agent.knowledge import retrieve_knowledge
from scoutai.agent.llm import TextGenerator, build_prompt
from scoutai.agent.parser import parse_request
from scoutai.agent.verifier import verify_numbers
from scoutai.tools import (
    ToolContext,
    ToolError,
    as_text,
    compare_players,
    get_player_profile,
    rank_role,
    search_players,
)


@dataclass(frozen=True)
class AgentResult:
    status: str
    question: str
    pool: str | None = None
    intent: str | None = None
    tool: str | None = None
    tool_result: dict[str, Any] | None = None
    knowledge: list[dict[str, Any]] = field(default_factory=list)
    report: str | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    verification: dict[str, Any] | None = None
    model: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in vars(self).items()}


class AgentWorkflow:
    """Runs one scouting question end to end without letting the model invent data."""

    def __init__(
        self,
        context: ToolContext,
        *,
        generator: TextGenerator | None = None,
        config: AgentConfig | None = None,
    ) -> None:
        self.context = context
        self.generator = generator
        self.config = config or AgentConfig()

    def _config_numbers(self) -> dict[str, int]:
        return {
            "min_minutes": self.context.min_minutes,
            "min_group_size_for_display": self.context.min_group_size_for_display,
            "near_minutes_band": self.context.near_minutes_band,
        }

    def _players_in_question(self, question: str, pool: str) -> list[tuple[int, str]]:
        """Find player ids mentioned in a question, using names from that pool only."""
        lowered = question.casefold()
        candidates: list[tuple[int, str]] = []
        for row in self.context.season_rows_for(pool):
            pid = int(as_text(row.get("player_id")))
            name = as_text(row.get("player_name"))
            if pid <= 0 or len(name) < 4:
                continue
            if name.casefold() in lowered or str(pid) in re.findall(r"\b\d+\b", question):
                candidates.append((pid, name))
        # Prefer longer names when one name contains another.
        candidates.sort(key=lambda item: (-len(item[1]), item[0]))
        seen: set[int] = set()
        result: list[tuple[int, str]] = []
        for pid, name in candidates:
            if pid not in seen:
                seen.add(pid)
                result.append((pid, name))
        return result[:5]

    def _knowledge(self, question: str) -> list[dict[str, Any]]:
        return [chunk.to_dict() for chunk in retrieve_knowledge(question, top_k=self.config.knowledge_top_k)]

    def _finish(
        self,
        *,
        status: str,
        question: str,
        pool: str | None = None,
        intent: str | None = None,
        tool: str | None = None,
        tool_result: dict[str, Any] | None = None,
        knowledge: list[dict[str, Any]] | None = None,
        report: str | None = None,
        warnings: list[str] | None = None,
        error: str | None = None,
        verification: dict[str, Any] | None = None,
    ) -> AgentResult:
        return AgentResult(
            status=status,
            question=question,
            pool=pool,
            intent=intent,
            tool=tool,
            tool_result=tool_result,
            knowledge=knowledge or [],
            report=report,
            warnings=warnings or [],
            error=error,
            verification=verification,
            model=self.config.model if report is not None else None,
        )

    def _run_tool(
        self, intent: str, pool: str, role: str | None, question: str, *, name_query: str | None = None
    ) -> tuple[str, dict[str, Any]]:
        if intent == "rank_role":
            return "rank_role", rank_role(self.context, pool, role or "")

        if intent == "search":
            known = self._players_in_question(question, pool)
            if len(known) > 1:
                raise ToolError(
                    "needs_clarification",
                    "اكتب اسم لاعب واحد بس في البحث أو استخدم الـ ID",
                    {"candidates": [name for _, name in known]},
                )
            if len(known) == 1:
                name_query = known[0][1]
            result = search_players(self.context, pool, name=name_query, role=role)
            if name_query is not None and not result.get("players"):
                raise ToolError(
                    "unknown_player",
                    f"ما لقيتش لاعب اسمه {name_query!r} في بول {pool}",
                    {"name_query": name_query, "pool": pool, "tool": "search_players"},
                )
            return "search_players", result

        if intent == "compare":
            players = self._players_in_question(question, pool)
            if len(players) < 2:
                raise ToolError(
                    "needs_clarification",
                    "محتاج اسم لاعبين على الأقل من نفس البول عشان أقدر أقارن",
                    {"found": [name for _, name in players]},
                )
            ids = [pid for pid, _ in players]
            return "compare_players", compare_players(self.context, pool, ids, role=role)

        if intent == "profile":
            players = self._players_in_question(question, pool)
            if not players:
                raise ToolError("unknown_player", "ما لقيتش اللاعب ده في البول المحدد")
            if len(players) > 1:
                raise ToolError(
                    "needs_clarification",
                    "السؤال بيذكر أكتر من لاعب؛ اكتب اسم لاعب واحد أو استخدم كلمة «قارن»",
                    {"candidates": [name for _, name in players]},
                )
            return "get_player_profile", get_player_profile(self.context, pool, players[0][0])

        raise ToolError("invalid_argument", f"نية غير مدعومة: {intent!r}")

    def ask(self, question: str, *, offline: bool = False) -> AgentResult:
        """Answer a scouting question; ``offline=True`` returns tool data with no narrative."""
        question = (question or "").strip()
        if not question:
            return self._finish(status="needs_clarification", question=question, error="اكتب سؤال أولاً")

        knowledge = self._knowledge(question)
        parsed = parse_request(question)

        if parsed.status == "unsupported_filter":
            return self._finish(
                status="unsupported_filter",
                question=question,
                pool=parsed.pool,
                knowledge=knowledge,
                error=parsed.reasons[0] if parsed.reasons else "السؤال ده خارج نطاق الداتا المتاحة",
            )

        if parsed.intent is None:
            return self._finish(
                status="needs_clarification",
                question=question,
                pool=parsed.pool,
                knowledge=knowledge,
                error="مش فاهم السؤال؛ جرّب تسأل عن ترتيب مركز معيّن أو ملف لاعب",
            )

        if parsed.status != "ok":
            return self._finish(
                status="needs_clarification",
                question=question,
                pool=parsed.pool,
                intent=parsed.intent,
                knowledge=knowledge,
                error=" ".join(parsed.reasons),
            )

        assert parsed.pool is not None
        try:
            tool_name, tool_result = self._run_tool(
                parsed.intent, parsed.pool, parsed.role, question, name_query=parsed.name_query
            )
        except ToolError as error:
            status = "needs_clarification" if error.code == "needs_clarification" else "tool_refused"
            return self._finish(
                status=status,
                question=question,
                pool=parsed.pool,
                intent=parsed.intent,
                tool=error.details.get("tool") if status == "tool_refused" else None,
                knowledge=knowledge,
                error=error.to_dict() if status == "tool_refused" else error.message,
            )

        if offline:
            return self._finish(
                status="ok",
                question=question,
                pool=parsed.pool,
                intent=parsed.intent,
                tool=tool_name,
                tool_result=tool_result,
                knowledge=knowledge,
                warnings=["offline mode: tool result only, no LLM narrative"],
            )

        if self.generator is None:
            raise AgentConfigError("no TextGenerator configured; pass generator=... or use offline=True")

        prompt = build_prompt(question, parsed.pool, tool_name, tool_result, knowledge)
        draft = self.generator.generate(prompt)
        check = verify_numbers(draft, tool_result, extra_allowed=self._config_numbers())
        if not check.ok and self.config.verify_retries >= 1:
            strict_prompt = build_prompt(question, parsed.pool, tool_name, tool_result, knowledge, strict=True)
            draft = self.generator.generate(strict_prompt)
            check = verify_numbers(draft, tool_result, extra_allowed=self._config_numbers())

        if not check.ok:
            return self._finish(
                status="verification_failed",
                question=question,
                pool=parsed.pool,
                intent=parsed.intent,
                tool=tool_name,
                tool_result=tool_result,
                knowledge=knowledge,
                warnings=[
                    "الرقم/الأرقام دي مش موجودة في نتيجة الأداة، فالتقرير اترفض ورجّعنا الجدول بس",
                    f"untraceable numbers: {', '.join(check.untraceable)}",
                ],
                verification=check.to_dict(),
            )

        return self._finish(
            status="ok",
            question=question,
            pool=parsed.pool,
            intent=parsed.intent,
            tool=tool_name,
            tool_result=tool_result,
            knowledge=knowledge,
            report=draft,
            warnings=list(tool_result.get("warnings", [])),
            verification=check.to_dict(),
        )
