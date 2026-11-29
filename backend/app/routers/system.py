from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agents.heuristics import ICP_BONUS_MAX, SIGNAL_TYPES, STAGE_THRESHOLDS, STAGES
from ..agents.scoring_agent import LLM_WEIGHT
from ..core.config import settings
from ..db import get_db
from ..seed import is_empty, seed
from ..services import llm

router = APIRouter()


@router.get("/status")
def system_status():
    return {"app": settings.app_name, "version": settings.version, "llm": llm.status()}


@router.get("/meta")
def meta():
    """Enumerations and the scoring model, so the UI can explain every score."""
    return {
        "signal_types": [
            {"value": k, "label": v["label"], "weight": v["weight"]} for k, v in SIGNAL_TYPES.items()
        ],
        "stages": STAGES,
        "seller_company": settings.seller_company,
        "seller_value_prop": settings.seller_value_prop,
        "scoring": {
            "llm_weight": LLM_WEIGHT,
            "icp_bonus_max": ICP_BONUS_MAX,
            "recency": [
                {"max_age_days": 30, "factor": 1.0},
                {"max_age_days": 90, "factor": 0.7},
                {"max_age_days": None, "factor": 0.4},
            ],
            "stage_thresholds": STAGE_THRESHOLDS,
            "hot_threshold": settings.hot_score_threshold,
        },
        "icp": {"industries": settings.icp_industry_list, "sizes": settings.icp_size_list},
        "roi": {
            "minutes_per_research": settings.minutes_saved_per_research,
            "minutes_per_email": settings.minutes_saved_per_email,
        },
    }


@router.post("/seed")
def seed_demo_data(db: Session = Depends(get_db)):
    """Load fictional demo accounts (only when the database is empty)."""
    if not is_empty(db):
        raise HTTPException(status_code=409, detail="Database already contains accounts")
    count = seed(db, analyze=True, use_llm=False)
    return {"created": count}
