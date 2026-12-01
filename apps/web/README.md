# apps/web: GigBid v2 frontend

React + Vite + TypeScript. Nine screens, laid out as in `docs/wireframes/index.html`.

```
npm install
npm run dev          # http://localhost:5173, /api proxied to FastAPI on :8000 (make api)
npm run build        # type-check + production build
npx playwright test  # 6 e2e specs (uses installed Microsoft Edge; no backend needed)
```

## Status (honest)

| Area | State |
|---|---|
| Routes: login/onboarding, inbox, jobs/:id, studio/:id, runs/:id, pipeline, messages, analytics, settings | Built |
| Studio approve / edit / reject | Calls the real FastAPI `POST /api/runs/{thread}/approval` when the API is up; otherwise sample mode (clearly labelled, nothing is sent) |
| Evidence on hover (keyboard focusable) | Built (`EvidenceHover` in `src/App.tsx`) |
| Degraded-mode banner | Built (shown when `/api/health` fails) |
| Playwright: onboarding, approve, reject with reason, edit, degraded banner (+ inbox) | 6 / 6 pass locally |
| Inbox, job detail, run viewer, pipeline, messages | **Sample data** from real v2 fake-LLM runs (`src/data.ts`), not yet API-backed |
| Analytics | Empty state only; no numbers invented |
| SSE streaming of LangGraph progress | **Not built** (run viewer is a recorded run) |
| Auth | **Not built** (login is a UI stub) |
| Typed client generated from OpenAPI | **Not done**: `src/lib/api/client.ts` is hand-written; replace with `openapi-typescript` output |
| Mobile | Tables collapse to cards below 700px; not tested on a device |
