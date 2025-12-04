from fastapi import APIRouter

from ..agents.research_agent import run_research
from ..agents.scoring_agent import run_scoring
from ..schemas.outreach import (
    IntentSignals,
    ResearchRequest,
    ResearchResponse,
    ScoringRequest,
    ScoringResponse,
    IntentWorkflowRequest,
    IntentWorkflowResponse,
)


router = APIRouter()


@router.post("/research", response_model=ResearchResponse)
def research_account(payload: ResearchRequest):
    research = run_research(
        account_profile=payload.account_profile,
        signals=payload.signals.triggers,
    )
    return ResearchResponse(**research)


@router.post("/score", response_model=ScoringResponse)
def score_account(payload: ScoringRequest):
    score = run_scoring(
        research=payload.research,
        signals=payload.signals.triggers,
    )
    return ScoringResponse(**score)


@router.post("/workflow", response_model=IntentWorkflowResponse)
def full_intent_workflow(payload: IntentWorkflowRequest):
    """Run research + scoring in one call to simulate a simple agent pipeline."""
    research = run_research(
        account_profile=payload.account_profile,
        signals=payload.signals.triggers,
    )
    score = run_scoring(
        research=research,
        signals=payload.signals.triggers,
    )
    return IntentWorkflowResponse(
        research=ResearchResponse(**research),
        scoring=ScoringResponse(**score),
    )


