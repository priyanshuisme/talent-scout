# Sample runs

Both briefs were produced by the real agent on 2026-12-12: the Gemini LLM, the Jooble provider, and the full graph
including both pauses. No synthetic fixtures were used. To protect the Jooble quota, the runs used **live calls
blocked**: every posting comes from Jooble responses recorded during earlier approved live runs, served from the
response cache (`live API calls: 0` in each run's notes). Both runs used a separate memory user
(`--user samples`), so no remembered preferences leaked in.

| Folder | Request | What it shows |
|---|---|---|
| `clear_run/` | Data Analyst, Bangalore | Clear request: no clarifying questions. The plan pause is auto-approved, and the LLM's own plan matched the recorded searches. 212 postings analysed in 3 parallel batches. |
| `ambiguous_run/` | Engineer, Texas | Pause 1: the agent asked 2 questions (`questions.json`), answered "Software Engineer" / "Austin, TX". Pause 2: the user edited the plan to the title variants and location recorded live. 258 postings. |

Each folder holds `brief.json` (full brief plus the computed evidence), `brief.md` (the readable brief) and `questions.json`
(the questions asked and the answers given; empty for the clear run).

Reproduce (from `backend/`):
```bash
python -m app.cli "Data Analyst, Bangalore" --user samples --sources jooble --auto-approve --out ../samples/clear_run
python -m app.cli "Engineer, Texas" --user samples --sources jooble --answer "1=Software Engineer" --answer "2=Austin, TX" \
  --plan-titles "Software Engineer,Software Developer,Full Stack Engineer" --plan-location "Austin, TX" --out ../samples/ambiguous_run
```
Add `--allow-live` to let uncached searches call Jooble. Each call counts against the daily budget.
