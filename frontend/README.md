# Cybercrime Triage — Frontend

A React (Vite + Tailwind CSS) console for the Cybercrime Triage AI backend, split
into two dashboards over the same case data.

| Route | Audience | Shows |
| --- | --- | --- |
| `/` | The complainant | The incident form and the consumer mitigation track only — each step with its authority and citation. Any step can be questioned. |
| `/cyber` | The cybercrime cell | The full outlook on every filed case: classification, provisional legal category, analyst reasoning, retrieval and routing internals, post-OCR text, incident tags, the consumer track as issued, and the SOC investigation playbook with its MITRE ATT&CK tail — plus the inbound query queue. |

The split is deliberate. A victim acting inside the golden hour should be reading
seven actions, not an analyst's case file, so the SOC playbook, the legal section
and the pipeline internals never render on `/`.

## Prerequisites

- Node.js 18+ (tested on 22)
- The FastAPI backend running (see the project root `README`):
  ```bash
  uv run uvicorn app.main:app --reload   # http://localhost:8000
  ```
  Ollama must be running with `llama3.2` and `nomic-embed-text` pulled.

## Run

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Log in with **any** username and password (demo mode — no real auth).

## Configuration

The backend URL defaults to `http://localhost:8000`. To change it, create a `.env`
file (see `.env.example`):

```
VITE_API_URL=http://localhost:8000
```

## How it connects

`src/api/client.js` posts a multipart form (`query` + `file`) to
`POST /api/v1/analyze` and renders the returned `AnalysisResponse` — notably the
two step arrays, `consumer_mitigation_steps` and `soc_investigation_playbook`.
Each entry is an object carrying `origin` (`playbook` / `mitre` / `analyst`),
`authority`, `reference_id` and `url`; the UI relies on `origin` to separate
sourced guidance from model-written guidance, so do not flatten these to strings.
CORS for `http://localhost:5173` is enabled in `app/main.py`.

## The dashboard handoff

`src/lib/caseStore.js` is the bridge between the two views, backed by
`localStorage` under two keys:

- `cct_cases` — `{ id, createdAt, filedBy, incident, result }`, where `result` is
  the untouched `AnalysisResponse`. The cyber dashboard renders fields the victim
  view never shows, so the whole response is kept rather than a projection.
- `cct_questions` — `{ id, caseId, stepRef, stepText, text, askedBy, askedAt,
  answer, answeredBy, answeredAt }`. `stepRef` is the step's `reference_id`
  (e.g. `IN-CONS-003`), which is what anchors a question to the exact guidance it
  was raised against; it is `null` for a general case question.

The round trip: the complainant asks on a step → the question lands in the cyber
console's query queue with the step quoted above it → the cell replies → the
answer appears in the complainant's own thread under that same step.

Components subscribe through `useCaseStore()`, a `useSyncExternalStore` wrapper.
It also listens for the `storage` event, so a question raised in one tab shows up
in a cyber console already open in another **without a reload**.

Caveat: this is a browser-local transport, not a case management system. Everything
lives in the reporter's own `localStorage` — clearing site data drops it, and it
never leaves the machine. Swapping `caseStore.js` for a backend collection is the
natural next step; nothing above it depends on the storage medium.
