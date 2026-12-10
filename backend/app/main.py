import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (registers tables)
from .core.auth import require_auth
from .core.config import settings
from .db import SessionLocal, init_db
from .routers import accounts, auth, dashboard, intent, outreach, system, users
from .services import scoring_config

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        scoring_config.load(db)
    yield


app = FastAPI(
    title="OutreachOS API",
    description=(
        "AI-powered outbound platform: collect buyer signals, research accounts with an "
        "LLM (local Ollama or the Claude API) + RAG, score intent, generate personalised "
        "outreach and track replies."
    ),
    version=settings.version,
    lifespan=lifespan,
)

@app.middleware("http")
async def json_errors(request: Request, call_next):
    """Turn unexpected errors into a JSON 500 *inside* the CORS middleware, so the
    browser can read the error instead of reporting a CORS / network failure."""
    try:
        return await call_next(request)
    except Exception:
        logging.getLogger("app").exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server"})


# Added after the error middleware, so it wraps it (Starlette: last added = outermost).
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
app.include_router(users.router, prefix="/api/users", tags=["users"], dependencies=protected)
