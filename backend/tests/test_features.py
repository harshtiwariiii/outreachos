"""Tests for the management-facing features: next best action, bulk analysis,
CSV import/export, email send tracking, the richer dashboard and migrations."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, inspect, text

from app.agents.heuristics import next_action

NOW = datetime.now(timezone.utc)


def _action(**overrides):
    base = dict(
        signal_count=1, contact_count=1, stage="consideration",
        analyzed_at=NOW, latest_signal_at=NOW - timedelta(days=1), email_statuses=[],
    )
    base.update(overrides)
    return next_action(**base)["code"]


def test_next_action_walks_the_pipeline():
    assert _action(signal_count=0, analyzed_at=None) == "add_signals"
    assert _action(analyzed_at=None) == "analyze"
    assert _action(latest_signal_at=NOW + timedelta(minutes=1)) == "reanalyze"
    assert _action(contact_count=0) == "add_contact"
    assert _action() == "draft_email"
    assert _action(email_statuses=["draft"]) == "review"
    assert _action(email_statuses=["draft", "approved"]) == "send"
    assert _action(email_statuses=["sent"]) == "follow_up"
    assert _action(stage="awareness") == "nurture"


def test_summary_exposes_next_action(client, account):
    acc_id = account["id"]
    assert account["next_action"]["code"] == "add_signals"
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    assert client.get(f"/api/accounts/{acc_id}").json()["next_action"]["code"] == "analyze"
    client.post(f"/api/accounts/{acc_id}/analyze")
    # analysed, high intent, but nobody to email yet
    assert client.get("/api/accounts").json()[0]["next_action"]["code"] == "add_contact"


def test_analyze_all_and_only_stale(client):
    ids = []
    for name in ["A", "B", "C"]:
        acc = client.post("/api/accounts", json={"name": name, "industry": "Software"}).json()
        client.post(f"/api/accounts/{acc['id']}/signals", json={"type": "hiring_trend", "detail": "x"})
        ids.append(acc["id"])

    res = client.post("/api/accounts/analyze-all", json={"account_ids": ids[:2]}).json()
    assert res["analyzed"] == 2
    assert {r["account_id"] for r in res["results"]} == set(ids[:2])

    stale = client.post("/api/accounts/analyze-all", json={"only_stale": True}).json()
    assert [r["account_id"] for r in stale["results"]] == [ids[2]]

    # a brand-new account with no signals is still stale (never scored)
    fresh = client.post("/api/accounts", json={"name": "D"}).json()
    again = client.post("/api/accounts/analyze-all", json={"only_stale": True}).json()
    assert [r["account_id"] for r in again["results"]] == [fresh["id"]]

    # no body = everything
    assert client.post("/api/accounts/analyze-all").json()["analyzed"] == 4


def test_csv_import_skips_duplicates_and_reports_errors(client, account):
    csv_text = (
        "\ufeffName,Industry,Size,Website\n"
        "Globex,Fintech,200-500,globex.example\n"
        "acme corp,B2B SaaS,,\n"  # duplicate of the fixture (case-insensitive)
        ",Retail,,\n"  # missing name
        "Initech,Software,50-200,\n"
    )
    res = client.post("/api/accounts/import", json={"csv": csv_text}).json()
    assert res == {"created": 2, "skipped": 1, "errors": ["Line 4: missing name"]}
    names = {a["name"] for a in client.get("/api/accounts").json()}
    assert names == {"Acme Corp", "Globex", "Initech"}

    bad = client.post("/api/accounts/import", json={"csv": "company,industry\nX,Y\n"})
    assert bad.status_code == 422


def test_csv_export_is_formula_safe(client):
    client.post("/api/accounts", json={"name": "=HYPERLINK(\"evil\")", "industry": "Software"})
    resp = client.get("/api/accounts/export")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    lines = resp.text.strip().splitlines()
    assert lines[0].startswith("name,industry,website")
    assert lines[1].startswith("\"'=HYPERLINK")


def test_sent_at_is_tracked(client, account):
    acc_id = account["id"]
    email = client.post("/api/outreach/generate", json={"account_id": acc_id}).json()
    assert email["sent_at"] is None
    sent = client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "sent"}).json()
    assert sent["sent_at"] is not None
    back = client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "draft"}).json()
    assert back["sent_at"] is None


def test_dashboard_management_metrics(client):
    client.post("/api/system/seed")
    dash = client.get("/api/dashboard").json()

    assert dash["email_pipeline"] == {
        "draft": 1, "approved": 1, "sent": 0,
        "replied": 1, "meeting_booked": 1, "no_reply": 1, "bounced": 0,
    }
    assert dash["emails_sent"] == 3
    results = dash["outreach_results"]
    assert (results["delivered"], results["replied"], results["meetings"]) == (3, 2, 1)
    assert results["reply_rate"] == round(2 / 3, 3)
    assert results["scored_sends"] == 3
    assert sum(b["delivered"] for b in results["by_score"]) == 3
    roi = dash["roi"]
    expected = (roi["research_runs"] * roi["minutes_per_research"]
                + roi["emails_generated"] * roi["minutes_per_email"]) / 60
    assert roi["hours_saved"] == round(expected, 1)

    assert len(dash["weekly"]) == 8
    assert sum(w["emails_sent"] for w in dash["weekly"]) == 3
    assert sum(m["count"] for m in dash["signal_mix"]) == dash["signals"]

    priorities = [i["next_action"]["priority"] for i in dash["action_queue"]]
    rank = {"high": 0, "medium": 1, "low": 2}
    assert priorities == sorted(priorities, key=rank.get)
    assert all(i["next_action"]["code"] != "nurture" for i in dash["action_queue"])

    times = [a["at"] for a in dash["activity"]]
    assert times == sorted(times, reverse=True)


def test_meta_explains_scoring(client):
    meta = client.get("/api/system/meta").json()
    assert meta["scoring"]["llm_weight"] == 0.5
    assert meta["scoring"]["stage_thresholds"]["decision"] == 75
    assert "b2b saas" in meta["icp"]["industries"]


def test_init_db_adds_new_columns_to_old_database(tmp_path, monkeypatch):
    from app import db as db_module

    old = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with old.begin() as conn:
        conn.execute(text(
            "CREATE TABLE outreach_emails (id INTEGER PRIMARY KEY, account_id INTEGER, "
            "contact_id INTEGER, subject VARCHAR(300), body TEXT, tone VARCHAR(30), "
            "status VARCHAR(20), engine VARCHAR(20), created_at DATETIME)"
        ))
    monkeypatch.setattr(db_module, "engine", old)
    db_module.init_db()
    cols = {c["name"] for c in inspect(old).get_columns("outreach_emails")}
    assert "sent_at" in cols


def test_emails_never_quote_private_intent_signals(client, account):
    acc_id = account["id"]
    funding = {"type": "funding_round", "detail": "Raised a Series B"}
    client.post(f"/api/accounts/{acc_id}/signals", json=funding)
    # added last, so it is the most recent signal – it must still not be quoted
    client.post(
        f"/api/accounts/{acc_id}/signals",
        json={"type": "website_visit", "detail": "Viewed the pricing page 5 times"},
    )
    client.post(f"/api/accounts/{acc_id}/analyze")
    email = client.post("/api/outreach/generate", json={"account_id": acc_id}).json()
    assert "pricing page" not in email["body"]
    assert "Series B" in email["body"]
