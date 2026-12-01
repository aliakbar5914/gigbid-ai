"""Request / response models: the typed API contract. The web client's TypeScript types are
generated from FastAPI's OpenAPI schema built from these (apps/web/src/lib/api/schema.d.ts)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SignupIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    persona: str = Field(default="fullstack_dev", pattern=r"^[\w-]{2,40}$")
    own_profile: bool = False


class LoginIn(BaseModel):
    email: str
    password: str


class Settings(BaseModel):
    hourly_rate_floor: float | None = None
    hourly_rate_target: float | None = None
    weekly_connects_budget: int | None = None
    autonomy: Literal["suggest", "auto_skip_low_fit"] | None = None
    saved_searches: list[str] | None = None
    marketplace: Literal["gigsim", "upwork_live"] | None = None
    min_fit: float | None = None


class UserOut(BaseModel):
    id: str
    email: str
    persona: str
    settings: dict[str, Any]


class SettingsIn(Settings):
    persona: str | None = Field(default=None, pattern=r"^[\w-]{2,40}$")


class RunRow(BaseModel):
    thread_id: str
    kind: str
    job_id: str | None = None
    title: str | None = None
    status: str | None = None
    fit: float | None = None
    risk: float | None = None
    action: str | None = None
    price: str | None = None
    connects: int | None = None
    category: str | None = None
    flags: list[str] = []
    trace_id: str | None = None
    latency_s: float | None = None
    tokens: int | None = None
    cost_usd: float | None = None
    updated: float | None = None


class JobCard(BaseModel):
    job_id: str
    title: str
    category: str | None = None
    connects_cost: int | None = None
    run: RunRow | None = None


class RunOut(BaseModel):
    thread_id: str
    status: str
    decision: dict[str, Any] | None = None
    route: dict[str, Any] | None = None
    draft: str | None = None
    awaiting_approval: bool
    submission: dict[str, Any] | None = None


class RunDetail(BaseModel):
    thread_id: str
    status: str | None = None
    job: dict[str, Any] | None = None
    job_spec: dict[str, Any] | None = None
    risk: dict[str, Any] | None = None
    fit: dict[str, Any] | None = None
    evidence: dict[str, Any] = {}
    client_brief: dict[str, Any] | None = None
    decision: dict[str, Any] | None = None
    price: dict[str, Any] | None = None
    draft: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    critiques: list[dict[str, Any]] = []
    compliance: dict[str, Any] | None = None
    submission: dict[str, Any] | None = None
    trace: list[dict[str, Any]] = []
    errors: list[str] = []
    usage: dict[str, Any] = {}
    pending: dict[str, Any] | None = None
    trace_url: str | None = None


class ApprovalIn(BaseModel):
    action: Literal["approve", "edit", "reject"]
    text: str | None = Field(default=None, min_length=200, max_length=5000)
    reason: str | None = Field(default=None, max_length=500)


class RegenerateIn(BaseModel):
    paragraph: int = Field(ge=0, le=20)
    instruction: str | None = Field(default=None, max_length=300)


class CaseStudyIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    text: str = Field(min_length=50, max_length=20000)
    skills: list[str] = []
    client_industry: str | None = None
    date: str | None = None


class Health(BaseModel):
    api: Literal["ok"] = "ok"
    marketplace: Literal["ok", "unavailable"]
    queued_jobs: int = 0
    llm_backend: str
    profile: str


class HistoryItem(BaseModel):
    checkpoint_id: str | None
    next: list[str]
    step: int | None = None
    status: str | None = None
    created_at: str | None = None
