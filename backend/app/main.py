"""AaharSetu backend. Run from the backend folder:  uvicorn app.main:app --reload"""
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()  # reads backend/.env before anything else looks at settings

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app import fresh_demo  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.routers import agent, approvals, batches, core, dev, public, voice  # noqa: E402
from app.seed import is_empty, load_seed  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with Session(engine) as session:
        if is_empty(session):
            load_seed(session)
    yield


app = FastAPI(title="AaharSetu API", version="0.1.0", lifespan=lifespan)

# Prototype: any origin may call the API (the phone app and the public QR page are on other domains).
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def fresh_demo_for_each_visitor(request, call_next):
    fresh_demo.before_request(request.url.path, request.method, engine)
    return await call_next(request)


@app.get("/health", tags=["health"])
def health():
    return {"ok": True}


app.include_router(core.router)
app.include_router(batches.router)
app.include_router(public.router)
app.include_router(agent.router)
app.include_router(approvals.router)
app.include_router(voice.router)
if os.getenv("DEV_ROUTES", "1") == "1":
    app.include_router(dev.router)
