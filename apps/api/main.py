"""
RecoverAI API - a thin application layer over the decision core.

Boot: uvicorn apps.api.main:app --reload   (from the project root)
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.config import Settings, get_settings
from apps.api.deps import require_token
from apps.api.routers import admin, cases, health, lab, policy, queue, webhooks
from recoverai.db.converter import persist_policy_defaults
from recoverai.db.session import get_engine, get_session_factory, init_db
from recoverai.services.recovery.model_store import load_model


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.provider == "razorpay" and settings.razorpay_mode != "test":
        raise ValueError("Phase 7A supports Razorpay test mode only")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = get_engine(settings.database_url)
        init_db(engine)
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = get_session_factory(engine)
        app.state.model = load_model(settings.artifact_dir)
        with app.state.session_factory() as session:
            persist_policy_defaults(session)  # idempotent singleton bootstrap
        yield
        engine.dispose()

    app = FastAPI(
        title="RecoverAI API",
        version="0.1.0",
        description=(
            "AI Revenue Recovery Orchestrator: detect revenue at risk, diagnose, "
            "generate interventions, decide within policy, execute, measure money "
            "recovered - with a complete audit trail for every decision."
        ),
        lifespan=lifespan,
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    token_deps = [Depends(require_token)] if settings.api_token else []
    # health stays open for monitoring; everything else is token-gated when configured
    app.include_router(health.router, prefix="/api")
    app.include_router(webhooks.router, prefix="/api")
    for router in (queue.router, queue.eval_router, cases.router, policy.router, lab.router, admin.router):
        app.include_router(router, prefix="/api", dependencies=token_deps)
    return app


app = create_app()
