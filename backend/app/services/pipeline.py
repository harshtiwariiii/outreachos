"""Orchestrates the multi-agent workflow:

    signals + knowledge (RAG) -> Research Agent -> Scoring Agent -> persisted Analysis
                                                       \\-> Outreach Agent (on demand)
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from .. import models
from ..agents import rag
from ..agents.heuristics import public_signals
from ..agents.outreach_agent import run_follow_up, run_outreach
from ..agents.research_agent import run_research
from ..agents.scoring_agent import run_scoring
from ..core.config import settings
from . import scoring_config


def account_profile(account: models.Account) -> dict[str, Any]:
    return {
        "name": account.name,
        "industry": account.industry,
        "size": account.size,
        "location": account.location,
        "website": account.website,
        "description": account.description,
    }


def signal_dicts(account: models.Account) -> list[dict[str, Any]]:
    return [
        {
            "type": s.type,
            "detail": s.detail,
            "source": s.source,
            "occurred_at": (s.occurred_at or s.created_at).isoformat(),
        }
        for s in account.signals
    ]


def combine_engines(*engines: str) -> str:
    unique = set(engines)
    if unique == {"llm"}:
        return "llm"
    if unique == {"heuristic"}:
        return "heuristic"
    return "mixed"


def analyze_account(
    db: Session, account: models.Account, use_llm: bool = True
) -> models.Analysis:
    started = time.perf_counter()
    scoring_config.load(db)  # weights edited in the UI
    profile = account_profile(account)
    signals = signal_dicts(account)

    terms = [account.name, account.industry, "priorities challenges goals"]
    terms += [s["detail"] for s in signals]
    query = " ".join(t for t in terms if t)
    context = rag.retrieve(db, account.id, query, k=4)

    research, research_engine = run_research(profile, signals, context, use_llm=use_llm)
    scoring, scoring_engine = run_scoring(research, signals, use_llm=use_llm)
    engine = combine_engines(research_engine, scoring_engine)

    analysis = models.Analysis(
        account_id=account.id,
        **research,
        **scoring,
        engine=engine,
        model=model_name() if engine != "heuristic" else None,
        context_chunks_used=len(context),
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def model_name() -> str:
    return settings.anthropic_model if settings.provider == "anthropic" else settings.ollama_model


def email_context(
    account: models.Account, contact: models.Contact | None, focus: str | None
) -> dict[str, Any]:
    latest = account.latest_analysis
    signals = public_signals(signal_dicts(account))
    return {
        "company": account.name,
        "industry": account.industry,
        "company_overview": latest.company_overview if latest else account.description,
        "pain_points": latest.key_pain_points if latest else [],
        "intent_stage": latest.stage if latest else None,
        "signals": [f"{s['type']}: {s['detail']}" for s in signals[:4]],
        "top_signal": signals[0]["detail"] if signals else None,
        "contact_name": contact.name if contact else None,
        "contact_title": contact.title if contact else None,
        "focus": focus,
    }


def generate_follow_up(
    db: Session, parent: models.OutreachEmail, tone: str, use_llm: bool = True
) -> models.OutreachEmail:
    step = (parent.step or 1) + 1
    ctx = email_context(parent.account, parent.contact, None)
    result, engine = run_follow_up(
        ctx, {"subject": parent.subject, "body": parent.body}, step, tone, use_llm=use_llm
    )
    email = models.OutreachEmail(
        account_id=parent.account_id,
        contact_id=parent.contact_id,
        parent_id=parent.id,
        step=step,
        subject=result["subject"],
        body=result["body"],
        tone=tone,
        engine=engine,
    )
    db.add(email)
    db.commit()
    db.refresh(email)
    return email


def generate_email(
    db: Session,
    account: models.Account,
    contact: models.Contact | None,
    tone: str,
    focus: str | None,
    use_llm: bool = True,
) -> models.OutreachEmail:
    ctx = email_context(account, contact, focus)
    result, engine = run_outreach(ctx, tone, use_llm=use_llm)
    email = models.OutreachEmail(
        account_id=account.id,
        contact_id=contact.id if contact else None,
        subject=result["subject"],
        body=result["body"],
        tone=tone,
        engine=engine,
    )
    db.add(email)
    db.commit()
    db.refresh(email)
    return email
