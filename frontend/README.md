# Talent Market Scout — frontend

Vite + React 19 + TypeScript + Tailwind CSS 4 + Recharts + lucide-react. It talks to the FastAPI backend in `../backend`.

```bash
npm install
cp .env.example .env.local     # VITE_API_URL, default http://localhost:8000
npm run dev                    # http://localhost:5173 (start the backend first)
npm run build && npm run lint
```

## Structure
| Path | Role |
|---|---|
| `src/lib/types.ts` | Types mirroring `backend/app/api.py`, `models.py`, `stats.py` |
| `src/lib/api.ts` | The only module that calls the API. It also has the fetch-based SSE reader. We avoid `EventSource` because the server ends the stream at each pause and `EventSource` would auto-reconnect and replay; we reconnect with `?after=<seq>` after resuming |
| `src/lib/runMachine.ts` | Pure reducer: `idle → running → paused_clarify / paused_plan → running → done / error`, plus `deriveProgress` (active graph node from SSE events) |
| `src/hooks/useRun.ts` | Side effects: start / resume / load, follow the stream, re-sync from `GET /runs/{id}` if the stream drops |
| `src/hooks/useHistory.ts` | Past runs in `localStorage` (finished briefs are kept, so they open after a backend restart) |
| `src/components/run` | LangGraph stepper + event log |
| `src/components/pauses` | Clarify modal (pause 1), editable plan form (pause 2, sends only changed fields) |
| `src/components/brief` | KPI cards, charts, insights, recommendations, run notes, export |
| `src/lib/format.ts` | Money and percentages, with the SAME rules as the backend (`format_money`, `stats.pct`), so dashboard and brief text always agree |

Deployment: see [../DEPLOY.md](../DEPLOY.md) (`vercel.json` is in this folder).
