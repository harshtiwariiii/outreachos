import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models
from ..agents import rag
from ..core.auth import CurrentUser, current_user
from ..db import get_db
from ..schemas.account import (
    AccountCreate,
    AccountDetail,
    AccountSummary,
    AccountUpdate,
    AnalysisRead,
    BulkAnalyzeItem,
    BulkAnalyzeRequest,
    BulkAnalyzeResponse,
    BulkRefreshResponse,
    ContactCreate,
    ContactRead,
    EnrichPreview,
    EnrichPreviewRequest,
    EnrichRequest,
    EnrichResponse,
    ImportRequest,
    ImportResponse,
    KnowledgeCreate,
    KnowledgeRead,
    RefreshSignalsResponse,
    SignalCreate,
    SignalRead,
    Stage,
)
from ..services import enrich, net, pipeline, signal_sources
from .deps import (
    SUMMARY_LOAD,
    account_next_action,
    get_account_or_404,
    owner_filter,
    to_detail,
    to_summary,
)

router = APIRouter()


# ---------------------------------------------------------------- accounts
def _check_owner(db: Session, owner_id: int | None) -> None:
    if owner_id is not None:
        user = db.get(models.User, owner_id)
        if user is None or not user.active:
            raise HTTPException(status_code=422, detail="Owner must be an active team member")


@router.get("", response_model=list[AccountSummary])
def list_accounts(
    search: str | None = Query(default=None, max_length=100),
    stage: Stage | None = None,
    sort: Literal["intent", "recent", "name"] = "intent",
    owner: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(current_user),
):
    stmt = owner_filter(select(models.Account).options(*SUMMARY_LOAD), owner, user)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(models.Account.name.ilike(like), models.Account.industry.ilike(like)))
    summaries = [to_summary(a) for a in db.scalars(stmt).all()]
    if stage:
        summaries = [s for s in summaries if s.stage == stage]

    if sort == "name":
        summaries.sort(key=lambda s: s.name.lower())
    elif sort == "recent":
        summaries.sort(key=lambda s: s.created_at, reverse=True)
    else:
        summaries.sort(key=lambda s: (s.intent_score is not None, s.intent_score or 0), reverse=True)
    return summaries


@router.post("", response_model=AccountDetail, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)
):
    data = payload.model_dump()
    if data.get("owner_id") is None:
        data["owner_id"] = user.id
    _check_owner(db, data["owner_id"])
    account = models.Account(**data)
    db.add(account)
    db.commit()
    db.refresh(account)
    return to_detail(account)


# ---------------------------------------------------------------- bulk / CSV
# (declared before "/{account_id}" routes so the literal paths win)
def _is_stale(account: models.Account) -> bool:
    """Never scored, or new signals have arrived since the last score."""
    return account.latest_analysis is None or account_next_action(account).code == "reanalyze"


@router.post("/analyze-all", response_model=BulkAnalyzeResponse)
def analyze_all(payload: BulkAnalyzeRequest | None = None, db: Session = Depends(get_db)):
    """Run the agent pipeline over many accounts (all of them by default).
    With only_stale=true, skips accounts whose latest analysis is still current."""
    payload = payload or BulkAnalyzeRequest()
    stmt = select(models.Account).options(*SUMMARY_LOAD).order_by(models.Account.id)
    if payload.account_ids:
        stmt = stmt.where(models.Account.id.in_(payload.account_ids))
    results = []
    for account in db.scalars(stmt).all():
        if payload.only_stale and not _is_stale(account):
            continue
        analysis = pipeline.analyze_account(db, account)
        results.append(
            BulkAnalyzeItem(
                account_id=account.id,
                name=account.name,
                intent_score=analysis.intent_score,
                stage=analysis.stage,
                engine=analysis.engine,
            )
        )
    return BulkAnalyzeResponse(analyzed=len(results), results=results)


EXPORT_COLUMNS = [
    "name", "industry", "website", "size", "location", "description", "owner",
    "intent_score", "stage", "contacts", "signals", "emails", "next_action", "last_analyzed_at",
]
IMPORT_COLUMNS = ["name", "industry", "website", "size", "location", "description"]
MAX_IMPORT_ROWS = 1000


def _csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/export", response_class=Response)
def export_accounts(db: Session = Depends(get_db)):
    """Download every account with its latest score as CSV (opens in Excel / Sheets)."""
    accounts = db.scalars(select(models.Account).options(*SUMMARY_LOAD)).all()
    rows = sorted(
        (to_summary(a) for a in accounts),
        key=lambda s: (s.intent_score is None, -(s.intent_score or 0)),
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_COLUMNS)
    for s in rows:
        writer.writerow(
            _csv_safe(v)
            for v in [
                s.name, s.industry, s.website, s.size, s.location, s.description, s.owner_name,
                s.intent_score, s.stage, s.contact_count, s.signal_count, s.email_count,
                s.next_action.label if s.next_action else "",
                s.last_analyzed_at.isoformat() if s.last_analyzed_at else "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="outreachos-accounts.csv"'},
    )


@router.post("/refresh-signals", response_model=BulkRefreshResponse)
def refresh_all_signals(
    owner: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(current_user),
):
    """Look for new hiring and news signals for every account (or one owner's)."""
    accounts = db.scalars(owner_filter(select(models.Account).order_by(models.Account.id), owner, user)).all()
    results = signal_sources.refresh_accounts(db, list(accounts))
    out = [_refresh_response(r) for r in results]
    return BulkRefreshResponse(accounts=len(out), added=sum(len(r.added) for r in out), results=out)


@router.post("/enrich-preview", response_model=EnrichPreview)
def enrich_preview(payload: EnrichPreviewRequest):
    """Read a company website and suggest name, description and industry."""
    try:
        info = enrich.enrich_website(payload.website)
    except net.FetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return EnrichPreview(
        website=info.website, name=info.name, description=info.description,
        industry=info.industry, title=info.title, engine=info.engine,
    )


@router.post("/import", response_model=ImportResponse)
def import_accounts(
    payload: ImportRequest, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)
):
    """Bulk-create accounts from CSV text. Needs a header row with at least `name`;
    other recognised columns: industry, website, size, location, description.
    Rows whose name already exists are skipped."""
    reader = csv.DictReader(io.StringIO(payload.csv.lstrip("\ufeff")))
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    if "name" not in headers:
        raise HTTPException(status_code=422, detail="CSV needs a header row with a 'name' column")

    existing = {n.lower() for n in db.scalars(select(models.Account.name)).all()}
    created, skipped, errors = 0, 0, []
    for line_no, raw in enumerate(reader, start=2):
        if line_no - 1 > MAX_IMPORT_ROWS:
            errors.append(f"Stopped after {MAX_IMPORT_ROWS} rows")
            break
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        data = {col: row.get(col) or None for col in IMPORT_COLUMNS}
        if not data["name"]:
            errors.append(f"Line {line_no}: missing name")
            continue
        if data["name"].lower() in existing:
            skipped += 1
            continue
        try:
            account = models.Account(**AccountCreate(**data).model_dump())
            account.owner_id = user.id
        except ValidationError as exc:
            errors.append(f"Line {line_no}: {exc.errors()[0]['msg']}")
            continue
        db.add(account)
        existing.add(data["name"].lower())
        created += 1
    db.commit()
    return ImportResponse(created=created, skipped=skipped, errors=errors[:20])


@router.get("/{account_id}", response_model=AccountDetail)
def get_account(account_id: int, db: Session = Depends(get_db)):
    return to_detail(get_account_or_404(db, account_id))


@router.patch("/{account_id}", response_model=AccountDetail)
def update_account(account_id: int, payload: AccountUpdate, db: Session = Depends(get_db)):
    account = get_account_or_404(db, account_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)  # name can't be cleared
    if "owner_id" in changes:
        _check_owner(db, changes["owner_id"])
    for key, value in changes.items():
        setattr(account, key, value)
    db.commit()
    db.refresh(account)
    return to_detail(account)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: int, db: Session = Depends(get_db)):
    db.delete(get_account_or_404(db, account_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- AI pipeline
@router.post("/{account_id}/analyze", response_model=AnalysisRead)
def analyze_account(account_id: int, db: Session = Depends(get_db)):
    """Run RAG retrieval -> Research Agent -> Scoring Agent and store the result."""
    return pipeline.analyze_account(db, get_account_or_404(db, account_id))


@router.get("/{account_id}/analyses", response_model=list[AnalysisRead])
def list_analyses(account_id: int, db: Session = Depends(get_db)):
    return get_account_or_404(db, account_id).analyses


# ---------------------------------------------------------------- contacts
@router.post("/{account_id}/contacts", response_model=ContactRead, status_code=201)
def add_contact(account_id: int, payload: ContactCreate, db: Session = Depends(get_db)):
    account = get_account_or_404(db, account_id)
    contact = models.Contact(account_id=account.id, **payload.model_dump())
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@router.delete("/{account_id}/contacts/{contact_id}", status_code=204)
def delete_contact(account_id: int, contact_id: int, db: Session = Depends(get_db)):
    _delete_child(db, models.Contact, account_id, contact_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- signals
@router.post("/{account_id}/signals", response_model=SignalRead, status_code=201)
def add_signal(account_id: int, payload: SignalCreate, db: Session = Depends(get_db)):
    account = get_account_or_404(db, account_id)
    signal = models.Signal(account_id=account.id, **payload.model_dump())
    db.add(signal)
    db.commit()
    db.refresh(signal)
    return signal


def _refresh_response(result: signal_sources.RefreshResult) -> RefreshSignalsResponse:
    return RefreshSignalsResponse(
        account_id=result.account_id,
        added=[SignalRead.model_validate(s) for s in result.added],
        checked=result.checked,
        errors=result.errors,
    )


@router.post("/{account_id}/signals/refresh", response_model=RefreshSignalsResponse)
def refresh_signals(account_id: int, db: Session = Depends(get_db)):
    """Look for new hiring (Greenhouse / Lever) and news signals for this account."""
    return _refresh_response(signal_sources.refresh_account(db, get_account_or_404(db, account_id)))


@router.delete("/{account_id}/signals/{signal_id}", status_code=204)
def delete_signal(account_id: int, signal_id: int, db: Session = Depends(get_db)):
    _delete_child(db, models.Signal, account_id, signal_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- knowledge (RAG)
@router.get("/{account_id}/knowledge", response_model=list[KnowledgeRead])
def list_knowledge(account_id: int, db: Session = Depends(get_db)):
    return get_account_or_404(db, account_id).documents


@router.post("/{account_id}/knowledge", response_model=KnowledgeRead, status_code=201)
def add_knowledge(account_id: int, payload: KnowledgeCreate, db: Session = Depends(get_db)):
    account = get_account_or_404(db, account_id)
    return rag.add_document(db, account, payload.title, payload.content)


@router.delete("/{account_id}/knowledge/{doc_id}", status_code=204)
def delete_knowledge(account_id: int, doc_id: int, db: Session = Depends(get_db)):
    _delete_child(db, models.KnowledgeDoc, account_id, doc_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- enrichment
@router.post("/{account_id}/enrich", response_model=EnrichResponse)
def enrich_account(account_id: int, payload: EnrichRequest | None = None, db: Session = Depends(get_db)):
    """Read the account's website: fill in an empty description / industry and save
    the page text to the knowledge base (replacing an earlier website snapshot)."""
    payload = payload or EnrichRequest()
    account = get_account_or_404(db, account_id)
    if not account.website:
        raise HTTPException(status_code=422, detail="Add the company website first")
    try:
        info = enrich.enrich_website(account.website)
    except net.FetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    updated = []
    for field in ("description", "industry"):
        value = getattr(info, field)
        if value and (payload.overwrite or not getattr(account, field)):
            setattr(account, field, value)
            updated.append(field)
    title = f"Website – {info.host}"[:200]
    for doc in list(account.documents):
        if doc.title == title:
            db.delete(doc)
    db.commit()
    doc = rag.add_document(db, account, title, info.text)
    db.refresh(account)
    return EnrichResponse(
        account=to_detail(account),
        preview=EnrichPreview(
            website=info.website, name=info.name, description=info.description,
            industry=info.industry, title=info.title, engine=info.engine,
        ),
        updated_fields=updated,
        knowledge_doc_id=doc.id,
    )


def _delete_child(db: Session, model, account_id: int, child_id: int) -> None:
    obj = db.get(model, child_id)
    if obj is None or obj.account_id != account_id:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(obj)
    db.commit()
