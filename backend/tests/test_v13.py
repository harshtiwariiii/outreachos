"""Tests for v1.3: Claude provider, editable weights, reply tracking and follow-ups,
SMTP sending, IMAP reply matching, signal connectors, website enrichment and
team accounts. Nothing here touches the network, a mail server or a paid API."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.agents import heuristics
from app.core import auth
from app.core.config import settings
from app.services import enrich, inbox, llm, net, signal_sources


# ====================================================================== Claude provider
class FakeMessages:
    def __init__(self, text='{"subject": "Hi", "body": "Hello"}', stop_reason="end_turn"):
        self.text, self.stop_reason, self.calls = text, stop_reason, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=self.text)],
        )


@pytest.fixture()
def claude(monkeypatch):
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    fake = FakeMessages()
    monkeypatch.setattr(llm, "_anthropic_client", lambda: SimpleNamespace(beta=SimpleNamespace(messages=fake)))
    return fake


def test_claude_chat_json_sends_strict_schema_and_fallbacks(claude):
    schema = {"type": "object", "properties": {"subject": {"type": "string", "maxLength": 5}}}
    assert llm.chat_json("sys", "user", schema=schema) == {"subject": "Hi", "body": "Hello"}
    call = claude.calls[0]
    assert call["model"] == settings.anthropic_model
    assert call["fallbacks"] == "default"
    assert "temperature" not in call  # sampling parameters are rejected on current models
    sent = call["output_config"]["format"]["schema"]
    assert sent["additionalProperties"] is False and sent["required"] == ["subject"]
    assert "maxLength" not in sent["properties"]["subject"]


def test_claude_refusal_falls_back_to_rules(client, account, claude):
    claude.stop_reason = "refusal"
    acc_id = account["id"]
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    analysis = client.post(f"/api/accounts/{acc_id}/analyze").json()
    assert analysis["engine"] == "heuristic"


def test_claude_status_and_no_embeddings(client, claude, monkeypatch):
    status = client.get("/api/system/status").json()["llm"]
    assert status["provider"] == "anthropic" and status["available"] is True
    with pytest.raises(llm.LLMUnavailable):
        llm.embed(["text"])
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    status = client.get("/api/system/status").json()["llm"]
    assert status["available"] is False and "ANTHROPIC_API_KEY" in status["detail"]


# ====================================================================== weights
def test_weights_can_be_edited_and_reset(client, account):
    acc_id = account["id"]
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    # 25 (funding) + ICP fit 1.0 * 20
    assert client.post(f"/api/accounts/{acc_id}/analyze").json()["rule_score"] == 45

    assert client.put("/api/system/weights", json={"weights": {"funding_round": 40}}).status_code == 200
    meta = {s["value"]: s for s in client.get("/api/system/meta").json()["signal_types"]}
    assert meta["funding_round"]["weight"] == 40 and meta["funding_round"]["default_weight"] == 25
    assert client.post(f"/api/accounts/{acc_id}/analyze").json()["rule_score"] == 60

    assert client.put("/api/system/weights", json={"weights": {"astrology": 5}}).status_code == 422
    assert client.put("/api/system/weights", json={"weights": {"funding_round": 99}}).status_code == 422
    assert client.delete("/api/system/weights").status_code == 200
    assert client.post(f"/api/accounts/{acc_id}/analyze").json()["rule_score"] == 45


# ====================================================================== outcomes + follow-ups
def _sent_email(client, account):
    acc_id = account["id"]
    contact = client.post(
        f"/api/accounts/{acc_id}/contacts", json={"name": "Jane Doe", "email": "jane@acme.example"}
    ).json()
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    client.post(f"/api/accounts/{acc_id}/analyze")
    email = client.post("/api/outreach/generate", json={"account_id": acc_id, "contact_id": contact["id"]}).json()
    return email


def test_outcomes_need_a_sent_email_and_record_score(client, account):
    email = _sent_email(client, account)
    eid = email["id"]
    assert client.patch(f"/api/outreach/emails/{eid}", json={"status": "replied"}).status_code == 409
    sent = client.patch(f"/api/outreach/emails/{eid}", json={"status": "sent"}).json()
    assert sent["score_at_send"] == 45 and sent["sent_via"] == "manual"
    assert client.patch(f"/api/outreach/emails/{eid}", json={"body": "changed"}).status_code == 409

    replied = client.patch(f"/api/outreach/emails/{eid}", json={"status": "replied"}).json()
    assert replied["status"] == "replied" and replied["outcome_at"] and replied["sent_at"]
    assert client.get(f"/api/accounts/{account['id']}").json()["next_action"]["code"] == "respond"

    undo = client.patch(f"/api/outreach/emails/{eid}", json={"status": "sent"}).json()
    assert undo["status"] == "sent" and undo["outcome_at"] is None and undo["sent_at"] == sent["sent_at"]


def test_follow_up_thread(client, account):
    email = _sent_email(client, account)
    eid = email["id"]
    assert client.post(f"/api/outreach/emails/{eid}/follow-up").status_code == 409  # not sent yet
    client.patch(f"/api/outreach/emails/{eid}", json={"status": "sent"})

    follow = client.post(f"/api/outreach/emails/{eid}/follow-up", json={"tone": "friendly"})
    assert follow.status_code == 201
    follow = follow.json()
    assert follow["step"] == 2 and follow["parent_id"] == eid
    assert follow["subject"].startswith("Re: ") and follow["contact_name"] == "Jane Doe"
    assert client.post(f"/api/outreach/emails/{eid}/follow-up").status_code == 409  # one draft at a time

    client.patch(f"/api/outreach/emails/{follow['id']}", json={"status": "sent"})
    parent = next(e for e in client.get("/api/outreach/emails").json() if e["id"] == eid)
    assert parent["status"] == "no_reply"


def test_template_follow_up_breaks_up_on_step_three():
    ctx = {"company": "Acme", "contact_name": "Jane Doe", "pain_points": ["Slow research"]}
    nudge = heuristics.template_follow_up(ctx, "Quick idea", 2)
    breakup = heuristics.template_follow_up(ctx, "Re: Quick idea", 3)
    assert nudge["subject"] == "Re: Quick idea" and "slow research" in nudge["body"]
    assert breakup["subject"] == "Re: Quick idea" and "close the loop" in breakup["body"]


# ====================================================================== SMTP
class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


def test_send_over_smtp(client, account, monkeypatch):
    from app.services import mailer

    email = _sent_email(client, account)
    eid = email["id"]
    assert client.post(f"/api/outreach/emails/{eid}/send").status_code == 409  # not approved
    client.patch(f"/api/outreach/emails/{eid}", json={"status": "approved"})
    assert client.post(f"/api/outreach/emails/{eid}/send").status_code == 502  # not configured

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_username", "rep@seller.example")
    monkeypatch.setattr(settings, "smtp_password", "app-password")
    FakeSMTP.sent = []
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    resp = client.post(f"/api/outreach/emails/{eid}/send")
    assert resp.status_code == 200, resp.text
    sent = resp.json()
    assert sent["status"] == "sent" and sent["sent_via"] == "smtp"
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "jane@acme.example" and msg["Message-ID"].endswith("@seller.example>")
    assert client.get("/api/system/status").json()["email"]["smtp"] is True


# ====================================================================== IMAP matching
def _emails(*ids):
    return {i: SimpleNamespace(message_id=i, status="sent") for i in ids}


def test_match_replies_and_bounces():
    sent = _emails("<a@x>", "<b@x>", "<c@x>")
    reply = b"From: Jane <jane@acme.example>\r\nIn-Reply-To: <a@x>\r\nDate: Mon, 7 Dec 2026 10:00:00 +0000\r\n\r\n"
    threaded = b"From: Tom <tom@x.example>\r\nReferences: <zzz@y> <b@x>\r\n\r\n"
    bounce = b"From: Mail Delivery Subsystem <MAILER-DAEMON@x>\r\n\r\n"
    unrelated = b"From: News <news@x.example>\r\nIn-Reply-To: <nope@x>\r\n\r\n"
    replies, bounces = inbox.match_messages(
        [(reply, None), (threaded, None), (bounce, b"Original-Message-ID: <c@x>"), (unrelated, None)], sent
    )
    assert sorted(e.message_id for e, _ in replies) == ["<a@x>", "<b@x>"]
    assert [e.message_id for e in bounces] == ["<c@x>"]
    when = dict((e.message_id, at) for e, at in replies)["<a@x>"]
    assert when == datetime(2026, 12, 7, 10, tzinfo=timezone.utc)


def test_check_replies_endpoint(client, account, monkeypatch):
    email = _sent_email(client, account)
    client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "sent"})
    assert client.post("/api/outreach/check-replies").status_code == 502  # not configured

    from app.db import SessionLocal
    from app.models import OutreachEmail

    with SessionLocal() as db:
        db.get(OutreachEmail, email["id"]).message_id = "<m1@seller.example>"
        db.commit()
    monkeypatch.setattr(settings, "imap_host", "imap.example.com")
    monkeypatch.setattr(settings, "smtp_username", "rep@seller.example")
    monkeypatch.setattr(settings, "smtp_password", "pw")
    monkeypatch.setattr(
        inbox, "_fetch", lambda since: [(b"From: jane@acme.example\r\nIn-Reply-To: <m1@seller.example>\r\n\r\n", None)]
    )
    assert client.post("/api/outreach/check-replies").json() == {"checked": 1, "replied": 1, "bounced": 0}
    assert client.get("/api/outreach/emails").json()[0]["status"] == "replied"


# ====================================================================== signal connectors
NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


def _rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>https://news.example/{i}</link><guid>g{i}</guid>"
        f"<pubDate>{d}</pubDate><source url='https://pub.example'>Pub</source></item>"
        for i, (t, d) in enumerate(items)
    )
    return f"<?xml version='1.0'?><rss><channel>{body}</channel></rss>"


def test_news_headlines_are_classified_and_filtered():
    recent = "Tue, 08 Dec 2026 09:00:00 GMT"
    old = "Mon, 01 Jun 2026 09:00:00 GMT"
    xml = _rss(
        ("Acme raises $30M Series B to expand sales - Pub", recent),
        ("Acme appoints new Chief Revenue Officer", recent),
        ("Acme launches AI assistant for finance teams", recent),
        ("Acme opens new office in Berlin", recent),
        ("Acme raises prices", old),  # too old
        ("Acmeville weather report", recent),  # not the company
        ("Acme sponsors local football team", recent),  # no buyer signal
    )
    found = signal_sources.parse_news_rss(xml, "Acme Inc.", now=NOW)
    assert [f.type for f in found] == ["funding_round", "leadership_change", "product_launch", "expansion"]
    assert found[0].detail == "Acme raises $30M Series B to expand sales"
    assert found[0].source == "News · Pub" and found[0].external_id.startswith("news:")


def test_news_about_another_company_is_ignored():
    recent = "Tue, 08 Dec 2026 09:00:00 GMT"
    xml = _rss(
        ("Rival launches security group with Acme and others", recent),
        ("Acme-backed startup launches a new app", recent),
    )
    assert signal_sources.parse_news_rss(xml, "Acme", now=NOW) == []


def test_one_story_from_many_outlets_counts_once(client, monkeypatch):
    acc = client.post("/api/accounts", json={"name": "Acme"}).json()
    day = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    later = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    monkeypatch.setattr(net, "get_text", lambda url, params=None: _rss(
        ("Acme expands payouts to 51 currencies", day),
        ("Acme expands stablecoin payouts in 51 markets", later),
        ("Acme raises $20M", later),
    ))
    added = client.post(f"/api/accounts/{acc['id']}/signals/refresh").json()["added"]
    assert sorted(s["type"] for s in added) == ["expansion", "funding_round"]


def test_hiring_signal_only_for_new_sales_roles():
    jobs = [
        {"id": "1", "title": "Senior SDR", "url": None, "updated": None},
        {"id": "2", "title": "Account Executive, EMEA", "url": None, "updated": None},
        {"id": "3", "title": "Backend Engineer", "url": None, "updated": None},
    ]
    sig = signal_sources.hiring_signal("greenhouse", "acme", jobs)
    assert sig.type == "hiring_trend" and sig.detail.startswith("2 open sales roles (3 jobs in total)")
    same = signal_sources.hiring_signal("greenhouse", "acme", list(reversed(jobs)))
    assert same.external_id == sig.external_id  # unchanged board = same signal
    assert signal_sources.hiring_signal("greenhouse", "acme", jobs[2:]) is None


def test_board_candidates_skip_fictional_domains():
    acc = SimpleNamespace(job_board=None, website="https://www.northwind-data.com/about")
    assert signal_sources.board_candidates(acc) == ["northwind-data", "northwinddata"]
    assert signal_sources.board_candidates(SimpleNamespace(job_board=None, website="acme.example")) == []
    assert signal_sources.board_candidates(SimpleNamespace(job_board="AcmeHQ", website=None)) == ["acmehq"]


def test_refresh_signals_endpoint_dedupes(client, monkeypatch):
    acc = client.post("/api/accounts", json={"name": "Acme", "website": "acme.com"}).json()

    def fake_json(url, params=None):
        if "greenhouse" in url:
            return {"jobs": [{"id": 7, "title": "BDR", "absolute_url": "https://x"}]}
        return None

    recent = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    monkeypatch.setattr(net, "get_json", fake_json)
    monkeypatch.setattr(net, "get_text", lambda url, params=None: _rss(("Acme raises $10M seed round", recent)))

    first = client.post(f"/api/accounts/{acc['id']}/signals/refresh").json()
    assert sorted(s["type"] for s in first["added"]) == ["funding_round", "hiring_trend"]
    assert all(s["automatic"] for s in first["added"])
    assert "Greenhouse jobs (acme)" in first["checked"] and "Google News" in first["checked"]
    assert client.post(f"/api/accounts/{acc['id']}/signals/refresh").json()["added"] == []

    bulk = client.post("/api/accounts/refresh-signals").json()
    assert bulk == {"accounts": 1, "added": 0, "results": bulk["results"]}


# ====================================================================== website enrichment
PAGE = """<html><head><title>Ledgerly | Spend management for scale-ups</title>
<meta name="description" content="Ledgerly gives finance teams corporate cards and real-time budgets.">
<script>var x = 1;</script></head><body><nav>Home</nav>
<h1>Corporate cards and expense management</h1><p>Control payments, invoices and spend in one place.</p>
</body></html>"""


def test_extract_and_guess_industry():
    parsed = enrich.extract(PAGE)
    assert parsed.title.startswith("Ledgerly")
    assert "var x" not in " ".join(parsed.parts)
    assert enrich.guess_industry(" ".join(parsed.parts)) == "Fintech"


@pytest.mark.parametrize(
    "url", ["http://localhost/admin", "http://127.0.0.1:8000", "http://169.254.169.254/latest/meta-data",
            "http://10.0.0.5", "file:///etc/passwd", "http://example.com:2375"],
)
def test_private_addresses_are_refused(url):
    with pytest.raises(net.FetchError):
        net.fetch_public_url(url)


def test_enrich_preview_and_account(client, monkeypatch):
    page = net.FetchedPage(url="https://ledgerly.io/", status=200, content_type="text/html", text=PAGE)
    monkeypatch.setattr(net, "fetch_public_url", lambda url: page)

    preview = client.post("/api/accounts/enrich-preview", json={"website": "ledgerly.io"}).json()
    assert preview["name"] == "Ledgerly" and preview["industry"] == "Fintech"
    assert preview["description"].startswith("Ledgerly gives finance teams")

    acc = client.post("/api/accounts", json={"name": "Ledgerly", "website": "ledgerly.io", "industry": "Fintech"}).json()
    resp = client.post(f"/api/accounts/{acc['id']}/enrich").json()
    assert resp["updated_fields"] == ["description"]  # industry was already set
    assert resp["account"]["knowledge_count"] == 1
    again = client.post(f"/api/accounts/{acc['id']}/enrich").json()
    assert again["account"]["knowledge_count"] == 1  # the website snapshot is replaced, not duplicated


# ====================================================================== team accounts
def test_password_hashing():
    stored = auth.hash_password("correct horse battery")
    assert auth.verify_password("correct horse battery", stored)
    assert not auth.verify_password("wrong", stored)
    assert not auth.verify_password("x", "garbage")


@pytest.fixture()
def locked(monkeypatch):
    monkeypatch.setattr(settings, "app_password", "s3cret-demo")
    monkeypatch.setattr(auth.time, "sleep", lambda _s: None)
    auth._failures.clear()
    yield
    auth._failures.clear()


def _token(client, **body):
    resp = client.post("/api/auth/login", json=body)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_team_accounts_roles_and_ownership(client, locked):
    admin = _token(client, password="s3cret-demo")
    rep = client.post(
        "/api/users", headers=admin,
        json={"name": "Riya Rep", "email": "Riya@Seller.example", "password": "rep-password-1"},
    ).json()
    assert rep["email"] == "riya@seller.example" and rep["role"] == "rep"
    assert client.get("/api/auth/status").json()["user_accounts"] is True

    assert client.post("/api/auth/login", json={"email": "riya@seller.example", "password": "nope"}).status_code == 401
    rep_h = _token(client, email="riya@seller.example", password="rep-password-1")
    assert client.get("/api/auth/me", headers=rep_h).json()["name"] == "Riya Rep"

    # reps can work accounts but not manage the team or the scoring model
    assert client.get("/api/users", headers=rep_h).status_code == 403
    assert client.put("/api/system/weights", headers=rep_h, json={"weights": {}}).status_code == 403
    mine = client.post("/api/accounts", headers=rep_h, json={"name": "Rep Co"}).json()
    assert mine["owner_id"] == rep["id"] and mine["owner_name"] == "Riya Rep"
    client.post("/api/accounts", headers=admin, json={"name": "Unowned Co"})
    names = lambda q: [a["name"] for a in client.get(f"/api/accounts?owner={q}", headers=rep_h).json()]  # noqa: E731
    assert names("me") == ["Rep Co"] and names("unassigned") == ["Unowned Co"]
    assert client.get("/api/dashboard?owner=me", headers=rep_h).json()["accounts"] == 1

    # deactivating a user ends their session; deleting unassigns their accounts
    client.patch(f"/api/users/{rep['id']}", headers=admin, json={"active": False})
    assert client.get("/api/accounts", headers=rep_h).status_code == 401
    assert client.delete(f"/api/users/{rep['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/accounts/{mine['id']}", headers=admin).json()["owner_id"] is None


def test_user_validation(client):
    bad = {"name": "X", "email": "not-an-email", "password": "long-enough-pw"}
    assert client.post("/api/users", json=bad).status_code == 422
    short = {"name": "X", "email": "x@y.example", "password": "short"}
    assert client.post("/api/users", json=short).status_code == 422
    ok = {"name": "X", "email": "x@y.example", "password": "long-enough-pw"}
    assert client.post("/api/users", json=ok).status_code == 201
    assert client.post("/api/users", json=ok).status_code == 409
    assert client.post("/api/accounts", json={"name": "A", "owner_id": 999}).status_code == 422


# ====================================================================== daily job
def test_run_daily(client, monkeypatch):
    client.post("/api/system/seed")
    monkeypatch.setattr(net, "get_json", lambda url, params=None: None)
    recent = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    monkeypatch.setattr(
        net, "get_text", lambda url, params=None: _rss(("Cobalt Ledger raises $50M Series C", recent))
    )
    report = client.post("/api/system/run-daily").json()
    assert report["signals"]["accounts"] == 6
    assert report["signals"]["added"] == 1  # only the headline naming Cobalt Ledger matches
    assert report["replies"] == {"skipped": "IMAP not configured"}
    assert report["rescored"] == 1


# ====================================================================== regressions found on the live site
def test_claude_without_a_key_falls_back_instead_of_crashing(client, account, monkeypatch):
    """Live bug: LLM_PROVIDER=anthropic with no key made the SDK raise a TypeError,
    so every AI endpoint returned 500 instead of falling back to rules."""
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(llm, "_anthropic_client_instance", None)
    acc_id = account["id"]
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    analysis = client.post(f"/api/accounts/{acc_id}/analyze")
    assert analysis.status_code == 200 and analysis.json()["engine"] == "heuristic"
    email = client.post("/api/outreach/generate", json={"account_id": acc_id})
    assert email.status_code == 201 and email.json()["engine"] == "heuristic"
    page = net.FetchedPage(url="https://ledgerly.io/", status=200, content_type="text/html", text=PAGE)
    monkeypatch.setattr(net, "fetch_public_url", lambda url: page)
    preview = client.post("/api/accounts/enrich-preview", json={"website": "ledgerly.io"})
    assert preview.status_code == 200 and preview.json()["engine"] == "heuristic"


def test_unexpected_sdk_errors_fall_back(claude):
    def boom(**kwargs):
        raise TypeError("something new in the SDK")

    claude.create = boom
    with pytest.raises(llm.LLMError):
        llm.chat_json("sys", "user", schema={"type": "object", "properties": {}})


def test_server_errors_keep_cors_headers(client, account, monkeypatch):
    from app.services import pipeline

    def broken(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(pipeline, "analyze_account", broken)
    resp = client.post(f"/api/accounts/{account['id']}/analyze", headers={"Origin": "http://localhost:3000"})
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Something went wrong on the server"}
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_emails_sent_before_v13_still_count_in_the_score_chart(client, account):
    email = _sent_email(client, account)
    client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "sent"})
    from app.db import SessionLocal
    from app.models import OutreachEmail

    with SessionLocal() as db:  # simulate an email sent before score_at_send existed
        db.get(OutreachEmail, email["id"]).score_at_send = None
        db.commit()
    client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "replied"})
    results = client.get("/api/dashboard").json()["outreach_results"]
    assert results["scored_sends"] == 1
    band = next(b for b in results["by_score"] if b["delivered"])
    assert band["stage"] == "interest" and band["replied"] == 1  # score 45 at send
