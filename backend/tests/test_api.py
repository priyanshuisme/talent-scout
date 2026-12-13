"""FastAPI: start -> SSE until pause -> resume (answers) -> SSE -> resume (plan) -> done."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from app import api
    from app.graph import get_graph

    get_graph.cache_clear()  # rebuild with the test settings (memory checkpointer/store)
    api.RUNS.clear()
    with TestClient(api.app) as c:
        yield c
    get_graph.cache_clear()


def read_sse(client, url):
    """Collect SSE events until the server closes the stream (pause/done/error)."""
    events = []
    with client.stream("GET", url) as resp:
        assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def wait_status(client, tid, want, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/runs/{tid}").json()
        if body["status"] == want:
            return body
        time.sleep(0.05)
    raise AssertionError(f"run never reached {want}: {body['status']}")


def test_full_flow_with_both_pauses(client):
    r = client.post("/runs", json={"raw_request": "Engineer, Texas"})
    assert r.status_code == 201
    tid = r.json()["thread_id"]

    ev1 = read_sse(client, f"/runs/{tid}/stream")
    assert ev1[0]["type"] == "status" and ev1[-1]["type"] == "pause"
    assert [e["node"] for e in ev1 if e["type"] == "node"] == ["intake", "check_clarity"]
    pause = ev1[-1]["pause"]
    assert pause["type"] == "clarify"
    assert client.get(f"/runs/{tid}").json()["status"] == "paused"

    # Wrong body for this pause is rejected
    assert client.post(f"/runs/{tid}/resume", json={"approved": True}).status_code == 422
    r = client.post(f"/runs/{tid}/resume", json={"answers": {"role_discipline": "Mechanical", "location_scope": "Houston"}})
    assert r.status_code == 202
    ev2 = read_sse(client, f"/runs/{tid}/stream?after={ev1[-1]['seq']}")
    assert ev2[-1]["type"] == "pause" and ev2[-1]["pause"]["type"] == "approve_plan"
    assert ev2[-1]["pause"]["plan"]["title_variants"][0] == "Mechanical Engineer"

    r = client.post(f"/runs/{tid}/resume", json={"plan": {"title_variants": ["Mechanical Engineer"], "date_range_days": 90}})
    assert r.status_code == 202
    ev3 = read_sse(client, f"/runs/{tid}/stream?after={ev2[-1]['seq']}")
    assert ev3[-1]["type"] == "done"
    assert "fetch_postings" in [e.get("node") for e in ev3]

    body = wait_status(client, tid, "done")
    assert body["brief"]["role"] == "Mechanical Engineer" and body["brief"]["run_notes"]["plan_edited_by_user"]
    assert body["plan"]["date_range_days"] in (90, 180, 365)  # 90, possibly widened by broadening
    assert body["brief_markdown"].startswith("# Talent market brief")
    # Resuming a finished run is a conflict
    assert client.post(f"/runs/{tid}/resume", json={"approved": True}).status_code == 409


def test_structured_start_and_errors(client):
    assert client.post("/runs", json={}).status_code == 422
    assert client.get("/runs/nope").status_code == 404
    assert client.get("/runs/nope/stream").status_code == 404
    r = client.post("/runs", json={"role": "Data Analyst", "location": "Bangalore", "currency": "USD"})
    tid = r.json()["thread_id"]
    body = wait_status(client, tid, "paused")
    assert body["pause"]["type"] == "approve_plan" and body["request"]["currency"] == "USD"
    client.post(f"/runs/{tid}/resume", json={"approved": True})
    body = wait_status(client, tid, "done")
    assert body["brief"]["run_notes"]["analysis_batches"] == 3
    assert body["brief"]["recommendations"]["salary_band"].startswith("$")


def test_misc_endpoints_and_cors(client):
    assert client.get("/health").json()["ok"] is True
    assert client.get("/budget").json()["calls"] == 0
    assert "fetch_postings" in client.get("/graph").json()["mermaid"]
    pre = client.options("/runs", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert pre.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_resume_after_server_restart(client):
    """The paused state lives in the checkpointer; losing the in-memory RUNS registry (a restart)
    must not block resuming. Regression: the rebuilt record used to default to 'running' -> 409."""
    from app import api

    tid = client.post("/runs", json={"raw_request": "Engineer, Texas"}).json()["thread_id"]
    wait_status(client, tid, "paused")
    api.RUNS.clear()  # simulate the restart (checkpointer keeps the thread)
    assert client.get(f"/runs/{tid}").json()["pause"]["type"] == "clarify"
    r = client.post(f"/runs/{tid}/resume", json={"answers": {"role_discipline": "Civil", "location_scope": "Houston"}})
    assert r.status_code == 202
    events = read_sse(client, f"/runs/{tid}/stream?after=0")
    assert events[-1]["type"] == "pause" and events[-1]["pause"]["type"] == "approve_plan"


def test_cancel_and_reject_end_the_run(client):
    # Reject at the plan pause via approved=false
    tid = client.post("/runs", json={"raw_request": "Data Analyst, Bangalore", "user_id": "web-test"}).json()["thread_id"]
    ev = read_sse(client, f"/runs/{tid}/stream")
    assert ev[-1]["pause"]["type"] == "approve_plan"
    assert client.post(f"/runs/{tid}/resume", json={"approved": False}).status_code == 202
    ev2 = read_sse(client, f"/runs/{tid}/stream?after={ev[-1]['seq']}")
    assert ev2[-1]["type"] == "cancelled" and "fetch_postings" not in [e.get("node") for e in ev2]
    assert wait_status(client, tid, "cancelled")["brief"] is None

    # POST /cancel at the clarify pause
    tid = client.post("/runs", json={"raw_request": "Engineer, Texas"}).json()["thread_id"]
    ev = read_sse(client, f"/runs/{tid}/stream")
    assert client.post(f"/runs/{tid}/cancel").status_code == 202
    assert read_sse(client, f"/runs/{tid}/stream?after={ev[-1]['seq']}")[-1]["type"] == "cancelled"
    assert client.post(f"/runs/{tid}/cancel").status_code == 409  # nothing left to cancel
    assert client.post("/runs/does-not-exist/cancel").status_code == 404


def test_input_lengths_are_limited(client):
    assert client.post("/runs", json={"role": "x" * 101}).status_code == 422
