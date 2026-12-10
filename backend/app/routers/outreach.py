
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models
from ..agents.outreach_agent import run_outreach
from ..db import get_db
from ..models import utcnow
from ..schemas.outreach import (
    OUTCOME_STATUSES,
    CheckRepliesResponse,
    EmailGenerateRequest,
    EmailRead,
    EmailStatus,
    EmailUpdate,
    FollowUpRequest,
    OutreachRequest,
    OutreachResponse,
)
from ..services import inbox, mailer, pipeline
from .deps import get_account_or_404

router = APIRouter()


def to_email_read(e: models.OutreachEmail) -> EmailRead:
    return EmailRead(
        id=e.id,
        account_id=e.account_id,
        account_name=e.account.name,
        contact_id=e.contact_id,
        contact_name=e.contact.name if e.contact else None,
        contact_title=e.contact.title if e.contact else None,
        contact_email=e.contact.email if e.contact else None,
        subject=e.subject,
        body=e.body,
        tone=e.tone,
        status=e.status,
        engine=e.engine,
        created_at=e.created_at,
        sent_at=e.sent_at,
        parent_id=e.parent_id,
        step=e.step or 1,
        score_at_send=e.score_at_send,
        sent_via=e.sent_via,
        outcome_at=e.outcome_at,
    )


def _get_email(db: Session, email_id: int) -> models.OutreachEmail:
    email = db.get(models.OutreachEmail, email_id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return email


def mark_sent(db: Session, email: models.OutreachEmail, via: str) -> None:
    email.status = "sent"
    email.sent_at = utcnow()
    email.sent_via = via
    email.outcome_at = None
    latest = email.account.latest_analysis
    email.score_at_send = latest.intent_score if latest else None
    # sending a follow-up means the previous email got no reply
    parent = db.get(models.OutreachEmail, email.parent_id) if email.parent_id else None
    if parent is not None and parent.status == "sent":
        parent.status, parent.outcome_at = "no_reply", utcnow()


@router.post("/generate", response_model=EmailRead, status_code=201)
def generate_email(payload: EmailGenerateRequest, db: Session = Depends(get_db)):
    """Outreach Agent: draft a personalised email using the latest account analysis."""
    account = get_account_or_404(db, payload.account_id)
    contact = None
    if payload.contact_id is not None:
        contact = db.get(models.Contact, payload.contact_id)
        if contact is None or contact.account_id != account.id:
            raise HTTPException(status_code=404, detail="Contact not found for this account")
    email = pipeline.generate_email(db, account, contact, payload.tone, payload.focus)
    return to_email_read(email)


@router.get("/emails", response_model=list[EmailRead])
def list_emails(
    account_id: int | None = None,
    status: EmailStatus | None = None,
    db: Session = Depends(get_db),
):
    stmt = (
        select(models.OutreachEmail)
        .options(
            selectinload(models.OutreachEmail.account),
            selectinload(models.OutreachEmail.contact),
        )
        .order_by(models.OutreachEmail.created_at.desc())
    )
    if account_id is not None:
        stmt = stmt.where(models.OutreachEmail.account_id == account_id)
    if status is not None:
        stmt = stmt.where(models.OutreachEmail.status == status)
    return [to_email_read(e) for e in db.scalars(stmt).all()]


@router.patch("/emails/{email_id}", response_model=EmailRead)
def update_email(email_id: int, payload: EmailUpdate, db: Session = Depends(get_db)):
    """Edit a draft, or move an email through draft → approved → sent → outcome
    (replied, meeting booked, no reply, bounced)."""
    email = _get_email(db, email_id)
    changes = payload.model_dump(exclude_unset=True)
    new_status = changes.pop("status", None)
    if new_status and new_status != email.status:
        if new_status == "sent":
            if email.status in OUTCOME_STATUSES:
                email.status, email.outcome_at = "sent", None  # undo an outcome
            else:
                mark_sent(db, email, "manual")
        elif new_status in OUTCOME_STATUSES:
            if email.sent_at is None:
                raise HTTPException(status_code=409, detail="Mark the email as sent first")
            email.status, email.outcome_at = new_status, utcnow()
        else:  # back to draft / approved
            email.status = new_status
            email.sent_at = email.outcome_at = email.score_at_send = email.sent_via = None
    if ("subject" in changes or "body" in changes) and email.sent_at is not None:
        raise HTTPException(status_code=409, detail="Sent emails can't be edited")
    for key, value in changes.items():
        setattr(email, key, value)
    db.commit()
    db.refresh(email)
    return to_email_read(email)


@router.post("/emails/{email_id}/follow-up", response_model=EmailRead, status_code=201)
def follow_up(email_id: int, payload: FollowUpRequest | None = None, db: Session = Depends(get_db)):
    """Draft the next email in the thread for a sent email that got no reply."""
    payload = payload or FollowUpRequest()
    parent = _get_email(db, email_id)
    if parent.status not in ("sent", "no_reply"):
        raise HTTPException(status_code=409, detail="Only sent emails without a reply can be followed up")
    existing = db.scalar(
        select(models.OutreachEmail).where(
            models.OutreachEmail.parent_id == parent.id,
            models.OutreachEmail.status.in_(("draft", "approved")),
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="A follow-up draft already exists for this email")
    return to_email_read(pipeline.generate_follow_up(db, parent, payload.tone))


@router.post("/emails/{email_id}/send", response_model=EmailRead)
def send_email(email_id: int, db: Session = Depends(get_db)):
    """Send an approved email over SMTP (needs SMTP_* settings and a contact email)."""
    email = _get_email(db, email_id)
    if email.status != "approved":
        raise HTTPException(status_code=409, detail="Approve the email before sending it")
    if not email.contact or not email.contact.email:
        raise HTTPException(status_code=422, detail="This email has no recipient address")
    parent = db.get(models.OutreachEmail, email.parent_id) if email.parent_id else None
    try:
        message_id = mailer.send(
            email.contact.email, email.subject, email.body,
            in_reply_to=parent.message_id if parent else None,
        )
    except mailer.MailError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    mark_sent(db, email, "smtp")
    email.message_id = message_id
    db.commit()
    db.refresh(email)
    return to_email_read(email)


@router.post("/check-replies", response_model=CheckRepliesResponse)
def check_replies(db: Session = Depends(get_db)):
    """Look in the IMAP inbox for replies to (and bounces of) emails sent from here."""
    try:
        result = inbox.check_replies(db)
    except inbox.InboxError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return CheckRepliesResponse(checked=result.checked, replied=result.replied, bounced=result.bounced)


@router.delete("/emails/{email_id}", status_code=204)
def delete_email(email_id: int, db: Session = Depends(get_db)):
    email = _get_email(db, email_id)
    db.delete(email)
    db.commit()
    return Response(status_code=204)


@router.post("", response_model=OutreachResponse)
def quick_outreach(req: OutreachRequest):
    """Stateless email generation (no account required) – used by the Intent Lab."""
    ctx = {
        "company": req.company,
        "contact_name": req.name,
        "pain_points": [req.pain],
    }
    result, engine = run_outreach(ctx, req.tone)
    reasoning = (
        "Generated by the AI model from the provided context."
        if engine == "llm"
        else "LLM unavailable – generated from a rule-based template."
    )
    return OutreachResponse(**result, engine=engine, reasoning=reasoning)
