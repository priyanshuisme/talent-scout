"""Renderers, SqliteSaver swap (resume from a NEW graph instance) and the sqlite Store."""

from __future__ import annotations

import json
import uuid

from langgraph.types import Command

from app.checkpoint import make_checkpointer
from app.graph import build_graph
from app.memory import load_preferences, make_store, save_preferences
from app.models import MarketBrief
from app.render import to_json, to_markdown


def test_sqlite_checkpointer_resumes_across_graph_instances(monkeypatch, tmp_path):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "cp.sqlite"))
    from app.config import get_settings

    get_settings.cache_clear()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    g1 = build_graph(make_checkpointer("sqlite"), make_store("memory"))
    first = g1.invoke({"raw_request": "Engineer, Texas"}, config)
    assert first["__interrupt__"][0].value["type"] == "clarify"

    # Simulate a server restart: brand-new graph + checkpointer reading the same file.
    g2 = build_graph(make_checkpointer("sqlite"), make_store("memory"))
    out = g2.invoke(Command(resume={"role_discipline": "Software", "location_scope": "Austin"}), config)
    assert out["__interrupt__"][0].value["type"] == "approve_plan"
    final = g2.invoke(Command(resume=True), config)
    assert final["brief"]["role"] == "Software Engineer"


def test_sqlite_store_persists_preferences(monkeypatch, tmp_path):
    monkeypatch.setenv("STORE_SQLITE_PATH", str(tmp_path / "store.sqlite"))
    from app.config import get_settings

    get_settings.cache_clear()
    save_preferences(make_store("sqlite"), "alice", {"currency": "EUR", "country": "DE", "junk": "x"})
    assert load_preferences(make_store("sqlite"), "alice") == {"currency": "EUR", "country": "DE"}
    assert load_preferences(make_store("sqlite"), "bob") == {}
    assert load_preferences(None, "alice") == {}


def test_renderers_json_and_markdown():
    g = build_graph(make_checkpointer("memory"), make_store("memory"))
    config = {"configurable": {"thread_id": "r1"}}
    out = g.invoke({"raw_request": "Engineer, Texas"}, config)
    out = g.invoke(Command(resume=["Civil", "Houston"]), config)
    out = g.invoke(Command(resume=True), config)
    brief = MarketBrief.model_validate(out["brief"])

    data = json.loads(to_json(brief))
    assert set(data) >= {"summary", "insights", "recommendations", "hiring_outlook", "run_notes", "evidence"}
    assert data["hiring_outlook"]["label"] in ("Favourable", "Competitive", "Hard to fill")
    assert "evidence" not in json.loads(to_json(brief, include_evidence=False))

    md = to_markdown(brief)
    for heading in ("## Summary", "## Hiring outlook", "## Insights", "## Recommendations", "## Run notes"):
        assert heading in md
    assert "Which kind of engineer" in md and "_Houston_" in md  # questions + answers in run notes
    assert md.count("| High |") + md.count("| Medium |") + md.count("| Low |") == len(brief.insights)
