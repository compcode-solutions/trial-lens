"""HTTP: POST /ask and GET /health. Run: uvicorn trials.api:app"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import asdict

import httpx
import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from .answer import ask
from .llm import Embedder, LLMClient, embedder_from_env, llm_from_env
from .retrieve import Store

log = logging.getLogger("trials")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)

    @field_validator("question")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = " ".join(v.replace("\x00", "").split())
        if len(v) < 3:
            raise ValueError("Type a question.")
        return v


def create_app(database_url: str | None = None, llm: LLMClient | None = None, embedder: Embedder | None = None) -> FastAPI:
    url = database_url or os.environ.get("DATABASE_URL", "postgresql://trials:trials@localhost:5432/trials")
    model, vectors = llm or llm_from_env(), embedder or embedder_from_env()

    @asynccontextmanager
    async def life(_: FastAPI):
        with psycopg.connect(url, autocommit=True) as conn:
            Store(conn, vectors).init()
        yield

    app = FastAPI(title="TrialLens", lifespan=life)

    @app.get("/health")
    def health() -> dict:
        with psycopg.connect(url, autocommit=True) as conn:
            return {"ok": True, "trials": Store(conn, vectors).count(), "embedder": vectors.name, "model_ready": model is not None}

    @app.post("/ask")
    def ask_route(q: Question) -> dict:
        if model is None:
            raise HTTPException(503, "No language model is set up on this server.")
        try:
            with psycopg.connect(url, autocommit=True) as conn:
                a = ask(q.question, Store(conn, vectors), model)
        except (httpx.HTTPError, KeyError, ValueError) as err:
            log.warning("model call failed: %s", type(err).__name__)  # the message can hold the endpoint's address
            raise HTTPException(502, "The language model did not answer. Try again in a minute.") from None
        return asdict(a)

    return app


def __getattr__(name: str):
    # Built on first use (uvicorn), so importing this module never needs settings.
    if name == "app":
        return create_app()
    raise AttributeError(name)
