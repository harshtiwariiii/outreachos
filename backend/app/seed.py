"""Demo data so the app looks alive on first run.

    python -m app.seed            # seed + quick rule-based scores
    python -m app.seed --ai       # seed + full LLM analysis (slower)
    python -m app.seed --reset    # wipe the database first

All companies and people are fictional.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models
from .agents import rag
from .db import Base, SessionLocal, engine, init_db
from .services import pipeline


def _ago(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


DEMO_ACCOUNTS = [
    {
        "account": {
            "name": "Northwind Analytics",
            "industry": "B2B SaaS",
            "website": "northwind-analytics.example",
            "size": "200-500",
            "location": "Austin, TX",
            "description": "Product analytics platform for mid-market e-commerce brands.",
        },
        "contacts": [
            ("Priya Raman", "VP of Sales", "priya.raman@northwind-analytics.example"),
            ("Marcus Webb", "Head of Sales Development", "marcus.webb@northwind-analytics.example"),
        ],
        "signals": [
            ("funding_round", "Raised a $40M Series B led by a growth fund", "Press release", 6),
            ("hiring_trend", "12 open SDR and AE roles posted in the last 30 days", "Job boards", 10),
            ("tech_stack_change", "Evaluating sales engagement tools after a CRM migration", "G2", 15),
        ],
        "email": ("meeting_booked", 9),
        "knowledge": (
            "Discovery call notes",
            "Marcus said reps spend nearly half their week researching accounts by hand before "
            "any outreach. Leadership has a board target to triple pipeline after the Series B. "
            "They currently stitch together spreadsheets, LinkedIn and a legacy sequencing tool, "
            "and reply rates have dropped below 2%. Priya owns the budget and wants a pilot "
            "with measurable pipeline impact within one quarter.",
        ),
    },
    {
        "account": {
            "name": "Cobalt Ledger",
            "industry": "Fintech",
            "website": "cobaltledger.example",
            "size": "500-1000",
            "location": "London, UK",
            "description": "Spend-management and corporate cards for scale-ups.",
        },
        "contacts": [
            ("Elena Petrova", "Chief Revenue Officer", "elena@cobaltledger.example"),
            ("Tom Okafor", "Revenue Operations Lead", "tom.okafor@cobaltledger.example"),
        ],
        "signals": [
            ("expansion", "Launching in Germany and the Nordics this quarter", "Company blog", 12),
            ("leadership_change", "Hired a new CRO from a public SaaS company", "LinkedIn", 25),
            ("competitor_mention", "Compared two outbound platforms on a review site", "Review site", 4),
        ],
        "email": ("approved", None),
        "knowledge": (
            "Website – about page",
            "Cobalt Ledger helps finance teams at fast-growing companies control spend with smart "
            "corporate cards, approvals and real-time budgets. The company is expanding across Europe "
            "and needs to build outbound pipeline in markets where it has little brand awareness.",
        ),
    },
    {
        "account": {
            "name": "Quanta Shield",
            "industry": "Cybersecurity",
            "website": "quantashield.example",
            "size": "50-200",
            "location": "Tel Aviv, Israel",
            "description": "Cloud security posture management for regulated industries.",
        },
        "contacts": [("Noa Levi", "Director of Sales", "noa@quantashield.example")],
        "signals": [
            ("product_launch", "Launched an AI-driven compliance module", "Product Hunt", 20),
            ("website_visit", "Visited pricing and case-study pages 5 times", "Website analytics", 2),
        ],
        "email": ("draft", None),
        "knowledge": None,
    },
    {
        "account": {
            "name": "Brightlane Health",
            "industry": "Healthtech",
            "website": "brightlane.example",
            "size": "1000-5000",
            "location": "Boston, MA",
            "description": "Patient engagement software for hospital networks.",
        },
        "contacts": [("Daniel Kim", "Sales Operations Manager", "daniel.kim@brightlane.example")],
        "signals": [
            ("content_engagement", "Downloaded an outbound benchmarks report", "Content syndication", 40),
        ],
        "email": ("no_reply", 16),
        "knowledge": None,
    },
    {
        "account": {
            "name": "Verdant Logistics",
            "industry": "Logistics",
            "website": "verdantlogistics.example",
            "size": "200-500",
            "location": "Rotterdam, NL",
            "description": "Freight-matching marketplace for sustainable shipping.",
        },
        "contacts": [("Sofia Jansen", "Head of Growth", "sofia@verdantlogistics.example")],
        "signals": [
            ("hiring_trend", "Hiring their first 3 SDRs to build an outbound motion", "Job boards", 8),
            ("funding_round", "Closed a €15M Series A", "News", 70),
        ],
        "email": ("replied", 5),
        "knowledge": None,
    },
    {
        "account": {
            "name": "Pixelforge Studios",
            "industry": "Gaming",
            "website": "pixelforge.example",
            "size": "10-50",
            "location": "Montreal, Canada",
            "description": "Independent studio building co-op puzzle games.",
        },
        "contacts": [],
        "signals": [],
        "knowledge": None,
    },
]


def seed(db: Session, analyze: bool = True, use_llm: bool = False) -> int:
    """Insert demo data. Returns the number of accounts created."""
    for item in DEMO_ACCOUNTS:
        account = models.Account(**item["account"])
        account.contacts = [models.Contact(name=n, title=t, email=e) for n, t, e in item["contacts"]]
        account.signals = [
            models.Signal(type=ty, detail=d, source=src, occurred_at=_ago(days), created_at=_ago(days))
            for ty, d, src, days in item["signals"]
        ]
        db.add(account)
        db.commit()
        db.refresh(account)
        if item["knowledge"]:
            title, content = item["knowledge"]
            rag.add_document(db, account, title, content)
        if analyze:
            db.refresh(account)
            pipeline.analyze_account(db, account, use_llm=use_llm)
        if analyze and item.get("email"):
            status, sent_days_ago = item["email"]
            db.refresh(account)
            contact = account.contacts[0] if account.contacts else None
            email = pipeline.generate_email(
                db, account, contact, tone="professional", focus=None, use_llm=use_llm
            )
            email.status = status
            if sent_days_ago is not None:  # drafted, sent, then possibly an outcome
                email.created_at = _ago(sent_days_ago + 1)
                email.sent_at = _ago(sent_days_ago)
                email.sent_via = "manual"
                latest = account.latest_analysis
                email.score_at_send = latest.intent_score if latest else None
                if status != "sent":
                    email.outcome_at = _ago(max(sent_days_ago - 2, 0))
            db.commit()
    return len(DEMO_ACCOUNTS)


def is_empty(db: Session) -> bool:
    return (db.scalar(select(func.count()).select_from(models.Account)) or 0) == 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed OutreachOS with demo data")
    parser.add_argument("--ai", action="store_true", help="run full LLM analysis (slower)")
    parser.add_argument("--reset", action="store_true", help="drop all data first")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(bind=engine)
    init_db()
    with SessionLocal() as db:
        if not is_empty(db):
            print("Database already has accounts – use --reset to start fresh.")
            return
        n = seed(db, analyze=True, use_llm=args.ai)
        print(f"Seeded {n} demo accounts.")


if __name__ == "__main__":
    main()
