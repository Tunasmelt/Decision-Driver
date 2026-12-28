"""The HowSure API. Each module in howsure.api that defines `router` is served under /v1."""

import importlib
import pkgutil
from contextlib import asynccontextmanager

from fastapi import FastAPI

from howsure import api
from howsure.store import db


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    db.close()


app = FastAPI(title="HowSure", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


for module in sorted(m.name for m in pkgutil.iter_modules(api.__path__)):
    router = getattr(importlib.import_module(f"howsure.api.{module}"), "router", None)
    if router is not None:
        app.include_router(router, prefix="/v1")
