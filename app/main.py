"""FastAPI application entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.database import init_db
from app.routers import auth


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # create SQLite tables on startup
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(auth.router)


@app.get("/")
def root():
    return {"app": settings.app_name, "docs": "/docs"}
