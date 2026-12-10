from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..agents.heuristics import SIGNAL_TYPES, STAGE_THRESHOLDS, STAGES
from ..core.auth import CurrentUser, current_user
from ..core.config import settings
from ..db import get_db
from ..schemas.account import AccountSummary, NextAction, SignalRead
from .deps import SUMMARY_LOAD, owner_filter, to_summary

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
    replied: int = 0
    meeting_booked: int = 0
    no_reply: int = 0
    bounced: int = 0


class ScoreBand(BaseModel):
    stage: str
    min_score: int
    max_score: int
    delivered: int
    replied: int
    reply_rate: float | None


class OutreachResults(BaseModel):
    """Did the outreach work – and do higher intent scores really get more replies?"""

    delivered: int
    replied: int
    meetings: int
    bounced: int
    reply_rate: float | None
    meeting_rate: float | None
    by_score: list[ScoreBand]
    scored_sends: int  # delivered emails with a recorded score at send time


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
    kind: Literal["signal", "analysis", "email_drafted", "email_sent", "email_replied", "account"]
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
    outreach_results: OutreachResults
    roi: Roi
    action_queue: list[ActionItem]
    weekly: list[WeekPoint]
    activity: list[ActivityItem]


def _week_start(dt: datetime) -> datetime:
    day = dt.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


REPLIED = ("replied", "meeting_booked")


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def score_when_sent(email: models.OutreachEmail) -> int | None:
    """The stored score at send time, or – for emails sent before v1.3 stored it –
    the account's latest analysis made on or before the send date."""
    if email.score_at_send is not None or email.sent_at is None:
        return email.score_at_send
    analyses = email.account.analyses  # newest first
    before = [a for a in analyses if a.created_at <= email.sent_at]
    chosen = before[0] if before else (analyses[-1] if analyses else None)
    return chosen.intent_score if chosen else None


def outreach_results(emails: list[models.OutreachEmail]) -> OutreachResults:
    delivered = [e for e in emails if e.sent_at is not None and e.status != "bounced"]
    scores = {e.id: score_when_sent(e) for e in delivered}
    replied = [e for e in delivered if e.status in REPLIED]
    meetings = [e for e in delivered if e.status == "meeting_booked"]
    edges = [0, STAGE_THRESHOLDS["interest"], STAGE_THRESHOLDS["consideration"],
             STAGE_THRESHOLDS["decision"], 101]
    bands = []
    for stage, lo, hi in zip(STAGES, edges, edges[1:], strict=False):
        in_band = [e for e in delivered if scores[e.id] is not None and lo <= scores[e.id] < hi]
        got = sum(1 for e in in_band if e.status in REPLIED)
        bands.append(ScoreBand(stage=stage, min_score=lo, max_score=min(hi - 1, 100),
                               delivered=len(in_band), replied=got, reply_rate=_rate(got, len(in_band))))
    return OutreachResults(
        delivered=len(delivered),
        replied=len(replied),
        meetings=len(meetings),
        bounced=sum(1 for e in emails if e.status == "bounced"),
        reply_rate=_rate(len(replied), len(delivered)),
        meeting_rate=_rate(len(meetings), len(delivered)),
        by_score=bands,
        scored_sends=sum(b.delivered for b in bands),
    )


@router.get("", response_model=DashboardStats)
def get_dashboard(
    owner: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(current_user),
):
    stmt = select(models.Account).options(*SUMMARY_LOAD, selectinload(models.Account.documents))
    accounts = db.scalars(owner_filter(stmt, owner, user)).all()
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
    status_counts = {s: 0 for s in EmailPipeline.model_fields}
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
        if e.outcome_at and e.status in REPLIED:
            what = "Meeting booked" if e.status == "meeting_booked" else "Reply received"
            activity.append(
                ActivityItem(
                    kind="email_replied", at=e.outcome_at, account_id=e.account_id,
                    account_name=by_id[e.account_id].name, text=f"{what} on “{e.subject}”",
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
        emails_sent=sum(1 for e in emails if e.sent_at is not None),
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
        outreach_results=outreach_results(emails),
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
