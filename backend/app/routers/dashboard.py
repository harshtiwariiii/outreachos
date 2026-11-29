from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..agents.heuristics import SIGNAL_TYPES, STAGES
from ..core.config import settings
from ..db import get_db
from ..schemas.account import AccountSummary, NextAction, SignalRead
from .deps import SUMMARY_LOAD, to_summary

router = APIRouter()

WEEKS_OF_TREND = 8
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


class StageCount(BaseModel):
    stage: str
    count: int


class SignalWithAccount(SignalRead):
    account_name: str
    label: str


class SignalMix(BaseModel):
    type: str
    label: str
    count: int


class EmailPipeline(BaseModel):
    draft: int
    approved: int
    sent: int


class Roi(BaseModel):
    """Estimated rep time saved. Assumptions are configurable and returned so
    the UI can show exactly how the number was computed."""

    research_runs: int
    emails_generated: int
    minutes_per_research: int
    minutes_per_email: int
    hours_saved: float


class ActionItem(BaseModel):
    account_id: int
    account_name: str
    intent_score: int | None
    stage: str | None
    next_action: NextAction


class WeekPoint(BaseModel):
    week_start: datetime
    signals: int
    analyses: int
    emails_sent: int


class ActivityItem(BaseModel):
    kind: Literal["signal", "analysis", "email_drafted", "email_sent", "account"]
    at: datetime
    account_id: int
    account_name: str
    text: str


class DashboardStats(BaseModel):
    accounts: int
    contacts: int
    signals: int
    emails: int
    emails_sent: int
    analyzed_accounts: int
    avg_intent_score: float | None
    hot_accounts: int
    hot_threshold: int
    stage_distribution: list[StageCount]
    top_accounts: list[AccountSummary]
    recent_signals: list[SignalWithAccount]
    signal_mix: list[SignalMix]
    email_pipeline: EmailPipeline
    roi: Roi
    action_queue: list[ActionItem]
    weekly: list[WeekPoint]
    activity: list[ActivityItem]


def _week_start(dt: datetime) -> datetime:
    day = dt.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


@router.get("", response_model=DashboardStats)
def get_dashboard(db: Session = Depends(get_db)):
    accounts = db.scalars(
        select(models.Account).options(*SUMMARY_LOAD, selectinload(models.Account.documents))
    ).all()
    by_id = {a.id: a for a in accounts}
    summaries = [to_summary(a) for a in accounts]
    analyzed = [s for s in summaries if s.intent_score is not None]

    counts = {stage: 0 for stage in STAGES}
    for s in analyzed:
        counts[s.stage] = counts.get(s.stage, 0) + 1

    signals = [sig for a in accounts for sig in a.signals]
    analyses = [an for a in accounts for an in a.analyses]
    emails = [e for a in accounts for e in a.emails]

    # --- signal mix
    mix: dict[str, int] = {}
    for sig in signals:
        mix[sig.type] = mix.get(sig.type, 0) + 1
    signal_mix = sorted(
        (
            SignalMix(type=t, label=SIGNAL_TYPES.get(t, SIGNAL_TYPES["other"])["label"], count=c)
            for t, c in mix.items()
        ),
        key=lambda m: -m.count,
    )

    # --- email pipeline + ROI
    status_counts = {"draft": 0, "approved": 0, "sent": 0}
    for e in emails:
        status_counts[e.status] = status_counts.get(e.status, 0) + 1
    minutes = (
        len(analyses) * settings.minutes_saved_per_research
        + len(emails) * settings.minutes_saved_per_email
    )

    # --- action queue: what reps should do next, hottest first
    queue = [
        ActionItem(
            account_id=s.id,
            account_name=s.name,
            intent_score=s.intent_score,
            stage=s.stage,
            next_action=s.next_action,
        )
        for s in summaries
        if s.next_action and s.next_action.code != "nurture"
    ]
    queue.sort(key=lambda i: (PRIORITY_RANK[i.next_action.priority], -(i.intent_score or 0)))

    # --- weekly trend (last N weeks, oldest first)
    this_week = _week_start(datetime.now(timezone.utc))
    weeks = [this_week - timedelta(weeks=i) for i in reversed(range(WEEKS_OF_TREND))]
    trend = {w: {"signals": 0, "analyses": 0, "emails_sent": 0} for w in weeks}

    def bump(dt: datetime | None, key: str) -> None:
        if dt is not None and (w := _week_start(dt)) in trend:
            trend[w][key] += 1

    for sig in signals:
        bump(sig.occurred_at or sig.created_at, "signals")
    for an in analyses:
        bump(an.created_at, "analyses")
    for e in emails:
        bump(e.sent_at, "emails_sent")

    # --- activity feed
    activity: list[ActivityItem] = []
    for sig in signals:
        label = SIGNAL_TYPES.get(sig.type, SIGNAL_TYPES["other"])["label"]
        activity.append(
            ActivityItem(
                kind="signal", at=sig.created_at, account_id=sig.account_id,
                account_name=by_id[sig.account_id].name, text=f"{label}: {sig.detail}",
            )
        )
    for an in analyses:
        activity.append(
            ActivityItem(
                kind="analysis", at=an.created_at, account_id=an.account_id,
                account_name=by_id[an.account_id].name,
                text=f"Scored {an.intent_score}/100 · {an.stage}",
            )
        )
    for e in emails:
        activity.append(
            ActivityItem(
                kind="email_drafted", at=e.created_at, account_id=e.account_id,
                account_name=by_id[e.account_id].name, text=f"Drafted “{e.subject}”",
            )
        )
        if e.sent_at:
            activity.append(
                ActivityItem(
                    kind="email_sent", at=e.sent_at, account_id=e.account_id,
                    account_name=by_id[e.account_id].name, text=f"Sent “{e.subject}”",
                )
            )
    activity.sort(key=lambda a: a.at, reverse=True)

    recent = sorted(signals, key=lambda s: s.created_at, reverse=True)[:6]
    threshold = settings.hot_score_threshold

    return DashboardStats(
        accounts=len(accounts),
        contacts=sum(len(a.contacts) for a in accounts),
        signals=len(signals),
        emails=len(emails),
        emails_sent=status_counts["sent"],
        analyzed_accounts=len(analyzed),
        avg_intent_score=(
            round(sum(s.intent_score for s in analyzed) / len(analyzed), 1) if analyzed else None
        ),
        hot_accounts=sum(1 for s in analyzed if s.intent_score >= threshold),
        hot_threshold=threshold,
        stage_distribution=[StageCount(stage=k, count=v) for k, v in counts.items()],
        top_accounts=sorted(analyzed, key=lambda s: s.intent_score, reverse=True)[:5],
        recent_signals=[
            SignalWithAccount(
                **SignalRead.model_validate(sig).model_dump(),
                account_name=by_id[sig.account_id].name,
                label=SIGNAL_TYPES.get(sig.type, SIGNAL_TYPES["other"])["label"],
            )
            for sig in recent
        ],
        signal_mix=signal_mix,
        email_pipeline=EmailPipeline(**status_counts),
        roi=Roi(
            research_runs=len(analyses),
            emails_generated=len(emails),
            minutes_per_research=settings.minutes_saved_per_research,
            minutes_per_email=settings.minutes_saved_per_email,
            hours_saved=round(minutes / 60, 1),
        ),
        action_queue=queue[:8],
        weekly=[WeekPoint(week_start=w, **trend[w]) for w in weeks],
        activity=activity[:12],
    )
