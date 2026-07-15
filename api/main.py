# api/main.py
"""
FastAPI application for the SimWatch dashboard backend.

All routes are prefixed with /api so nginx can proxy them from the dashboard
container without ambiguity.  CORS is wide-open (allow_origins=["*"]) since
both services run inside the same Docker network and there is no public
internet exposure.

Routers registered here:
  /api/overview    — summary stats, server health, recent logins
  /api/gateway     — gateway / load-balancer time-series
  /api/servers     — server list, per-server metrics, topology
  /api/users       — sessions, events, department activity, user detail
  /api/developers  — developer events feed
  /api/anomalies   — findings list, resolve action, heatmap
  /api/incidents   — open incidents, incident history
  /api/tenants     — tenant list, per-tenant activity
  /api/config      — sim_control read/write, lifecycle actions, scenarios
  /api/stream      — Server-Sent Events live feed
  /api/health      — container health check
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import (
    overview, gateway, users, developers,
    anomalies, config, servers, incidents, tenants, stream,
)

app = FastAPI(title="Sim Dashboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(overview.router)
app.include_router(gateway.router)
app.include_router(servers.router)
app.include_router(users.router)
app.include_router(developers.router)
app.include_router(anomalies.router)
app.include_router(incidents.router)
app.include_router(tenants.router)
app.include_router(config.router)
app.include_router(stream.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
