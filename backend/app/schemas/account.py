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
    job_board: str | None = Field(default=None, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

    _clean = field_validator(
        "industry", "website", "size", "location", "description", "job_board", mode="before"
    )(_blank_to_none)


class AccountCreate(AccountBase):
    # Defaults to the signed-in team member
    owner_id: int | None = None


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=300)
    size: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    job_board: str | None = Field(default=None, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    owner_id: int | None = None

    _clean = field_validator("job_board", mode="before")(_blank_to_none)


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
    url: str | None = None
    occurred_at: datetime | None
    created_at: datetime
    automatic: bool = False  # found by a connector rather than typed in


class RefreshSignalsResponse(BaseModel):
    account_id: int
    added: list[SignalRead]
    checked: list[str]
    errors: list[str]


class BulkRefreshResponse(BaseModel):
    accounts: int
    added: int
    results: list[RefreshSignalsResponse]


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
    job_board: str | None = None
    owner_id: int | None = None
    created_at: datetime


class NextAction(BaseModel):
    code: str
    label: str
    detail: str
    priority: Literal["high", "medium", "low"]


class AccountSummary(AccountRead):
    owner_name: str | None = None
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


# ---------- Website enrichment ----------
class EnrichPreviewRequest(BaseModel):
    website: str = Field(min_length=3, max_length=300)


class EnrichPreview(BaseModel):
    website: str
    name: str | None
    description: str | None
    industry: str | None
    title: str
    engine: str


class EnrichRequest(BaseModel):
    overwrite: bool = False  # replace description / industry that are already filled in


class EnrichResponse(BaseModel):
    account: AccountDetail
    preview: EnrichPreview
    updated_fields: list[str]
    knowledge_doc_id: int
