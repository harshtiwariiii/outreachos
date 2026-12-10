from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..agents.heuristics import next_action
from ..core.auth import CurrentUser
from ..schemas.account import (
    AccountDetail,
    AccountRead,
    AccountSummary,
    AnalysisRead,
    ContactRead,
    NextAction,
    SignalRead,
)

# Eager-load everything a summary needs so listing N accounts costs a fixed
# number of queries instead of N+1.
SUMMARY_LOAD = (
    selectinload(models.Account.owner),
    selectinload(models.Account.contacts),
    selectinload(models.Account.signals),
    selectinload(models.Account.analyses),
    selectinload(models.Account.emails),
)


def get_account_or_404(db: Session, account_id: int) -> models.Account:
    account = db.get(models.Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
    return account


def account_next_action(account: models.Account) -> NextAction:
    latest = account.latest_analysis
    signal_times = [s.created_at for s in account.signals if s.created_at]
    return NextAction(
        **next_action(
            signal_count=len(account.signals),
            contact_count=len(account.contacts),
            stage=latest.stage if latest else None,
            analyzed_at=latest.created_at if latest else None,
            latest_signal_at=max(signal_times) if signal_times else None,
            email_statuses=[e.status for e in account.emails],
        )
    )


def to_summary(account: models.Account) -> AccountSummary:
    latest = account.latest_analysis
    return AccountSummary(
        **AccountRead.model_validate(account).model_dump(),
        owner_name=account.owner.name if account.owner else None,
        contact_count=len(account.contacts),
        signal_count=len(account.signals),
        email_count=len(account.emails),
        intent_score=latest.intent_score if latest else None,
        stage=latest.stage if latest else None,
        last_analyzed_at=latest.created_at if latest else None,
        next_action=account_next_action(account),
    )


def to_detail(account: models.Account) -> AccountDetail:
    latest = account.latest_analysis
    return AccountDetail(
        **to_summary(account).model_dump(),
        contacts=[ContactRead.model_validate(c) for c in account.contacts],
        signals=[SignalRead.model_validate(s) for s in account.signals],
        latest_analysis=AnalysisRead.model_validate(latest) if latest else None,
        knowledge_count=len(account.documents),
    )


def owner_filter(stmt, owner: str | None, user: CurrentUser):
    """owner = "me" | "unassigned" | a user id. Shared by accounts and dashboard."""
    if not owner:
        return stmt
    if owner == "unassigned":
        return stmt.where(models.Account.owner_id.is_(None))
    if owner == "me":
        if user.id is None:  # shared-password admin owns nothing
            return stmt.where(models.Account.owner_id.is_(None))
        return stmt.where(models.Account.owner_id == user.id)
    if owner.isdigit():
        return stmt.where(models.Account.owner_id == int(owner))
    raise HTTPException(status_code=422, detail="owner must be 'me', 'unassigned' or a user id")
