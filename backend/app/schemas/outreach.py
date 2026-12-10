from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Tone = Literal["professional", "friendly", "direct"]
EmailStatus = Literal["draft", "approved", "sent", "replied", "meeting_booked", "no_reply", "bounced"]
# statuses an email can only reach after it was sent
OUTCOME_STATUSES = ("replied", "meeting_booked", "no_reply", "bounced")


# ---------- Persisted outreach ----------
class EmailGenerateRequest(BaseModel):
    account_id: int
    contact_id: int | None = None
    tone: Tone = "professional"
    focus: str | None = Field(default=None, max_length=500)


class EmailUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, min_length=1)
    status: EmailStatus | None = None


class EmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    account_name: str
    contact_id: int | None
    contact_name: str | None
    contact_title: str | None
    contact_email: str | None
    subject: str
    body: str
    tone: str
    status: str
    engine: str
    created_at: datetime
    sent_at: datetime | None = None
    parent_id: int | None = None
    step: int = 1
    score_at_send: int | None = None
    sent_via: str | None = None
    outcome_at: datetime | None = None


class FollowUpRequest(BaseModel):
    tone: Tone = "professional"


class CheckRepliesResponse(BaseModel):
    checked: int
    replied: int
    bounced: int


# ---------- Stateless playground endpoints (original prototype API) ----------
class OutreachRequest(BaseModel):
    name: str
    company: str
    pain: str
    tone: Tone = "professional"


class OutreachResponse(BaseModel):
    subject: str
    body: str
    engine: str
    reasoning: str | None = None


class IntentSignals(BaseModel):
    """Simplified representation of live intent triggers."""

    triggers: list[dict[str, Any]]


class ResearchRequest(BaseModel):
    account_profile: dict[str, Any]
    signals: IntentSignals


class ResearchResponse(BaseModel):
    company_overview: str
    icp_fit_score: float
    key_pain_points: list[str]
    decision_makers: list[dict[str, Any]]
    engine: str | None = None


class ScoringRequest(BaseModel):
    research: dict[str, Any]
    signals: IntentSignals


class ScoringResponse(BaseModel):
    intent_score: int
    rule_score: int
    llm_score: int | None = None
    stage: str
    reason: str
    engine: str | None = None


class IntentWorkflowRequest(BaseModel):
    account_profile: dict[str, Any]
    signals: IntentSignals


class IntentWorkflowResponse(BaseModel):
    research: ResearchResponse
    scoring: ScoringResponse
