import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.agent import runner
from app.agent.planner import planner_name
from app.api import auth, documents, quality, questions, reports, requests
from app.config import get_settings
from app.deps import Db
from app.requests import NotPossible
from app.retrieval_models import get_models

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if get_settings().environment != "test":
        runner.close_interrupted()
        threading.Thread(target=get_models, daemon=True).start()  # ready for the first question
    yield


app = FastAPI(title="Marginalia", version="0.1.0", lifespan=lifespan)
for module in (auth, questions, documents, requests, reports, quality):
    app.include_router(module.router)


@app.exception_handler(NotPossible)
def not_possible(_request: Request, error: NotPossible) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/health", tags=["health"])
def health(db: Db) -> dict:
    try:
        db.execute(text("SELECT 1"))
    except Exception as error:
        raise HTTPException(503, "The database is not reachable") from error
    demo = get_settings().environment != "production"
    return {"status": "ok", "model": planner_name(), "demo": demo}
