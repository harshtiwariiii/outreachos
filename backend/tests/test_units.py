from datetime import datetime, timedelta, timezone

import pytest

from app.agents import heuristics, rag
from app.agents.research_agent import normalize_research
from app.services.llm import LLMError, parse_json_object


def test_parse_json_tolerates_chatter_and_fences():
    assert parse_json_object('Sure! {"a": 1} hope that helps') == {"a": 1}
    assert parse_json_object('```json\n{"a": 2}\n```') == {"a": 2}
    with pytest.raises(LLMError):
        parse_json_object("no json here")
    with pytest.raises(LLMError):
        parse_json_object("[1, 2]")


@pytest.mark.parametrize(
    "score,stage",
    [(0, "awareness"), (24, "awareness"), (25, "interest"), (50, "consideration"), (75, "decision")],
)
def test_stage_boundaries(score, stage):
    assert heuristics.stage_for_score(score) == stage


def test_rule_score_decays_old_signals_and_caps():
    old = (datetime.now(timezone.utc) - timedelta(days=200)).isoformat()
    fresh = [{"type": "funding_round"}]
    stale = [{"type": "funding_round", "occurred_at": old}]
    assert heuristics.rule_score(fresh) == 25
    assert heuristics.rule_score(stale) == 10
    many = [{"type": "funding_round"}] * 10
    assert heuristics.rule_score(many, 1.0) == 100


def test_normalize_research_fills_gaps():
    fallback = heuristics.heuristic_research({"name": "Acme"}, [])
    out = normalize_research({"icp_fit_score": "abc", "key_pain_points": "one pain"}, fallback)
    assert out["icp_fit_score"] == fallback["icp_fit_score"]
    assert out["key_pain_points"] == ["one pain"]
    assert out["decision_makers"] == fallback["decision_makers"]


def test_chunking_overlaps_and_covers_text():
    words = [f"w{i}" for i in range(300)]
    chunks = rag.chunk_text(" ".join(words), size=100, overlap=20)
    assert chunks[0].split()[0] == "w0"
    assert chunks[-1].split()[-1] == "w299"
    assert chunks[1].split()[0] == "w80"


def test_keyword_and_cosine_scores():
    assert rag.cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert rag.cosine([1, 0], [0, 1]) == 0
    assert rag.keyword_score("hiring sdr team", "They are hiring a new SDR team") > rag.keyword_score(
        "hiring sdr team", "Quarterly revenue grew"
    )


def test_template_email_mentions_company_and_signal():
    email = heuristics.template_email(
        {"company": "Acme", "contact_name": "Jane Doe", "top_signal": "Raised a Series B"}, "direct"
    )
    assert email["body"].startswith("Jane,")
    assert "Acme" in email["body"] and "Series B" in email["body"]
