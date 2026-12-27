"""FastAPI backend and deterministic cited reports over the scouting tools."""

from scoutai.api.report import build_cited_report
from scoutai.api.schemas import AskQuery, CompareQuery, PlayerQuery, RankQuery, ReportQuery
from scoutai.api.server import app, create_app

__all__ = [
    "AskQuery",
    "CompareQuery",
    "PlayerQuery",
    "RankQuery",
    "ReportQuery",
    "app",
    "build_cited_report",
    "create_app",
]
