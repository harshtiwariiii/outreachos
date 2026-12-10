"""Deterministic, explainable logic used alongside (and as a fallback for) the LLM.

The rule-based score is always computed so that every intent score is
anchored to concrete signals, even when the LLM is offline.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..core.config import settings

STAGES = ["awareness", "interest", "consideration", "decision"]

SIGNAL_TYPES: dict[str, dict[str, Any]] = {
    "funding_round": {
        "label": "Funding round",
        "weight": 25,
        "pain": "Pressure to turn new funding into pipeline growth quickly",
    },
    "hiring_trend": {
        "label": "Hiring trend",
        "weight": 20,
        "pain": "Ramping new reps fast without losing pipeline quality",
    },
    "tech_stack_change": {
        "label": "Tech stack change",
        "weight": 20,
        "pain": "Fragmented sales tooling and messy data during a stack change",
    },
    "leadership_change": {
        "label": "Leadership change",
        "weight": 15,
        "pain": "New leadership needs quick wins and visibility into pipeline",
    },
    "competitor_mention": {
        "label": "Competitor evaluation",
        "weight": 18,
        "pain": "Actively comparing vendors and building a business case",
    },
    "website_visit": {
        "label": "Website visit",
        "weight": 12,
        "pain": "Researching solutions for outbound efficiency",
    },
    "content_engagement": {
        "label": "Content engagement",
        "weight": 10,
        "pain": "Exploring best practices for modern outbound",
    },
    "product_launch": {
        "label": "Product launch",
        "weight": 10,
        "pain": "Need to generate demand for a newly launched product",
    },
    "expansion": {
        "label": "Market expansion",
        "weight": 15,
        "pain": "Building pipeline in new regions or segments from scratch",
    },
    "other": {"label": "Other", "weight": 5, "pain": None},
}

MAX_SIGNAL_WEIGHT = 50

# Weights edited on the "How scoring works" page. Loaded from the database by
# services.scoring_config; empty means "use the defaults above".
_weight_overrides: dict[str, int] = {}


def default_weight(signal_type: str) -> int:
    return SIGNAL_TYPES.get(signal_type, SIGNAL_TYPES["other"])["weight"]


def signal_weight(signal_type: str) -> int:
    key = signal_type if signal_type in SIGNAL_TYPES else "other"
    return _weight_overrides.get(key, default_weight(key))


def set_weight_overrides(weights: dict[str, int] | None) -> None:
    _weight_overrides.clear()
    for key, value in (weights or {}).items():
        if key in SIGNAL_TYPES and isinstance(value, int) and 0 <= value <= MAX_SIGNAL_WEIGHT:
            if value != default_weight(key):
                _weight_overrides[key] = value


def weight_overrides() -> dict[str, int]:
    return dict(_weight_overrides)


# Intent data the prospect doesn't know we have. It raises the score, but an
# email must never quote it ("I saw you visited our pricing page" kills replies
# and erodes trust) – only public events are fair game as an opener.
PRIVATE_SIGNAL_TYPES = {"website_visit", "content_engagement", "competitor_mention"}


def public_signals(signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in signals if s.get("type") not in PRIVATE_SIGNAL_TYPES]


DEFAULT_DECISION_MAKERS = [
    {"title": "VP of Sales", "persona": "economic_buyer"},
    {"title": "Head of Sales Development", "persona": "champion"},
    {"title": "Revenue Operations Manager", "persona": "influencer"},
]


STAGE_THRESHOLDS = {"interest": 25, "consideration": 50, "decision": 75}
ICP_BONUS_MAX = 20


def stage_for_score(score: int) -> str:
    for stage in ("decision", "consideration", "interest"):
        if score >= STAGE_THRESHOLDS[stage]:
            return stage
    return "awareness"


def _recency_factor(occurred_at: Any) -> float:
    if not occurred_at:
        return 1.0
    if isinstance(occurred_at, str):
        try:
            occurred_at = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError:
            return 1.0
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - occurred_at).days
    if age_days <= 30:
        return 1.0
    if age_days <= 90:
        return 0.7
    return 0.4


def icp_fit(profile: dict[str, Any]) -> float:
    """0..1 fit against the configured Ideal Customer Profile."""
    score = 0.3
    industry = str(profile.get("industry") or "").lower()
    if industry and any(i in industry or industry in i for i in settings.icp_industry_list):
        score += 0.4
    size = str(profile.get("size") or "").replace(" ", "")
    if size and size in settings.icp_size_list:
        score += 0.3
    return round(min(score, 1.0), 2)


def rule_score(signals: list[dict[str, Any]], icp_fit_score: float = 0.0) -> int:
    """Weighted, recency-decayed signal score plus an ICP-fit bonus (0..100)."""
    total = 0.0
    for s in signals:
        total += signal_weight(s.get("type", "other")) * _recency_factor(s.get("occurred_at"))
    total += max(0.0, min(icp_fit_score, 1.0)) * ICP_BONUS_MAX
    return int(round(min(total, 100)))


def pain_points_from_signals(signals: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    # public events first: they make the most natural email openers
    ordered = sorted(signals, key=lambda s: s.get("type") in PRIVATE_SIGNAL_TYPES)
    for s in ordered:
        pain = SIGNAL_TYPES.get(s.get("type", "other"), SIGNAL_TYPES["other"])["pain"]
        if pain and pain not in seen:
            seen.append(pain)
    return seen or ["Manual prospect research slows down outbound teams"]


def heuristic_research(profile: dict[str, Any], signals: list[dict[str, Any]]) -> dict[str, Any]:
    name = profile.get("name") or "This company"
    industry = profile.get("industry") or "their market"
    size = profile.get("size")
    description = (profile.get("description") or "").strip()
    overview = description or f"{name} operates in {industry}."
    if size and not description:
        overview += f" They have roughly {size} employees."
    shareable = public_signals(signals)
    if shareable:
        overview += f" Recent activity: {shareable[0].get('detail', '')}".rstrip()
    return {
        "company_overview": overview.strip(),
        "icp_fit_score": icp_fit(profile),
        "key_pain_points": pain_points_from_signals(signals)[:4],
        "decision_makers": DEFAULT_DECISION_MAKERS,
    }


def heuristic_reason(signals: list[dict[str, Any]], score: int) -> str:
    if not signals:
        return "No buyer signals recorded yet, so intent is based on ICP fit only."
    labels = [
        SIGNAL_TYPES.get(s.get("type", "other"), SIGNAL_TYPES["other"])["label"].lower()
        for s in signals[:3]
    ]
    joined = ", ".join(labels)
    return (
        f"Score of {score} driven by {len(signals)} signal(s), led by {joined}. "
        f"Stage: {stage_for_score(score)}."
    )


def next_action(
    *,
    signal_count: int,
    contact_count: int,
    stage: str | None,
    analyzed_at: datetime | None,
    latest_signal_at: datetime | None,
    email_statuses: list[str],
) -> dict[str, str]:
    """The single most useful thing a rep should do next for an account.

    Ordered so that the pipeline never stalls: get data -> analyse -> reach the
    right person -> draft -> approve -> send -> follow up.
    """

    def act(code: str, label: str, detail: str, priority: str) -> dict[str, str]:
        return {"code": code, "label": label, "detail": detail, "priority": priority}

    high_intent = stage in ("consideration", "decision")
    if analyzed_at is None:
        if signal_count == 0:
            return act("add_signals", "Add buyer signals", "No intent data yet – log a signal.", "low")
        return act("analyze", "Run AI analysis", "Signals are waiting to be scored.", "medium")
    if "replied" in email_statuses:
        return act("respond", "Respond to reply", "A prospect replied – answer personally.", "high")
    if latest_signal_at and latest_signal_at > analyzed_at:
        return act("reanalyze", "Re-analyze", "New signals since the last analysis.", "medium")
    if "approved" in email_statuses:
        return act("send", "Send approved email", "An approved draft is ready to go.", "high")
    if "draft" in email_statuses:
        return act("review", "Review draft", "An AI draft is waiting for approval.", "high")
    if "meeting_booked" in email_statuses:
        return act("meeting", "Prepare for meeting", "A meeting is booked – brief the AE.", "medium")
    if "sent" in email_statuses or "no_reply" in email_statuses:
        return act("follow_up", "Follow up", "No reply yet – draft the next touch.", "medium")
    if "bounced" in email_statuses:
        return act("fix_contact", "Fix bounced address", "An email bounced – find a new address.", "medium")
    if contact_count == 0:
        priority = "high" if high_intent else "low"
        return act("add_contact", "Add a decision maker", "No contacts on this account yet.", priority)
    if high_intent:
        return act("draft_email", "Draft outreach", "High intent and no outreach yet.", "high")
    if stage == "interest":
        return act("draft_email", "Draft outreach", "Warming up – a timely email could help.", "medium")
    return act("nurture", "Nurture", "Low intent – watch for new signals.", "low")


def template_email(ctx: dict[str, Any], tone: str = "professional") -> dict[str, str]:
    first_name = (ctx.get("contact_name") or "there").split(" ")[0]
    company = ctx.get("company") or "your team"
    pains = ctx.get("pain_points") or ["manual prospect research"]
    pain = pains[0].rstrip(".")
    trigger = ctx.get("top_signal")
    greeting = {"friendly": f"Hi {first_name},", "direct": f"{first_name},"}.get(
        tone, f"Hi {first_name},"
    )
    opener = (
        f"I saw the recent news from {company}: {trigger[0].lower() + trigger[1:].rstrip('.')}."
        if trigger
        else f"I've been following {company} for a while."
    )
    body = (
        f"{greeting}\n\n"
        f"{opener} Teams in that position often tell us their biggest challenge is "
        f"{pain[0].lower() + pain[1:]}.\n\n"
        f"{settings.seller_company} is {settings.seller_value_prop}.\n\n"
        f"Would you be open to a 15-minute call next week to see if it fits {company}?\n\n"
        f"Best,\nThe {settings.seller_company} team"
    )
    return {"subject": f"{company} + {settings.seller_company}: a quick idea", "body": body}


def template_follow_up(
    ctx: dict[str, Any], previous_subject: str, step: int, tone: str = "professional"
) -> dict[str, str]:
    """Rule-based follow-up used when the AI is offline. Step 2 is a short nudge;
    step 3 and later politely close the loop."""
    first_name = (ctx.get("contact_name") or "there").split(" ")[0]
    company = ctx.get("company") or "your team"
    pains = ctx.get("pain_points") or ["manual prospect research"]
    pain = pains[0].rstrip(".")
    greeting = f"{first_name}," if tone == "direct" else f"Hi {first_name},"
    if step <= 2:
        middle = (
            f"Following up on my last note in case it got buried. Teams like {company} often "
            f"mention {pain[0].lower() + pain[1:]} – if that is on your list this quarter, "
            f"{settings.seller_company} could help.\n\n"
            "Would a quick 15-minute call next week be useful?"
        )
    else:
        middle = (
            "I haven't heard back, so I'll assume the timing isn't right and close the loop "
            "for now.\n\n"
            "If improving outbound becomes a priority later, just reply to this email and I'll "
            "pick it up from there."
        )
    subject = previous_subject if previous_subject.lower().startswith("re:") else f"Re: {previous_subject}"
    body = f"{greeting}\n\n{middle}\n\nBest,\nThe {settings.seller_company} team"
    return {"subject": subject[:300], "body": body}


