from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, engine
from . import models
from .routers import accounts, outreach, intent

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="OutreachOS Complete",
    description="Full-stack demo: FastAPI + SQLite + Ollama + Next.js",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # relax for demo
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "OutreachOS"}


# Routers
app.include_router(accounts.router, prefix="/api/accounts", tags=["accounts"])
app.include_router(outreach.router, prefix="/api/outreach", tags=["outreach"])
app.include_router(intent.router, prefix="/api/intent", tags=["intent"])
