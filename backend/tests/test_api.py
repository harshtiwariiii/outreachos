def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_status_reports_llm_disabled(client):
    data = client.get("/api/system/status").json()
    assert data["llm"]["enabled"] is False
    assert data["llm"]["available"] is False


def test_account_crud(client, account):
    acc_id = account["id"]
    assert account["intent_score"] is None

    resp = client.patch(f"/api/accounts/{acc_id}", json={"location": "Berlin"})
    assert resp.json()["location"] == "Berlin"

    assert [a["name"] for a in client.get("/api/accounts").json()] == ["Acme Corp"]
    assert client.get("/api/accounts?search=nomatch").json() == []

    assert client.delete(f"/api/accounts/{acc_id}").status_code == 204
    assert client.get(f"/api/accounts/{acc_id}").status_code == 404


def test_validation_errors(client):
    assert client.post("/api/accounts", json={"name": ""}).status_code == 422
    acc = client.post("/api/accounts", json={"name": "X"}).json()
    bad_email = {"name": "Jane", "email": "not-an-email"}
    assert client.post(f"/api/accounts/{acc['id']}/contacts", json=bad_email).status_code == 422
    bad_signal = {"type": "astrology", "detail": "x"}
    assert client.post(f"/api/accounts/{acc['id']}/signals", json=bad_signal).status_code == 422


def test_contacts_and_signals(client, account):
    acc_id = account["id"]
    contact = client.post(
        f"/api/accounts/{acc_id}/contacts",
        json={"name": "Jane Doe", "title": "VP Sales", "email": "jane@acme.example"},
    ).json()
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})

    detail = client.get(f"/api/accounts/{acc_id}").json()
    assert detail["contact_count"] == 1
    assert detail["signals"][0]["type"] == "funding_round"

    assert client.delete(f"/api/accounts/{acc_id}/contacts/{contact['id']}").status_code == 204
    assert client.delete(f"/api/accounts/999/contacts/{contact['id']}").status_code == 404


def test_analyze_offline_uses_rules(client, account):
    acc_id = account["id"]
    for t, d in [("funding_round", "Series B"), ("hiring_trend", "Hiring SDRs")]:
        client.post(f"/api/accounts/{acc_id}/signals", json={"type": t, "detail": d})

    analysis = client.post(f"/api/accounts/{acc_id}/analyze").json()
    assert analysis["engine"] == "heuristic"
    # 25 + 20 signal weight + ICP fit 1.0 * 20 = 65
    assert analysis["intent_score"] == 65
    assert analysis["stage"] == "consideration"
    assert analysis["key_pain_points"]

    summary = client.get("/api/accounts").json()[0]
    assert summary["intent_score"] == 65


def test_analyze_with_llm_is_hybrid_and_normalised(client, account, fake_llm):
    acc_id = account["id"]
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "funding_round", "detail": "Series B"})
    client.post(
        f"/api/accounts/{acc_id}/knowledge",
        json={"title": "Notes", "content": "Reps waste hours on research. " * 20},
    )

    a = client.post(f"/api/accounts/{acc_id}/analyze").json()
    assert a["engine"] == "llm"
    assert a["icp_fit_score"] == 0.8
    assert a["decision_makers"][0]["persona"] == "economic_buyer"
    assert a["llm_score"] == 90
    # rule = 25 + 0.8*20 = 41 ; final = round(0.5*90 + 0.5*41) = 66 (banker's rounding of 65.5)
    assert a["intent_score"] == round(0.5 * 90 + 0.5 * 41)
    assert a["context_chunks_used"] >= 1


def test_email_generation_and_lifecycle(client, account):
    acc_id = account["id"]
    contact = client.post(f"/api/accounts/{acc_id}/contacts", json={"name": "Jane Doe"}).json()
    client.post(f"/api/accounts/{acc_id}/signals", json={"type": "hiring_trend", "detail": "Hiring 5 SDRs"})

    email = client.post(
        "/api/outreach/generate",
        json={"account_id": acc_id, "contact_id": contact["id"], "tone": "friendly"},
    ).json()
    assert email["engine"] == "heuristic"
    assert email["body"].startswith("Hi Jane")
    assert email["contact_name"] == "Jane Doe"

    updated = client.patch(f"/api/outreach/emails/{email['id']}", json={"status": "sent"}).json()
    assert updated["status"] == "sent"
    assert len(client.get("/api/outreach/emails?status=sent").json()) == 1

    # contact from a different account is rejected
    other = client.post("/api/accounts", json={"name": "Other"}).json()
    resp = client.post(
        "/api/outreach/generate", json={"account_id": other["id"], "contact_id": contact["id"]}
    )
    assert resp.status_code == 404


def test_stateless_endpoints(client, fake_llm):
    body = {
        "account_profile": {"name": "Acme", "industry": "B2B SaaS"},
        "signals": {"triggers": [{"type": "funding_round", "detail": "Series B"}]},
    }
    wf = client.post("/api/intent/workflow", json=body).json()
    assert wf["research"]["engine"] == "llm"
    assert 0 <= wf["scoring"]["intent_score"] <= 100

    out = client.post("/api/outreach", json={"name": "Jane", "company": "Acme", "pain": "slow"}).json()
    assert out["subject"] == "Quick idea for Acme"


def test_seed_and_dashboard(client):
    assert client.post("/api/system/seed").json()["created"] == 6
    assert client.post("/api/system/seed").status_code == 409

    dash = client.get("/api/dashboard").json()
    assert dash["accounts"] == 6
    assert dash["analyzed_accounts"] == 6
    assert sum(s["count"] for s in dash["stage_distribution"]) == 6
    scores = [a["intent_score"] for a in dash["top_accounts"]]
    assert scores == sorted(scores, reverse=True)
    assert dash["recent_signals"][0]["account_name"]
