from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SignalType = Literal[
    "funding_round",
    "hiring_trend",
    "tech_stack_change",
    "leadership_change",
    "competitor_mention",
    "website_visit",
    "content_engagement",
    "product_launch",
    "expansion",
    "other",
]
Stage = Literal["awareness", "interest", "consideration", "decision"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _blank_to_none(v: Any) -> Any:
    return None if isinstance(v, str) and not v.strip() else v


# ---------- Accounts ----------
class AccountBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=300)
    size: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=5000)

    _clean = field_validator("industry", "website", "size", "location", "description", mode="before")(
        _blank_to_none
    )


class AccountCreate(AccountBase):
    pass


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=300)
    size: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=5000)


# ---------- Contacts ----------
class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    linkedin_url: str | None = Field(default=None, max_length=300)

    _clean = field_validator("title", "email", "linkedin_url", mode="before")(_blank_to_none)


class ContactRead(ORMModel):
    id: int
    account_id: int
    name: str
    title: str | None
    email: str | None
    linkedin_url: str | None
    created_at: datetime


# ---------- Signals ----------
class SignalCreate(BaseModel):
    type: SignalType
    detail: str = Field(min_length=1, max_length=2000)
    source: str | None = Field(default=None, max_length=120)
    occurred_at: datetime | None = None

    _clean = field_validator("source", mode="before")(_blank_to_none)


class SignalRead(ORMModel):
    id: int
    account_id: int
    type: str
    detail: str
    source: str | None
    occurred_at: datetime | None
    created_at: datetime


# ---------- Analyses ----------
class AnalysisRead(ORMModel):
    id: int
    account_id: int
    company_overview: str
    icp_fit_score: float
    key_pain_points: list[str]
    decision_makers: list[dict[str, Any]]
    intent_score: int
    rule_score: int
    llm_score: int | None
    stage: str
    reason: str
    engine: str
    model: str | None
    context_chunks_used: int
    duration_ms: int
    created_at: datetime


# ---------- Knowledge base ----------
class KnowledgeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=50_000)


class KnowledgeRead(ORMModel):
    id: int
    account_id: int
    title: str
    content: str
    chunk_count: int
    embedded: bool
    created_at: datetime


# ---------- Account views ----------
class AccountRead(ORMModel):
    id: int
    name: str
    industry: str | None
    website: str | None
    size: str | None
    location: str | None
    description: str | None
    created_at: datetime


class NextAction(BaseModel):
    code: str
    label: str
    detail: str
    priority: Literal["high", "medium", "low"]


class AccountSummary(AccountRead):
    contact_count: int = 0
    signal_count: int = 0
    email_count: int = 0
    intent_score: int | None = None
    stage: str | None = None
    last_analyzed_at: datetime | None = None
    next_action: NextAction | None = None


class AccountDetail(AccountSummary):
    contacts: list[ContactRead] = []
    signals: list[SignalRead] = []
    latest_analysis: AnalysisRead | None = None
    knowledge_count: int = 0


# ---------- Bulk operations ----------
class BulkAnalyzeRequest(BaseModel):
    account_ids: list[int] | None = Field(default=None, max_length=500)
    only_stale: bool = False


class BulkAnalyzeItem(BaseModel):
    account_id: int
    name: str
    intent_score: int
    stage: str
    engine: str


class BulkAnalyzeResponse(BaseModel):
    analyzed: int
    results: list[BulkAnalyzeItem]


class ImportRequest(BaseModel):
    csv: str = Field(min_length=1, max_length=1_000_000)


class ImportResponse(BaseModel):
    created: int
    skipped: int
    errors: list[str]
