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
| `src/hooks/useRun.ts` | Side effects: start / resume / load / show example, follow the stream, re-sync from `GET /runs/{id}` if the stream drops. A 404 for a run means the server lost it (restart) and is shown as "Session expired, start again" |
| `src/hooks/useBackendStatus.ts` | Polls `/health`; shows "Waking server…" during a free-tier cold start (retries for up to 90 s) before saying "API offline" |
| `src/examples/` | The two `samples/` briefs, copied by `npm run sync-examples` (runs before `dev`/`build`), shown as pre-generated example results with no API call |
| `src/hooks/useHistory.ts` | Past runs in `localStorage` (finished briefs are kept, so they open after a backend restart) |
| `src/components/run` | LangGraph stepper + event log |
| `src/components/pauses` | Clarify modal (pause 1), editable plan form (pause 2, sends only changed fields) |
| `src/components/brief` | KPI cards, charts, insights, recommendations, run notes, export |
| `src/lib/format.ts` | Money and percentages, with the SAME rules as the backend (`format_money`, `stats.pct`), so dashboard and brief text always agree |

## Design system
- **Tokens:** `src/index.css`. Raw values are CSS variables in `:root` (light) and `.dark` (dark), mapped to
  Tailwind utilities by `@theme inline` (Tailwind v4's replacement for `tailwind.config`). The default Tailwind
  palette is disabled, so only token classes exist: `bg-surface`, `text-text-muted`, `border-border`,
  `bg-primary-soft`, `text-success`, `bg-warning-soft`, ...
- **Charts** read the same variables at runtime (`components/brief/chartTheme.ts`), with one series colour per
  metric. Bars carry direct value labels, so colour is never the only cue.
- **Primitives:** `components/ui/` (`Card`, `Badge`, `Button`, `Stat`, `Field`, `Modal`, `Alert`, `Skeleton`). Components
  compose these instead of styling surfaces themselves.
- **Font:** Inter (`@fontsource/inter`, weights 400-700); KPI numbers use `tabular-nums`.
- All text/background token pairs meet WCAG AA in both themes (checked with axe-core on every screen).

Deployment: see [../DEPLOY.md](../DEPLOY.md) (`vercel.json` is in this folder).
