"""FastAPI application over the deterministic tools and the grounded agent.

Context (processed tables) is loaded once and cached on ``app.state``, so
deterministic endpoints stay fast. The Gemini client is created lazily only for
``/ask`` with ``offline=False``, keeping LLM latency out of the deterministic
endpoints and requiring no key for offline use.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from scoutai.agent import AgentConfigError, AgentWorkflow, GeminiClient, LLMError, load_agent_config
from scoutai.api.report import build_cited_report
from scoutai.api.schemas import AskQuery, CompareQuery, PlayerQuery, RankQuery, ReportQuery
from scoutai.monitoring import RequestMetrics
from scoutai.tools import (
    ToolContext,
    ToolError,
    compare_players,
    rank_role,
    search_players,
)

VERSION = "0.1.0"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger("scoutai.api")
LLM_PATHS = frozenset({"/ask", "/report"})


def _context_paths() -> dict[str, Path]:
    """Resolve the two runtime CSVs: explicit env, processed, or pinned snapshot."""
    season_env = os.getenv("SCOUTAI_SEASON_CSV")
    ranking_env = os.getenv("SCOUTAI_RANKING_CSV")
    if season_env and ranking_env:
        return {"season_csv": Path(season_env), "ranking_csv": Path(ranking_env)}
    processed_season = PROJECT_ROOT / "data" / "processed" / "player_season.csv"
    processed_ranking = PROJECT_ROOT / "data" / "processed" / "ranking.csv"
    if processed_season.is_file() and processed_ranking.is_file():
        return {"season_csv": processed_season, "ranking_csv": processed_ranking}
    return {
        "season_csv": PROJECT_ROOT / "data" / "runtime" / "player_season.csv",
        "ranking_csv": PROJECT_ROOT / "data" / "runtime" / "ranking.csv",
    }


class DataUnavailableError(RuntimeError):
    """Raised when the processed tables cannot be loaded."""

    def __init__(self, error: ToolError) -> None:
        super().__init__(error.message)
        self.code = error.code
        self.details = error.details


def _error_response(status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details or {}}},
    )


def create_app(
    context: ToolContext | None = None,
    *,
    generator: Any | None = None,
) -> FastAPI:
    """Create the API app; ``context``/``generator`` can be injected for tests."""
    app = FastAPI(title="ScoutAI Football Scouting API", version=VERSION)
    app.state.context = context
    app.state.generator = generator
    app.state.metrics = RequestMetrics()

    @app.middleware("http")
    async def observe_requests(request: Request, call_next: Any) -> Any:
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        path = request.url.path
        deterministic = path not in LLM_PATHS
        app.state.metrics.record(path, response.status_code, duration_ms, deterministic=deterministic)
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "method": request.method,
                    "path": path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    "deterministic": deterministic,
                }
            )
        )
        return response

    @app.exception_handler(ToolError)
    async def tool_error_handler(_: Request, error: ToolError) -> JSONResponse:
        return _error_response(400, error.code, error.message, error.details)

    @app.exception_handler(AgentConfigError)
    async def config_error_handler(_: Request, error: AgentConfigError) -> JSONResponse:
        return _error_response(503, "agent_config", str(error))

    @app.exception_handler(LLMError)
    async def llm_error_handler(_: Request, error: LLMError) -> JSONResponse:
        return _error_response(502, "llm_error", str(error))

    @app.exception_handler(DataUnavailableError)
    async def data_error_handler(_: Request, error: DataUnavailableError) -> JSONResponse:
        return _error_response(503, error.code, str(error), error.details)

    def get_context(request: Request) -> ToolContext:
        if request.app.state.context is None:
            try:
                request.app.state.context = ToolContext.from_paths(**_context_paths())
            except ToolError as error:
                raise DataUnavailableError(error) from None
        return request.app.state.context

    def get_generator(request: Request) -> Any:
        if request.app.state.generator is None:
            request.app.state.generator = GeminiClient(load_agent_config())
        return request.app.state.generator

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": VERSION}

    @app.get("/metrics")
    def metrics(request: Request) -> dict[str, Any]:
        return {"version": VERSION, **request.app.state.metrics.snapshot()}

    @app.get("/metadata")
    def metadata(request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        pool_set = ctx.pool_set
        return {
            "version": VERSION,
            "min_minutes": ctx.min_minutes,
            "min_group_size_for_display": ctx.min_group_size_for_display,
            "near_minutes_band": ctx.near_minutes_band,
            "roles": {code: role.label for code, role in ctx.roles.roles.items()},
            "pools": {
                code: {
                    "label": pool.label,
                    "gender": pool.gender,
                    "competitions": [
                        {
                            "competition_id": comp.competition_id,
                            "season_id": comp.season_id,
                            "competition_name": comp.competition_name,
                            "season_name": comp.season_name,
                        }
                        for comp in pool.competitions
                    ],
                }
                for code, pool in pool_set.pools.items()
            },
            "sources": dict(ctx.sources),
        }

    @app.post("/players")
    def players(query: PlayerQuery, request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        return search_players(
            ctx,
            query.pool,
            name=query.name,
            team=query.team,
            role=query.role,
            age_min=query.age_min,
            age_max=query.age_max,
            limit=query.limit,
        )

    @app.post("/rank")
    def rank(query: RankQuery, request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        return rank_role(ctx, query.pool, query.role, top_n=query.top_n)

    @app.post("/compare")
    def compare(query: CompareQuery, request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        return compare_players(ctx, query.pool, query.player_ids, role=query.role)

    @app.post("/report")
    def report(query: ReportQuery, request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        return build_cited_report(ctx, query.pool, query.role, top_n=query.top_n)

    @app.post("/ask")
    def ask(query: AskQuery, request: Request) -> dict[str, Any]:
        ctx = get_context(request)
        generator = None if query.offline else get_generator(request)
        return AgentWorkflow(ctx, generator=generator).ask(query.question, offline=query.offline).to_dict()

    return app


app = create_app()
