import os
import tempfile

# Configure before the app (and its settings) are imported.
_tmp = tempfile.mkdtemp()
# TEST_DATABASE_URL runs the suite against a real server (CI uses Postgres).
_sqlite_url = f"sqlite:///{os.path.join(_tmp, 'test.db')}"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or _sqlite_url
os.environ["LLM_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def account(client):
    resp = client.post(
        "/api/accounts",
        json={"name": "Acme Corp", "industry": "B2B SaaS", "size": "200-500", "website": "acme.example"},
    )
    assert resp.status_code == 201
    return resp.json()


@pytest.fixture()
def fake_llm(monkeypatch):
    """Replace Ollama with canned responses keyed on the JSON schema requested."""
    from app.services import llm

    calls = []

    def chat_json(system, user, schema=None, temperature=None):
        calls.append(schema)
        props = (schema or {}).get("properties", {})
        if "company_overview" in props:
            return {
                "company_overview": "Acme sells widgets to enterprises.",
                "icp_fit_score": 8,  # wrong scale on purpose – must be normalised
                "key_pain_points": ["Slow manual research", "Low reply rates"],
                "decision_makers": [{"title": "VP Sales", "persona": "Economic Buyer"}],
            }
        if "intent_score" in props:
            return {"intent_score": 90, "reason": "Fresh funding and SDR hiring."}
        return {"subject": "Quick idea for Acme", "body": "Hi Jane,\n\nShort email.\n\nThe team"}

    monkeypatch.setattr(llm, "chat_json", chat_json)
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    return calls
