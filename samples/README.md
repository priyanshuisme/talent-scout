# Sample runs

Both briefs were produced by the real agent on 2026-12-13: the Gemini LLM, the Jooble provider, and the full graph
including both pauses. No synthetic fixtures were used (Jooble was the only source). The clear run was served from
Jooble responses recorded in earlier approved live runs (`live API calls: 0`); the ambiguous run searched live with
the India key (`live API calls: 6`, approved by the author). Both runs used a separate memory user
(`--user samples`), so no remembered preferences leaked in. Examples are Indian on purpose: Bangalore and Karnataka.

| Folder | Request | What it shows |
|---|---|---|
| `clear_run/` | Data Analyst, Bangalore | Clear request: no clarifying questions. The plan pause is auto-approved, and the LLM's own plan matched the recorded searches. 211 postings analysed in 3 parallel batches; only skills with enough evidence are recommended. |
| `ambiguous_run/` | Engineer, Karnataka | Pause 1: the agent asked 2 questions (`questions.json`): which engineering discipline, and which city in Karnataka; answered "Software Engineer" / "Bangalore". Pause 2: the agent's own plan (Software Engineer, Software Developer, Backend Engineer in Bangalore) was approved as proposed. 328 postings analysed in 4 parallel batches; 13 LLM skill mentions not found in their postings were dropped. This run made **6 live Jooble calls** (India key), with the author's permission. |

Each folder holds `brief.json` (full brief plus the computed evidence), `brief.md` (the readable brief) and `questions.json`
(the questions asked and the answers given; empty for the clear run).

Reproduce (from `backend/`):
```bash
python -m app.cli "Data Analyst, Bangalore" --user samples --sources jooble --auto-approve --out ../samples/clear_run
python -m app.cli "Engineer, Karnataka" --user samples --sources jooble --answer "role_discipline=Software Engineer" \
  --answer "location_scope=Bangalore" --auto-approve --out ../samples/ambiguous_run
```
Add `--allow-live` to let uncached searches call Jooble. Each call counts against the daily budget.
