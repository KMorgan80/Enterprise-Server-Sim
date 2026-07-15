# SimWatch

SimWatch is a synthetic enterprise monitoring platform. A Python simulator continuously generates realistic activity for a fake company — user logins, developer commits and deployments, server metrics, API gateway traffic — and injects configurable anomalies (brute force, credential stuffing, privilege escalation, data exfiltration, lateral movement, and more). A background analytics engine detects those anomalies in real time, and a React dashboard visualizes servers, users, developers, incidents, and findings as they happen.

It's built to look and behave like a real observability/security monitoring stack, without needing any real infrastructure or user data behind it — useful for demoing dashboards, testing detection logic, or experimenting with time-series data at a realistic scale.

## Tech stack

- **Simulator** — Python, generates streaming activity on a tick loop and writes directly to Postgres
- **Database** — TimescaleDB (Postgres + time-series extension)
- **Analytics engine** — Python background thread running anomaly detectors (brute force, off-hours access, impossible travel, lateral movement, data exfiltration, privilege escalation, and more) on a fixed cadence
- **API** — FastAPI, serves REST endpoints and a Server-Sent Events live feed
- **Dashboard** — React + Vite + Tailwind + Recharts, served via nginx
- **Orchestration** — Docker Compose

## Architecture

```
┌─────────────┐     ┌───────────────┐     ┌─────────┐     ┌───────────┐
│  simulator  │────▶│  TimescaleDB  │◀────│   api   │◀────│ dashboard │
│ + analytics │     │  (Postgres)   │     │(FastAPI)│     │  (React)  │
└─────────────┘     └───────────────┘     └─────────┘     └───────────┘
```

Four services run together via Docker Compose:

- `timescaledb` — the database, initialized from `db/schema.sql`
- `simulator` — seeds entities (servers, users, developers, tenants) then runs the tick loop + analytics thread
- `api` — FastAPI backend exposing `/api/*` routes for overview, servers, users, developers, gateway, anomalies, incidents, tenants, config, and a live SSE stream
- `dashboard` — the React frontend, built and served via nginx on port 3000

## Getting started

**Requirements:** Docker and Docker Compose.

1. Clone the repo:
   ```
   git clone <your-repo-url>
   cd sim-project
   ```
2. Copy the example environment file and adjust if you want:
   ```
   cp .env.example .env
   ```
3. Build and start everything:
   ```
   docker compose up --build
   ```
4. Open the dashboard at [http://localhost:3000](http://localhost:3000). The API is available directly at [http://localhost:8000](http://localhost:8000).

To stop everything:
```
docker compose down
```

Add `-v` to also wipe the database volume and start fresh next time.

If something seems stale after pulling changes, force a clean rebuild:
```
docker compose build --no-cache
docker compose up
```

## Project structure

```
.
├── analytics/        # Background anomaly-detection engine + individual detectors
├── api/              # FastAPI backend (routers, DB access)
├── dashboard/         # React + Vite frontend
├── db/               # Postgres schema
├── generators/        # Simulation logic (sessions, events, metrics, etc.)
├── seed/              # Initial entity seeding (servers, users, developers, tenants)
├── utils/             # Shared helpers (sim clock, etc.)
├── config.py          # Simulator configuration and anomaly rates
├── entrypoint.py       # Container entrypoint: seed → analytics thread → main loop
├── main.py            # Simulation tick loop
└── docker-compose.yml
```

## Configuration

Runtime behavior (simulation speed, anomaly injection rates, scenario triggers) can be adjusted live from the dashboard's Config page without restarting containers — the simulator polls a `sim_control` table for changes every few ticks.
