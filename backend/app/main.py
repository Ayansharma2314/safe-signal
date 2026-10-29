from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import routes_alerts, routes_dashboard, routes_incidents, routes_meta
from .config import get_settings
from .db import get_session_factory, init_db
from .domain.workflow import WorkflowError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("safesignal")

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.seed_on_startup:
        from .seed import seed_if_empty

        with get_session_factory()() as session:
            seed_if_empty(session)
    logger.info(
        "SafeSignal AI %s ready (env=%s, llm=%s, autonomous_dispatch=%s)",
        settings.app_version,
        settings.environment,
        settings.llm_configured,
        settings.autonomous_dispatch_enabled,
    )
    yield


app = FastAPI(
    title="SafeSignal AI",
    version=settings.app_version,
    description=(
        "Human-in-the-loop transport incident triage for smart-city and campus operations. "
        "Deterministic prioritisation; the LLM is limited to extraction and drafting."
    ),
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
    openapi_url=f"{settings.api_prefix}/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(WorkflowError)
async def workflow_error_handler(_request: Request, exc: WorkflowError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": f"{settings.api_prefix}/docs",
        "api": settings.api_prefix,
        "notice": "Advisory triage only. No autonomous dispatch or traffic control.",
        "time": datetime.now(timezone.utc).isoformat(),
    }


app.include_router(routes_meta.router, prefix=settings.api_prefix)
app.include_router(routes_dashboard.router, prefix=settings.api_prefix)
app.include_router(routes_incidents.router, prefix=settings.api_prefix)
app.include_router(routes_alerts.router, prefix=settings.api_prefix)
