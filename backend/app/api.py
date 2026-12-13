"""FastAPI server for the agent (used by the React frontend).

    uvicorn app.api:app --reload --port 8000

Endpoints
    POST /runs                 start a run -> {thread_id}
    GET  /runs/{id}/stream     Server-Sent Events: node progress, pause, done, error.
                               Replays history after `?after=<seq>`; the stream ENDS at a
                               pause/done/error. After resuming, reconnect with the last seq.
    POST /runs/{id}/resume     answer the clarify pause or approve/edit/reject the plan
    POST /runs/{id}/cancel     stop a paused run (either pause); the graph routes to END
    GET  /runs/{id}            current status, pause payload, plan, brief (JSON + Markdown)
    GET  /budget               today's live jobs-API usage
    GET  /graph                Mermaid diagram of the graph
    GET  /health

Each run "leg" (start, or a resume) executes the graph in a worker thread (nodes are sync
and may block on HTTP/LLM calls) and appends events to the run's history; SSE clients
are woken through an asyncio.Event. Pause/resume state itself lives in the LangGraph
checkpointer, keyed by thread_id, so GET /runs/{id} also works for runs persisted in
SQLite before a restart.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.cli import NODE_LABELS
from app.config import get_settings
from app.graph import NODE_ORDER, get_graph
from app.tools.gateway import budget_report

log = logging.getLogger("scout.api")
KEEPALIVE_S = 15


# ------------------------------------------------------------------ request bodies
class StartRun(BaseModel):
    """Either a free-text request or structured fields."""

    raw_request: str | None = Field(default=None, max_length=200, examples=["Engineer, Texas"])
    role: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=100)
    seniority: str | None = Field(default=None, max_length=30)
    work_mode: Literal["remote", "onsite", "hybrid"] | None = None
    currency: str | None = Field(default=None, max_length=12)
    user_id: str | None = Field(default=None, max_length=64, description="Per-browser id for remembered preferences")


class ResumeRun(BaseModel):
    """Clarify pause: `answers` ({question_id: answer} or a list in question order).
    Plan pause: `approved: true`, `plan` with edited fields, or `approved: false` to reject it.
    Either pause: `cancel: true` stops the run."""

    answers: dict[str, str] | list[str] | str | None = None
    approved: bool | None = None
    plan: dict[str, Any] | None = None
    cancel: bool | None = None


# ------------------------------------------------------------------ run bookkeeping
@dataclass
class RunRecord:
    thread_id: str
    status: str = "running"  # running | paused | done | cancelled | error
    events: list[dict[str, Any]] = field(default_factory=list)
    wake: asyncio.Event = field(default_factory=asyncio.Event)
    loop: asyncio.AbstractEventLoop | None = None
    task: asyncio.Task | None = None

    def emit(self, type_: str, **data: Any) -> None:
        """Thread-safe: append an event and wake SSE listeners."""
        event = {"seq": len(self.events) + 1, "type": type_, "ts": time.time(), **data}
        self.events.append(event)
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self.wake.set)


RUNS: dict[str, RunRecord] = {}


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _summarise(node: str, update: Any) -> dict[str, Any]:
    """Small, UI-friendly summary of a node's state update (never the full postings)."""
    u = update if isinstance(update, dict) else {}
    info: dict[str, Any] = {}
    if node == "check_clarity" and "clarity" in u:
        info = {"is_clear": u["clarity"]["is_clear"], "reason": u["clarity"]["reason"]}
    elif node == "fetch_postings":
        info = {"relevant": len(u.get("relevant_ids", [])), "unique": len(u.get("postings", [])),
                "needs_more": u.get("needs_more"), "live_calls_used": u.get("live_calls_used", 0)}
    elif node == "broaden_search":
        info = {"retry": u.get("broaden_retries"), "plan": u.get("plan")}
    elif node == "analyse_batch":
        br = (u.get("batch_results") or [{}])[0]
        info = {"batch_id": br.get("batch_id"), "n_postings": br.get("n_postings"), "method": br.get("method")}
    elif node == "merge_analysis":
        info = {"outlook": (u.get("outlook") or {}).get("label"), "n_batches": (u.get("outlook") or {}).get("n_batches")}
    elif node == "write_brief":
        info = {"outlook": (u.get("brief") or {}).get("hiring_outlook", {}).get("label")}
    return info


def _run_leg(record: RunRecord, payload: Any) -> None:
    """Worker thread: stream the graph until it pauses or finishes. Never raises."""
    graph = get_graph()
    try:
        paused = None
        for chunk in graph.stream(payload, _config(record.thread_id), stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    paused = update[0].value
                else:
                    record.emit("node", node=node, label=NODE_LABELS.get(node, node), data=_summarise(node, update))
        state = graph.get_state(_config(record.thread_id)).values
        if paused is not None:
            record.status = "paused"
            record.emit("pause", pause=paused)
        elif state.get("cancelled"):
            record.status = "cancelled"
            record.emit("cancelled", message=(state.get("warnings") or ["Run cancelled."])[-1])
        else:
            record.status = "done"
            record.emit("done", outlook=(state.get("brief") or {}).get("hiring_outlook"))
    except Exception as exc:  # graceful degradation: report, never crash the server
        log.exception("run %s failed", record.thread_id)
        record.status = "error"
        record.emit("error", message=f"{type(exc).__name__}: {exc}")


def _start_leg(record: RunRecord, payload: Any) -> None:
    record.status = "running"
    record.loop = asyncio.get_running_loop()
    record.task = asyncio.create_task(asyncio.to_thread(_run_leg, record, payload))


# ------------------------------------------------------------------ app
app = FastAPI(title="Talent Market Scout API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(
        {o.strip() for o in get_settings().frontend_origin.split(",") if o.strip()}
        | {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"}
    ),
    allow_origin_regex=get_settings().frontend_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    s = get_settings()
    return {"ok": True, "jobs_sources": s.source_chain, "live_api": s.allow_live_api, "checkpointer": s.checkpointer}


@app.post("/runs", status_code=201)
async def start_run(body: StartRun) -> dict[str, Any]:
    """Start a new run on a fresh thread; returns immediately with its thread_id."""
    if not body.raw_request and not body.role:
        raise HTTPException(422, "Provide raw_request or role")
    state_in: dict[str, Any]
    if body.role:
        req = {k: v for k, v in body.model_dump(include={"role", "location", "seniority", "work_mode", "currency"}).items() if v}
        req.setdefault("location", "")
        state_in = {"request": req}
    else:
        state_in = {"raw_request": body.raw_request}
    if body.user_id:
        state_in["user_id"] = body.user_id
    thread_id = str(uuid.uuid4())
    record = RunRecord(thread_id=thread_id)
    RUNS[thread_id] = record
    record.emit("status", status="started", nodes=NODE_ORDER)
    _start_leg(record, state_in)
    return {"thread_id": thread_id, "stream_url": f"/runs/{thread_id}/stream", "status_url": f"/runs/{thread_id}"}


@app.get("/runs/{thread_id}/stream")
async def stream_run(thread_id: str, after: int = Query(0, ge=0)) -> StreamingResponse:
    """SSE stream of events with seq > `after`. Ends after a pause, done or error event."""
    record = RUNS.get(thread_id)
    if record is None:
        raise HTTPException(404, "Unknown run (or server restarted: use GET /runs/{id})")

    async def gen():
        sent = after
        while True:
            for ev in record.events[sent:]:
                sent = ev["seq"]
                yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev, default=str)}\n\n"
                if ev["type"] in ("pause", "done", "error", "cancelled"):
                    return
            record.wake.clear()
            if len(record.events) > sent:
                continue
            try:
                await asyncio.wait_for(record.wake.wait(), timeout=KEEPALIVE_S)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/runs/{thread_id}/resume", status_code=202)
async def resume_run(thread_id: str, body: ResumeRun) -> dict[str, Any]:
    """Resume a paused run on the SAME thread with Command(resume=...)."""
    graph = get_graph()
    snap = graph.get_state(_config(thread_id))
    if not snap.values:
        raise HTTPException(404, "Unknown run")
    if not snap.interrupts:
        raise HTTPException(409, "Run is not paused")
    pause = snap.interrupts[0].value
    value: Any
    if body.cancel or (pause["type"] == "approve_plan" and body.approved is False):
        value = {"cancel": True}  # clarify/approve_plan route to END
    elif pause["type"] == "clarify":
        if body.answers is None:
            raise HTTPException(422, "This pause needs `answers`")
        value = body.answers
    else:
        value = {"plan": body.plan} if body.plan else True
    # After a server restart the run lives only in the (SQLite) checkpointer: rebuild its record
    # as paused, since the checkpointer just told us it is waiting at an interrupt.
    record = RUNS.get(thread_id) or RUNS.setdefault(thread_id, RunRecord(thread_id=thread_id, status="paused"))
    if record.status == "running":
        raise HTTPException(409, "Run is already running")
    record.emit("status", status="cancelling" if value == {"cancel": True} else "resumed", pause_type=pause["type"])
    _start_leg(record, Command(resume=value))
    return {"thread_id": thread_id, "resumed": pause["type"], "stream_url": f"/runs/{thread_id}/stream?after={len(record.events) - 1}"}


@app.post("/runs/{thread_id}/cancel", status_code=202)
async def cancel_run(thread_id: str) -> dict[str, Any]:
    """Stop a run that is waiting at a pause. The graph routes to END, so nothing more is fetched.
    (A leg that is already running finishes its current step and stops at the next pause.)"""
    return await resume_run(thread_id, ResumeRun(cancel=True))


@app.get("/runs/{thread_id}")
def get_run(thread_id: str) -> dict[str, Any]:
    """Current state of a run, read from the checkpointer (works across restarts with SQLite)."""
    snap = get_graph().get_state(_config(thread_id))
    if not snap.values:
        raise HTTPException(404, "Unknown run")
    v = snap.values
    record = RUNS.get(thread_id)
    if record and record.status in ("running", "error"):
        status = record.status
    else:
        status = ("paused" if snap.interrupts else "cancelled" if v.get("cancelled")
                  else "done" if v.get("brief") else "running")
    return {
        "thread_id": thread_id,
        "status": status,
        "next": list(snap.next),
        "pause": snap.interrupts[0].value if snap.interrupts else None,
        "request": v.get("request"),
        "plan": v.get("plan"),
        "qa_history": v.get("qa_history", []),
        "counts": {"unique_postings": len(v.get("postings", [])), "relevant": len(v.get("relevant_ids", [])),
                   "broaden_retries": v.get("broaden_retries", 0), "live_calls_used": v.get("live_calls_used", 0)},
        "brief": v.get("brief"),
        "brief_markdown": v.get("brief_markdown"),
        "events": record.events if record else [],
        "error": next((e["message"] for e in reversed(record.events) if e["type"] == "error"), None) if record else None,
    }


@app.get("/budget")
def get_budget() -> dict[str, Any]:
    return budget_report()


@app.get("/graph")
def get_graph_diagram() -> dict[str, str]:
    return {"mermaid": get_graph().get_graph().draw_mermaid()}
