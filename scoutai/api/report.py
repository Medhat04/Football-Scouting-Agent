"""Deterministic cited report: every figure is copied verbatim from tool output.

This is the fast, no-LLM report behind ``/report``. The natural-language
Gemini report lives in ``scoutai/agent`` and is exposed by ``/ask``.
"""

from __future__ import annotations

from typing import Any

from scoutai.agent.verifier import verify_numbers
from scoutai.tools import ToolContext, rank_role


def build_cited_report(context: ToolContext, pool: str, role: str, top_n: int = 5) -> dict[str, Any]:
    """Return a cited report built only from ``rank_role`` values."""
    tool_result = rank_role(context, pool, role, top_n=top_n)
    players = tool_result["players"]
    lines: list[str] = [
        f"Pool: {tool_result['pool']}.",
        f"Role: {tool_result['role_label']} ({tool_result['role']}).",
        (
            f"Eligibility: at least {context.min_minutes} minutes in this pool; "
            f"group size {tool_result['group_size']}, "
            f"sample_sufficient={tool_result['sample_sufficient']}."
        ),
    ]
    citations: list[dict[str, Any]] = [
        {"claim": "pool", "source": "configs/pools.yaml", "value": tool_result["pool"]},
        {"claim": "role", "source": "configs/roles.yaml", "value": tool_result["role"]},
        {"claim": "min_minutes", "source": "configs/pools.yaml", "value": context.min_minutes},
        {"claim": "group_size", "source": "ranking.csv:group_size", "value": tool_result["group_size"]},
    ]
    for player in players:
        lines.append(
            f"Rank {player['rank']}: {player['player_name']} ({player['team']}) - "
            f"score {player['score']}, minutes {player['minutes']}."
        )
        citations.append(
            {
                "claim": f"rank {player['rank']} {player['player_name']}",
                "source": "ranking.csv:rank,player_name,team,score,minutes",
                "values": {
                    "rank": player["rank"],
                    "score": player["score"],
                    "minutes": player["minutes"],
                },
            }
        )
    lines.extend(tool_result["warnings"])
    lines.append("Age is context only and never part of the score; unknown age stays unknown.")

    narrative = "\n".join(lines)
    check = verify_numbers(narrative, tool_result, extra_allowed={"min_minutes": context.min_minutes})
    return {
        "status": "ok" if check.ok else "verification_failed",
        "tool": "rank_role",
        "pool": pool,
        "role": role,
        "narrative": narrative if check.ok else None,
        "citations": citations,
        "verification": check.to_dict(),
        "warnings": tool_result["warnings"],
        "tool_result": tool_result,
    }
