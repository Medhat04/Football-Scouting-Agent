"""Request schemas for the scouting API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PlayerQuery(BaseModel):
    pool: str
    name: str | None = None
    team: str | None = None
    role: str | None = None
    age_min: int | None = Field(default=None, ge=0, le=100)
    age_max: int | None = Field(default=None, ge=0, le=100)
    limit: int = Field(default=25, ge=1, le=100)


class RankQuery(BaseModel):
    pool: str
    role: str
    top_n: int = Field(default=10, ge=1, le=50)


class CompareQuery(BaseModel):
    pool: str
    player_ids: list[int] = Field(min_length=2, max_length=5)
    role: str | None = None


class AskQuery(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    offline: bool = False


class ReportQuery(BaseModel):
    pool: str
    role: str
    top_n: int = Field(default=5, ge=1, le=10)
