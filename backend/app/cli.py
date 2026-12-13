"""Terminal client: runs the agent and handles BOTH pauses interactively.

    python -m app.cli "Data Analyst, Bangalore"
    python -m app.cli "Engineer, Texas" --out ../samples/ambiguous_run
    python -m app.cli --role "Data Analyst" --location Bangalore --currency USD --auto-approve
    python -m app.cli "Engineer, Texas" --answer role_discipline=Software --answer location_scope=Austin --auto-approve
    python -m app.cli --budget                     # today's live API usage only

Live Jooble calls need BOTH `--sources jooble,fixture` (or JOBS_SOURCES) AND `--allow-live`
(or ALLOW_LIVE_API=1). Without them the run uses offline fixtures.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

NODE_LABELS = {
    "intake": "Reading request and remembered preferences",
    "check_clarity": "Checking whether the request is clear",
    "clarify": "Recorded your answers",
    "plan_search": "Drafting search plan",
    "approve_plan": "Plan approved",
    "fetch_postings": "Fetching postings (tool calls)",
    "broaden_search": "Too few postings: broadening search",
    "analyse_batch": "Analysed a batch of postings",
    "merge_analysis": "Merged batches and computed statistics",
    "write_brief": "Wrote the brief",
}


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="Talent Market Scout Agent (CLI)")
    p.add_argument("request", nargs="?", help='Free text, e.g. "Data Analyst, Bangalore"')
    p.add_argument("--role")
    p.add_argument("--location")
    p.add_argument("--seniority")
    p.add_argument("--work-mode", choices=["remote", "onsite", "hybrid"])
    p.add_argument("--currency", help="Report pay in this currency (remembered for next time)")
    p.add_argument("--user", default=None, help="User id for remembered preferences")
    p.add_argument("--thread-id", default=None, help="Reuse a thread id (with CHECKPOINTER=sqlite to resume later)")
    p.add_argument("--answer", action="append", default=[], metavar="QUESTION_ID=ANSWER",
                   help="Pre-supply an answer by question id or position, e.g. 1=Software (non-interactive)")
    p.add_argument("--auto-approve", action="store_true", help="Approve the search plan without asking")
    p.add_argument("--plan-titles", help="Non-interactive plan edit: comma-separated title variants")
    p.add_argument("--plan-location", help="Non-interactive plan edit: location to search")
    p.add_argument("--out", type=Path, help="Write brief.json, brief.md and questions.json to this folder")
    p.add_argument("--sources", help="Override JOBS_SOURCES, e.g. jooble,fixture")
    p.add_argument("--allow-live", action="store_true", help="Set ALLOW_LIVE_API=1 for this run")
    p.add_argument("--budget", action="store_true", help="Only print today's live API budget report")
    p.add_argument("--quiet", action="store_true", help="Print only the final brief")
    return p.parse_args(argv)


def _ask(prompt: str) -> str:
    if not sys.stdin.isatty():
        return ""
    try:
        return input(prompt)
    except EOFError:
        return ""


def _handle_clarify(payload: dict[str, Any], preset: dict[str, str]) -> dict[str, str]:
    print(f"\n⏸  I need a bit more detail (round {payload['round']} of {payload['max_rounds']}). {payload.get('reason', '')}")
    answers: dict[str, str] = {}
    for pos, q in enumerate(payload["questions"], 1):
        given = preset.get(q["id"], preset.get(str(pos)))  # by question id, or by position (1, 2, 3)
        if given is not None:
            answers[q["id"]] = given
            print(f"   {q['question']} -> {given} (pre-supplied)")
            continue
        print(f"\n   {q['question']}")
        opts = q.get("options") or []
        for i, o in enumerate(opts, 1):
            print(f"     {i}. {o}")
        raw = _ask("   Your answer (number or text): ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(opts):
            raw = opts[int(raw) - 1]
        answers[q["id"]] = raw
    return answers


def _handle_plan(payload: dict[str, Any], auto: bool) -> Any:
    plan = payload["plan"]
    print("\n⏸  Proposed search plan:")
    print(f"   Titles      : {', '.join(plan['title_variants'])}")
    print(f"   Location    : {plan['location']} ({plan.get('country') or '?'})")
    print(f"   Date range  : last {plan['date_range_days']} days")
    print(f"   Target      : ~{plan['target_postings']} postings, {plan['pages_per_search']} page(s) per title")
    if plan.get("rationale"):
        print(f"   Why         : {plan['rationale']}")
    if auto:
        print("   -> auto-approved")
        return True
    choice = _ask("   [Enter] approve, [e] edit, [r] reject: ").strip().lower()
    if choice in ("r", "reject", "n", "no"):
        return {"cancel": True}
    if choice != "e":
        return True
    edits: dict[str, Any] = {}
    titles = _ask(f"   Titles, comma separated (max {payload['limits']['max_title_variants']}) [{', '.join(plan['title_variants'])}]: ").strip()
    if titles:
        edits["title_variants"] = [t.strip() for t in titles.split(",") if t.strip()]
    loc = _ask(f"   Location [{plan['location']}]: ").strip()
    if loc:
        edits["location"] = loc
    days = _ask(f"   Date range in days [{plan['date_range_days']}]: ").strip()
    if days.isdigit():
        edits["date_range_days"] = int(days)
    pages = _ask(f"   Pages per title, 1-2 [{plan['pages_per_search']}]: ").strip()
    if pages.isdigit():
        edits["pages_per_search"] = int(pages)
    return {"plan": edits} if edits else True


def _print_budget() -> None:
    from app.tools.gateway import budget_report

    b = budget_report()
    scopes = ", ".join(f"{k}: {v}" for k, v in b["by_scope"].items()) or "none"
    print(f"\n💳 Live API budget ({b['date']} UTC): {b['calls']}/{b['cap']} calls used today, {b['remaining']} left "
          f"[{scopes}]" + (f"; exhausted: {', '.join(b['exhausted'])}" if b["exhausted"] else ""))


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    # Env overrides must be set before settings are first read.
    if args.sources:
        os.environ["JOBS_SOURCES"] = args.sources
    if args.allow_live:
        os.environ["ALLOW_LIVE_API"] = "1"

    from langgraph.types import Command

    from app.graph import get_graph

    if args.budget:
        _print_budget()
        return 0
    if args.request:
        state_in: dict[str, Any] = {"raw_request": args.request}
    elif args.role:
        state_in = {"request": {k: v for k, v in {"role": args.role, "location": args.location or "", "seniority": args.seniority,
                                                  "work_mode": args.work_mode, "currency": args.currency}.items() if v}}
    else:
        print('Give a request, e.g. python -m app.cli "Data Analyst, Bangalore"', file=sys.stderr)
        return 2
    if args.request and (args.currency or args.seniority or args.work_mode or args.location):
        from app.nodes.intake import parse_raw_request

        req = parse_raw_request(args.request)
        req.update({k: v for k, v in {"location": args.location, "seniority": args.seniority, "work_mode": args.work_mode,
                                      "currency": args.currency}.items() if v})
        state_in = {"request": req}
    if args.user:
        state_in["user_id"] = args.user

    preset = dict(a.split("=", 1) for a in args.answer if "=" in a)
    graph = get_graph()
    thread_id = args.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    questions_log: list[dict[str, Any]] = []
    if not args.quiet:
        print(f"🧭 Talent Market Scout | thread {thread_id}")

    payload: Any = state_in
    while True:
        interrupt_value = None
        for chunk in graph.stream(payload, config, stream_mode="updates"):
            for node, update in chunk.items():
                if node == "__interrupt__":
                    interrupt_value = update[0].value
                elif not args.quiet:
                    extra = ""
                    if node == "fetch_postings" and isinstance(update, dict):
                        extra = f" -> {len(update.get('relevant_ids', []))} relevant, live calls so far {update.get('live_calls_used', 0)}"
                    print(f"  ✓ {NODE_LABELS.get(node, node)}{extra}")
        if interrupt_value is None:
            break
        if interrupt_value["type"] == "clarify":
            answers = _handle_clarify(interrupt_value, preset)
            questions_log.append({"round": interrupt_value["round"], "questions": interrupt_value["questions"], "answers": answers})
            payload = Command(resume=answers)
        elif args.plan_titles or args.plan_location:
            edits: dict[str, Any] = {}
            if args.plan_titles:
                edits["title_variants"] = [t.strip() for t in args.plan_titles.split(",") if t.strip()]
            if args.plan_location:
                edits["location"] = args.plan_location
            print(f"\n⏸  Plan edited from the command line: {edits}")
            payload = Command(resume={"plan": edits})
        else:
            payload = Command(resume=_handle_plan(interrupt_value, args.auto_approve))

    state = graph.get_state(config).values
    if state.get("cancelled"):
        print(f"\n⏹  {(state.get('warnings') or ['Run cancelled.'])[-1]}")
        _print_budget()
        return 0
    print("\n" + state.get("brief_markdown", "(no brief produced)"))
    if args.out and state.get("brief"):
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "brief.json").write_text(json.dumps(state["brief"], indent=2, ensure_ascii=False))
        (args.out / "brief.md").write_text(state["brief_markdown"])
        (args.out / "questions.json").write_text(json.dumps(questions_log, indent=2, ensure_ascii=False))
        print(f"📁 Saved brief.json, brief.md, questions.json to {args.out}")
    _print_budget()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
