import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (registers tables)
from .core.auth import require_auth
from .core.config import settings
from .db import init_db
from .routers import accounts, auth, dashboard, intent, outreach, system

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="OutreachOS API",
    description=(
        "AI-powered outbound platform: capture buyer signals, research accounts with a "
        "local LLM + RAG, score intent and generate personalised outreach."
    ),
    version=settings.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "service": settings.app_name, "version": settings.version}


protected = [Depends(require_auth)]
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(accounts.router, prefix="/api/accounts", tags=["accounts"], dependencies=protected)
app.include_router(outreach.router, prefix="/api/outreach", tags=["outreach"], dependencies=protected)
app.include_router(intent.router, prefix="/api/intent", tags=["intent"], dependencies=protected)
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"], dependencies=protected)
app.include_router(system.router, prefix="/api/system", tags=["system"], dependencies=protected)
