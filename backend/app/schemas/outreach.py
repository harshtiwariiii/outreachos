from typing import Any, Dict, List

from pydantic import BaseModel


class OutreachRequest(BaseModel):
    name: str
    company: str
    pain: str


class OutreachResponse(BaseModel):
    subject: str
    body: str
    reasoning: str | None = None


class IntentSignals(BaseModel):
    """Simplified representation of live intent triggers."""

    triggers: List[Dict[str, Any]]


class ResearchRequest(BaseModel):
    account_profile: Dict[str, Any]
    signals: IntentSignals


class ResearchResponse(BaseModel):
    company_overview: str
    icp_fit_score: float
    key_pain_points: List[str]
    decision_makers: List[Dict[str, Any]]


class ScoringRequest(BaseModel):
    research: Dict[str, Any]
    signals: IntentSignals


class ScoringResponse(BaseModel):
    intent_score: int
    stage: str
    reason: str


class IntentWorkflowRequest(BaseModel):
    account_profile: Dict[str, Any]
    signals: IntentSignals


class IntentWorkflowResponse(BaseModel):
    research: ResearchResponse
    scoring: ScoringResponse

