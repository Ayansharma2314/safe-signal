# SafeSignal AI

**Human-in-the-loop transport incident triage for a smart-city control room.**

SafeSignal AI turns raw operator, CCTV, sensor and crowd reports into structured incidents, a
deterministic and explainable priority, possible duplicate links, and an auditable response
workflow. An optional OpenAI-compatible model helps with information extraction and draft briefs.
It never assigns priority, dispatches resources, calls emergency services or changes traffic
infrastructure.

This repository is a one-month MVP/pilot. It is deliberately small enough to review end to end:
FastAPI + SQLite on the back end, React + Leaflet in the operator console, and Docker for a
repeatable macOS/Apple Silicon demo.

---

## What is included

- **Operator console** with four views:
  - **Overview** — active load, P1/P2 counts, unacknowledged incidents, duplicate reviews, category
    mix and recent activity.
  - **Incident queue** — search, status/category/priority filters, deterministic ordering, JSON
    export.
  - **Live map** — incident markers, priority bands, popups and a selected-incident panel.
  - **System & model** — scoring weights and version, bands, dedupe thresholds, LLM status and
    taxonomy; all served from `/api/config`.
- **Alert intake** — operator or simulated IoT/CCTV/sensor/crowd sources, sample alerts, optional
  coordinates, people and severity hints.
- **Triage drawer** — why the incident scored what it scored, extracted signals with evidence,
  location precision, confidence, duplicate candidates and raw reports.
- **Duplicate review** — mid-confidence matches wait for an operator; accepting merges the records
  and moves reports to the surviving incident; rejecting keeps both.
- **Response workflow** — acknowledge, start response, generate an advisory brief, approve and
  complete checklist items, add operator items, resolve, reopen.
- **Documented priority override** — a reason is mandatory; the original computed score remains
  visible and both the override and its removal are audited.
- **Audit tab** — every mutation is an immutable event with actor, action, message, timestamp and
  structured detail.
- **Health and configuration APIs**, OpenAPI docs, a demo seed, and integration tests.

### Safety boundaries

| Boundary | Implementation |
| --- | --- |
| Priority is not model-assigned | `app/domain/prioritization.py` is the only score producer. The LLM cannot write `priority_score`, `priority_band` or status. |
| LLM scope is narrow | Extraction, classification observations, brief summaries and draft checklist suggestions only. Output is validated against a strict schema; unknown signals are dropped. |
| Humans decide | Checklist suggestions must be approved before completion. Duplicate incident merges require an operator decision. Status changes are explicit operator actions. |
| No dispatch or traffic control | There are no dispatch, emergency-call or signal-control keys or endpoints. `/api/health` and `/api/config` expose the guarantees as `false`. |
| Everything is reviewable | Score factors, weights, band thresholds, duplicate reasons, extraction evidence, fallbacks and every workflow event are stored and shown. |
| No silent AI fallback | If the configured model is unavailable, the rules pipeline runs and the fallback reason is recorded and surfaced. |

> **Important:** this MVP has **no authentication or role-based access control**. The
> `X-Operator` header is an audit attribution, not proof of identity. Do not expose it to an
> untrusted network. Add SSO/RBAC and TLS before a real pilot.

---

## Architecture

```text
┌──────────────────────────────── Browser ─────────────────────────────────┐
│  React 19 + TypeScript + Leaflet                                        │
│  Overview · Queue · Map · System & model · Triage drawer · Intake modal  │
└───────────────────────────────────┬──────────────────────────────────────┘
                                    │ /api (same origin)
                     ┌──────────────▼──────────────┐
                     │ nginx (Docker) / Vite proxy │
                     └──────────────┬──────────────┘
                                    │
┌───────────────────────────────────▼──────────────────────────────────────┐
│ FastAPI                                                                  │
│  /api/alerts ──► extraction ──► deterministic severity/priority          │
│                     │                  │                                 │
│                     │                  ├─► duplicate detection           │
│                     │                  └─► audit event                   │
│  /api/incidents ──► human workflow ──► checklist / brief / override      │
│  /api/config, /api/dashboard, /api/map, /api/export                      │
└───────────────────────┬───────────────────────────┬──────────────────────┘
                        │                           │
                  SQLite (WAL)          Optional OpenAI-compatible LLM
             incidents, reports,        extraction + draft brief only
             links, checklist, events    (strict JSON schema, no tools)
```

**Priority pipeline**

1. Deterministic rules extract category, signals (injury, trapped, fire, blocked lane, etc.),
   people bucket, time and location. If enabled, the LLM may add structured observations; its JSON
   is validated and merged with evidence.
2. Severity is derived from category baseline + signal rules, or from an explicit operator hint.
3. A fixed weighted score produces the band. Critical severity has an 80-point floor.
4. Duplicate candidates are scored from distance, time and text similarity. High-confidence
   reports are linked as corroboration automatically; incident merges always wait for a human.
5. Every step is written to the incident audit trail.

| Factor | Weight |
| --- | ---: |
| Assessed severity | 35% |
| Incident type impact | 20% |
| People at risk | 15% |
| Location sensitivity | 10% |
| Source corroboration | 10% |
| Source reliability | 10% |

Bands: **P1 ≥ 80**, **P2 ≥ 65**, **P3 ≥ 45**, **P4 < 45**. The model version and factor breakdown
are returned with each incident and shown in the drawer.

---

## Quick start with Docker

Prerequisites: Docker Desktop (Compose v2). The images support Apple Silicon natively.

```bash
cp .env.example .env       # optional: edit LLM settings
docker compose up --build
```

Open:

- Operator console: <http://localhost:8080>
- API docs (Swagger UI): <http://localhost:8000/api/docs>
- Health check: <http://localhost:8000/api/health>

On first start the backend creates the SQLite database in the `safesignal-data` volume and seeds
demo incidents. The frontend is served by nginx, which proxies `/api` to the backend container;
no CORS configuration is needed for the Docker setup.

Useful commands:

```bash
docker compose logs -f backend     # follow API logs
docker compose down                # stop, keep the database volume
docker compose down -v             # stop and delete demo data
```

By default both ports bind to `127.0.0.1`. If you change that, add authentication and TLS first.

---

## Local development

Prerequisites: Python 3.11+, Node.js 20+.

### Backend

From the repository root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt

cd backend
python -m app.seed --reset
python -m uvicorn app.main:app --reload --port 8000
```

On Windows PowerShell use `.venv\Scripts\python.exe` instead of `source .venv/bin/activate`.
`python -m app.seed --reset` is destructive: it drops the local demo database and recreates it.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies `/api` to `http://127.0.0.1:8000` (override with
`VITE_API_PROXY`). For a non-proxied API deployment, set `VITE_API_BASE` at build time.

### Tests and checks

```bash
cd backend
pytest -q

cd ../frontend
npm run typecheck
npm run build
```

The backend suite covers rules extraction, location resolution, deterministic scoring, API
contracts, validation, idempotent IoT delivery, the full operator workflow, audit events, briefs,
checklist approval rules, priority overrides and duplicate accept/reject. The frontend checks
include a strict TypeScript build.

---

## Configuring an LLM (optional)

SafeSignal works fully without an LLM. Set these values in `.env` (Docker Compose reads it) or in
the environment when running the backend directly:

```dotenv
SAFESIGN_LLM_ENABLED=true
SAFESIGN_LLM_BASE_URL=https://api.openai.com/v1
SAFESIGN_LLM_API_KEY=sk-...
SAFESIGN_LLM_MODEL=gpt-4o-mini
```

Any OpenAI-compatible `/chat/completions` endpoint works. For a local model, point
`SAFESIGN_LLM_BASE_URL` at the server; from Docker on macOS, `host.docker.internal` reaches the
host:

```dotenv
SAFESIGN_LLM_ENABLED=true
SAFESIGN_LLM_BASE_URL=http://host.docker.internal:11434/v1
SAFESIGN_LLM_API_KEY=ollama
SAFESIGN_LLM_MODEL=qwen2.5:7b
# Set false if the local server does not support response_format=json_object.
SAFESIGN_LLM_JSON_MODE=false
```

The client requests JSON only, validates it with Pydantic, and falls back to deterministic rules
or template briefs on timeout, HTTP error or schema failure. Fallback reasons appear in the alert
response, incident extraction metadata and audit trail. The **System & model** view shows whether
the LLM is enabled, configured and which model is in use.

---

## Demo flow (about five minutes)

1. **Overview** — note the active load, P1 count and duplicate-review badge.
2. **New alert** — choose a sample or paste a report; submit it and inspect the resulting triage.
3. **Queue → open incident** — read *Why this incident scored N*. The six factors, weights and
   evidence are explicit.
4. **Duplicate review** — when a mid-confidence suggestion exists, accept it (merge into the
   surviving incident) or reject it. Both actions are audited.
5. **Generate brief** — a template or LLM draft appears with suggested checklist items. Approve an
   item before marking it done; add an operator item if needed.
6. **Override priority** — choose a band and write a reason. The original score stays visible; the
   override and its removal are both in **Audit**.
7. **Resolve / reopen** — resolution requires a code and note; reopening clears the resolution and
   records the previous one.
8. **Live map / System & model** — inspect geospatial distribution and the exact scoring and dedupe
   configuration.
9. **Simulate feed** — creates two demo IoT/operator alerts so the queue and map change live.

To restore the original demo data at any time: stop the backend, then
`python -m app.seed --reset` locally, or `docker compose down -v && docker compose up` in Docker.

---

## API overview

Interactive documentation is at `/api/docs`; the schema is `/api/openapi.json`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness, database status, LLM status, safety guarantees |
| `GET` | `/api/config` | Scoring, bands, dedupe thresholds, taxonomy, guarantees |
| `GET` | `/api/dashboard/summary` | Counts and category mix for the overview |
| `GET` | `/api/incidents` | Filter by status, priority, category, free text; paginate |
| `GET` | `/api/incidents/{ref}` | Full detail: score breakdown, reports, links, checklist, audit |
| `GET` | `/api/incidents/{ref}/audit` | Complete audit event list |
| `POST` | `/api/alerts` | Ingest an operator/IoT alert |
| `POST` | `/api/incidents/{ref}/status` | Acknowledge or start response |
| `POST` | `/api/incidents/{ref}/resolve` | Resolve with a required code and note |
| `POST` | `/api/incidents/{ref}/reopen` | Reopen a resolved incident |
| `POST` | `/api/incidents/{ref}/priority-override` | Documented priority override |
| `DELETE` | `/api/incidents/{ref}/priority-override` | Restore the deterministic band |
| `POST` | `/api/incidents/{ref}/duplicates/{link}/accept` | Merge the linked records |
| `POST` | `/api/incidents/{ref}/duplicates/{link}/reject` | Keep both records |
| `POST` | `/api/incidents/{ref}/brief` | Generate a draft brief + suggested checklist |
| `POST` | `/api/incidents/{ref}/checklist` | Add an operator checklist item |
| `PATCH` | `/api/incidents/{ref}/checklist/{id}` | Suggest / approve / complete an item |
| `GET` | `/api/map/incidents` | Active geolocated points and bounds |
| `GET` | `/api/export/incidents` | Sensitive operator export (raw text + audit) |
| `POST` | `/api/demo/simulate` | Add two simulated alerts when demo mode is enabled |

Mutations accept an optional `X-Operator` header. It is stored as the audit actor; it is **not**
authentication.

### Data model

- `incidents` — structured facts, deterministic score/band, override, status, resolution, merged
  pointer.
- `reports` — raw alert text, source, reporter, extraction metadata, optional `client_ref` unique
  per source for idempotent IoT delivery.
- `duplicate_links` — score, explainable reasons, human decision.
- `checklist_items` — generated/operator items with approval and completion state.
- `incident_events` — append-only workflow and triage audit trail.

SQLite runs in WAL mode with foreign keys and a busy timeout. It is suitable for a single-node
pilot, not for concurrent multi-instance production.

---

## Project layout

```text
backend/
  app/
    api/              FastAPI routers and request schemas
    domain/           extraction, geo, prioritization, dedupe, workflow, audit
    llm/              optional OpenAI-compatible client, prompts, briefs
    config.py         SAFESIGN_* settings
    db.py             SQLite engine/session
    models.py         SQLAlchemy tables
    seed.py           demo data
  tests/              unit + API integration tests
frontend/
  src/
    components/       drawer, dialogs, map, table, chrome
    views/            Overview, Incidents, MapPage, SystemPage
    styles/           control-room theme and responsive rules
    api.ts            typed API client
  nginx.conf          SPA + /api reverse proxy
docker-compose.yml
.env.example
```

---

## Limitations and production hardening

This is an honest MVP, not a certified emergency system.

- **No authentication, RBAC or multi-tenancy.** Add SSO, roles and per-action authorization.
- **No TLS.** Terminate TLS at a hardened reverse proxy.
- **SQLite is single-node.** Move to PostgreSQL before horizontal scaling or high write volume.
- **No real dispatch integrations.** That is intentional. Any future integration needs explicit
  legal, safety and human-factors review.
- **Map tiles need internet.** The console requests OpenStreetMap tiles (incident data is not sent,
  only tile coordinates). Self-host tiles for offline/air-gapped pilots.
- **Audit integrity is application-level.** A production system needs append-only/WORM storage and
  external retention controls.
- **Raw report text may contain personal data.** Treat exports as sensitive and define retention
  and redaction policies.
- **The demo endpoints are for pilots.** Set `SAFESIGN_ENABLE_DEMO_ENDPOINTS=false` outside demos.

---

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Console shows “API unreachable” | Backend on port 8000? In Docker, `docker compose ps`; locally, the uvicorn terminal. |
| Docker frontend loads but API fails | `docker compose logs backend`; wait for the backend health check. |
| `database is locked` | Use one backend process with SQLite. Stop extra uvicorn/Docker instances. |
| LLM not used | `SAFESIGN_LLM_ENABLED=true`, key set for remote hosts, model name correct. Check **System & model** and the audit fallback event. |
| Map is blank but markers are present | Internet access for OSM tiles; corporate proxies may block tile requests. |
| Port already in use | Change the host side of the ports in `docker-compose.yml`, or stop the other process. |
| Need a clean demo | `python -m app.seed --reset` locally or `docker compose down -v` with Docker. |
#   s a f e - s i g n a l  
 #   s a f e - s i g n a l  
 #   s a f e - s i g n a l  
 #   s a f e - s i g n a l  
 