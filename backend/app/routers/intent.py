"""Stateless agent endpoints – run the pipeline on ad-hoc data without saving it.
Used by the Intent Lab page and handy for API demos."""

from fastapi import APIRouter

from ..agents.research_agent import run_research
from ..agents.scoring_agent import run_scoring
from ..schemas.outreach import (
    IntentWorkflowRequest,
    IntentWorkflowResponse,
    ResearchRequest,
    ResearchResponse,
    ScoringRequest,
    ScoringResponse,
)

router = APIRouter()


@router.post("/research", response_model=ResearchResponse)
def research_account(payload: ResearchRequest):
    research, engine = run_research(payload.account_profile, payload.signals.triggers)
    return ResearchResponse(**research, engine=engine)


@router.post("/score", response_model=ScoringResponse)
def score_account(payload: ScoringRequest):
    score, engine = run_scoring(payload.research, payload.signals.triggers)
    return ScoringResponse(**score, engine=engine)


@router.post("/workflow", response_model=IntentWorkflowResponse)
def full_intent_workflow(payload: IntentWorkflowRequest):
    """Research Agent -> Scoring Agent in one call."""
    research, r_engine = run_research(payload.account_profile, payload.signals.triggers)
    score, s_engine = run_scoring(research, payload.signals.triggers)
    return IntentWorkflowResponse(
        research=ResearchResponse(**research, engine=r_engine),
        scoring=ScoringResponse(**score, engine=s_engine),
    )
