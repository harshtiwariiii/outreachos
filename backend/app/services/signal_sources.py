"""Connectors that find buyer signals on their own, from free public sources:

* Hiring – the public job-board APIs of Greenhouse and Lever. Open sales roles
  (SDR, BDR, account executive, …) become a `hiring_trend` signal.
* News – Google News RSS. Headlines that name the company and match a pattern
  (raises / launches / appoints / expands …) become typed signals.

Every connector signal carries an `external_id`, so a refresh never adds the same
event twice, and nothing is invented: each signal links to its source.
"""

from __future__ import annotations

import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from . import net

log = logging.getLogger(__name__)

NEWS_MAX_AGE_DAYS = 90
NEWS_MAX_ITEMS = 40
# Fictional / reserved domains never belong to a real job board.
RESERVED_TLDS = (".example", ".test", ".invalid", ".localhost", ".local")

SALES_ROLE = re.compile(
    r"\b(sdr|bdr|sales development|business development|account executive|"
    r"account manager|sales manager|head of sales|vp,? sales|vp of sales|revenue operations|"
    r"revops|sales operations|inside sales|outbound)\b",
    re.I,
)

# Ordered: the first matching pattern decides the signal type.
NEWS_RULES: list[tuple[str, re.Pattern]] = [
    ("funding_round", re.compile(
        r"\b(raises?|raised|funding round|series [a-g]\b|seed round|secures? \$|"
        r"closes? \$|investment led by|valuation)", re.I)),
    ("leadership_change", re.compile(
        r"\b(appoints?|appointed|names? .{0,40}\b(ceo|cro|cfo|cto|coo|chief|president|vp)\b|"
        r"new (ceo|cro|cfo|cto|chief)|joins as|hires? .{0,40} as (ceo|cro|chief|vp))", re.I)),
    ("expansion", re.compile(
        r"\b(expands?|expansion|opens? (a |an |its )?(new )?(office|hub|headquarters)|"
        r"enters? .{0,30} market)", re.I)),
    ("product_launch", re.compile(
        r"\b(launch(es|ed)?|unveils?|introduces?|rolls? out|debuts?|releases?|"
        r"announces? (new|the launch))\b", re.I)),
    ("tech_stack_change", re.compile(
        r"\b(migrates? to|adopts?|selects?|partners? with|partnership with|integrates? with)\b", re.I)),
]

SOURCE_LABEL = {"greenhouse": "Greenhouse jobs", "lever": "Lever jobs"}


@dataclass
class FoundSignal:
    type: str
    detail: str
    source: str
    url: str | None
    external_id: str
    occurred_at: datetime | None


@dataclass
class RefreshResult:
    account_id: int
    added: list[models.Signal] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- job boards
def board_candidates(account: models.Account) -> list[str]:
    """Slugs to try. An explicit `job_board` wins; otherwise guess from the
    website domain (never for reserved / fictional domains)."""
    if account.job_board:
        return [account.job_board.strip().lower()]
    website = (account.website or "").strip()
    if not website:
        return []
    host = (urlsplit(website if "://" in website else f"https://{website}").hostname or "").lower()
    host = host.removeprefix("www.")
    if not host or host.endswith(RESERVED_TLDS):
        return []
    label = host.split(".")[0]
    return list(dict.fromkeys([label, label.replace("-", "")]))


def _greenhouse_jobs(slug: str) -> list[dict[str, Any]] | None:
    data = net.get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    if not data:
        return None
    return [
        {"id": str(j.get("id")), "title": (j.get("title") or "").strip(), "url": j.get("absolute_url"),
         "updated": j.get("updated_at")}
        for j in data.get("jobs", [])
    ]


def _lever_jobs(slug: str) -> list[dict[str, Any]] | None:
    data = net.get_json(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
    if data is None or not isinstance(data, list):
        return None
    return [
        {"id": str(j.get("id")), "title": (j.get("text") or "").strip(), "url": j.get("hostedUrl"),
         "updated": j.get("createdAt")}
        for j in data
    ]


def find_job_board(slugs: list[str]) -> tuple[str, str, list[dict[str, Any]]] | None:
    for slug in slugs:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,80}", slug):
            continue
        for source, fetch in (("greenhouse", _greenhouse_jobs), ("lever", _lever_jobs)):
            try:
                jobs = fetch(slug)
            except (requests.RequestException, ValueError) as exc:
                log.info("Job board %s/%s failed: %s", source, slug, exc)
                continue
            if jobs is not None:
                return source, slug, jobs
    return None


def hiring_signal(source: str, slug: str, jobs: list[dict[str, Any]]) -> FoundSignal | None:
    sales = [j for j in jobs if SALES_ROLE.search(j["title"])]
    if not sales:
        return None
    titles = sorted({j["title"] for j in sales})
    example = ", ".join(titles[:3]) + ("…" if len(titles) > 3 else "")
    # One signal per distinct set of open sales roles: a new posting creates a new
    # signal, an unchanged board does not.
    fingerprint = hashlib.sha256(",".join(sorted(j["id"] for j in sales)).encode()).hexdigest()[:16]
    detail = (f"{len(sales)} open sales role{'s' if len(sales) != 1 else ''} "
              f"({len(jobs)} jobs in total): {example}")
    url = (f"https://boards.greenhouse.io/{slug}" if source == "greenhouse"
           else f"https://jobs.lever.co/{slug}")
    return FoundSignal(
        type="hiring_trend", detail=detail[:2000], source=SOURCE_LABEL[source], url=url,
        external_id=f"jobs:{source}:{slug}:{fingerprint}", occurred_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------- news
def classify_headline(title: str, subject_end: int | None = None) -> str | None:
    """Signal type for a headline. With subject_end, the action word must come
    after the company name ("Acme raises…", not "Rival launches… with Acme")."""
    for signal_type, pattern in NEWS_RULES:
        match = pattern.search(title)
        if match and (subject_end is None or match.start() >= subject_end):
            return signal_type
    return None


def _company_mention(company: str, title: str) -> re.Match | None:
    suffix = r"\b(inc|ltd|llc|gmbh|corp|corporation|co|plc|limited)\.?$"
    core = re.sub(suffix, "", company.strip(), flags=re.I).strip(" ,.")
    if not core:
        return None
    # "(?![\w-])": "Acme-backed startup launches…" is about the startup, not Acme
    return re.search(rf"(?<!\w){re.escape(core)}(?![\w-])", title, re.I)


def parse_news_rss(xml_text: str, company: str, now: datetime | None = None) -> list[FoundSignal]:
    now = now or datetime.now(timezone.utc)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    found: list[FoundSignal] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link).strip()
        publisher = (item.findtext("source") or "").strip()
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            published = None
        # Google appends " - Publisher" to titles
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        mention = _company_mention(company, title) if title and guid else None
        if mention is None:
            continue
        if published and now - published > timedelta(days=NEWS_MAX_AGE_DAYS):
            continue
        signal_type = classify_headline(title, subject_end=mention.end())
        if not signal_type:
            continue
        found.append(FoundSignal(
            type=signal_type, detail=title[:2000],
            source=f"News · {publisher}"[:120] if publisher else "News",
            url=link[:500] or None,
            external_id=f"news:{hashlib.sha256(guid.encode()).hexdigest()[:24]}",
            occurred_at=published,
        ))
        if len(found) >= NEWS_MAX_ITEMS:
            break
    return found


def fetch_news(company: str) -> list[FoundSignal]:
    xml_text = net.get_text(
        "https://news.google.com/rss/search",
        params={"q": f'"{company}"', "hl": "en-US", "gl": "US", "ceid": "US:en"},
    )
    return parse_news_rss(xml_text, company)


# ---------------------------------------------------------------- refresh
def _collect(account_name: str, slugs: list[str]) -> tuple[list[FoundSignal], list[str], list[str]]:
    """Network part – runs without a database session so many accounts can run in parallel."""
    found: list[FoundSignal] = []
    checked: list[str] = []
    errors: list[str] = []
    if slugs:
        board = find_job_board(slugs)
        if board:
            source, slug, jobs = board
            checked.append(f"{SOURCE_LABEL[source]} ({slug})")
            sig = hiring_signal(source, slug, jobs)
            if sig:
                found.append(sig)
        else:
            checked.append("Job boards (no Greenhouse or Lever board found)")
    try:
        found.extend(fetch_news(account_name))
        checked.append("Google News")
    except requests.RequestException as exc:
        errors.append(f"News: {exc.__class__.__name__}")
    return found, checked, errors


NEWS_DEDUPE_DAYS = 7


def _store(db: Session, account: models.Account, found: list[FoundSignal]) -> list[models.Signal]:
    rows = db.execute(
        select(models.Signal.external_id, models.Signal.type, models.Signal.occurred_at).where(
            models.Signal.account_id == account.id, models.Signal.external_id.is_not(None)
        )
    ).all()
    existing = {r.external_id for r in rows}
    # Many outlets cover the same event: keep one news signal per type per week,
    # so one story doesn't count three times towards the score.
    news_seen = [(r.type, r.occurred_at) for r in rows if r.external_id.startswith("news:") and r.occurred_at]
    window = timedelta(days=NEWS_DEDUPE_DAYS)
    added = []
    for f in sorted(found, key=lambda x: x.occurred_at or datetime.min.replace(tzinfo=timezone.utc)):
        if f.external_id in existing:
            continue
        if f.external_id.startswith("news:") and f.occurred_at and any(
            t == f.type and abs(f.occurred_at - at.replace(tzinfo=at.tzinfo or timezone.utc)) < window
            for t, at in news_seen
        ):
            continue
        existing.add(f.external_id)
        if f.external_id.startswith("news:") and f.occurred_at:
            news_seen.append((f.type, f.occurred_at))
        sig = models.Signal(
            account_id=account.id, type=f.type, detail=f.detail, source=f.source, url=f.url,
            external_id=f.external_id, occurred_at=f.occurred_at,
        )
        db.add(sig)
        added.append(sig)
    db.commit()
    for sig in added:
        db.refresh(sig)
    return added


def refresh_account(db: Session, account: models.Account) -> RefreshResult:
    found, checked, errors = _collect(account.name, board_candidates(account))
    result = RefreshResult(account_id=account.id, checked=checked, errors=errors)
    result.added = _store(db, account, found)
    return result


def refresh_accounts(db: Session, accounts: list[models.Account], workers: int = 6) -> list[RefreshResult]:
    jobs = [(a, a.name, board_candidates(a)) for a in accounts]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        collected = list(pool.map(lambda j: _collect(j[1], j[2]), jobs))
    results = []
    for (account, _, _), (found, checked, errors) in zip(jobs, collected, strict=True):
        result = RefreshResult(account_id=account.id, checked=checked, errors=errors)
        result.added = _store(db, account, found)
        results.append(result)
    return results
