from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..agents.heuristics import (
    ICP_BONUS_MAX,
    MAX_SIGNAL_WEIGHT,
    SIGNAL_TYPES,
    STAGE_THRESHOLDS,
    STAGES,
    default_weight,
    signal_weight,
)
from ..agents.scoring_agent import LLM_WEIGHT
from ..core.auth import require_admin
from ..core.config import settings
from ..db import get_db
from ..seed import is_empty, seed
from ..services import inbox, llm, pipeline, scoring_config, signal_sources
from .deps import SUMMARY_LOAD, account_next_action

router = APIRouter()


@router.get("/status")
def system_status():
    return {
        "app": settings.app_name,
        "version": settings.version,
        "llm": llm.status(),
        "email": {
            "smtp": settings.smtp_enabled,
            "imap": settings.imap_enabled,
            "sender": settings.sender_address if settings.smtp_enabled else None,
        },
        "auth": {"enabled": settings.auth_enabled},
    }


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    """Enumerations and the scoring model, so the UI can explain every score."""
    scoring_config.load(db)
    return {
        "signal_types": [
            {
                "value": k,
                "label": v["label"],
                "weight": signal_weight(k),
                "default_weight": default_weight(k),
            }
            for k, v in SIGNAL_TYPES.items()
        ],
        "max_signal_weight": MAX_SIGNAL_WEIGHT,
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


class WeightsUpdate(BaseModel):
    weights: dict[str, int] = Field(default_factory=dict)


@router.put("/weights", dependencies=[Depends(require_admin)])
def update_weights(payload: WeightsUpdate, db: Session = Depends(get_db)):
    """Change signal weights. Existing scores update the next time an account is analyzed."""
    unknown = sorted(set(payload.weights) - set(SIGNAL_TYPES))
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown signal types: {', '.join(unknown)}")
    bad = [k for k, v in payload.weights.items() if not 0 <= v <= MAX_SIGNAL_WEIGHT]
    if bad:
        raise HTTPException(status_code=422, detail=f"Weights must be between 0 and {MAX_SIGNAL_WEIGHT}")
    return {"overrides": scoring_config.save(db, payload.weights)}


@router.delete("/weights", dependencies=[Depends(require_admin)])
def reset_weights(db: Session = Depends(get_db)):
    scoring_config.reset(db)
    return {"overrides": {}}


@router.post("/seed")
def seed_demo_data(db: Session = Depends(get_db)):
    """Load fictional demo accounts (only when the database is empty)."""
    if not is_empty(db):
        raise HTTPException(status_code=409, detail="Database already contains accounts")
    count = seed(db, analyze=True, use_llm=False)
    return {"created": count}


@router.post("/run-daily", dependencies=[Depends(require_admin)])
def run_daily(db: Session = Depends(get_db)):
    """The daily job (called by the scheduled GitHub Action): find new signals for
    every account, check the inbox for replies, then re-score accounts whose
    signals changed. Each step reports its own result; one failing step does not
    stop the others."""
    report: dict = {}

    accounts = db.scalars(select(models.Account).order_by(models.Account.id)).all()
    results = signal_sources.refresh_accounts(db, list(accounts))
    report["signals"] = {
        "accounts": len(results),
        "added": sum(len(r.added) for r in results),
        "errors": sum(len(r.errors) for r in results),
    }

    if settings.imap_enabled:
        try:
            r = inbox.check_replies(db)
            report["replies"] = {"checked": r.checked, "replied": r.replied, "bounced": r.bounced}
        except inbox.InboxError as exc:
            report["replies"] = {"error": str(exc)}
    else:
        report["replies"] = {"skipped": "IMAP not configured"}

    stale = [
        a for a in db.scalars(select(models.Account).options(*SUMMARY_LOAD)).all()
        if (a.latest_analysis is None and a.signals) or account_next_action(a).code == "reanalyze"
    ]
    for account in stale:
        pipeline.analyze_account(db, account)
    report["rescored"] = len(stale)
    return report
