import json
from pathlib import Path

from fastapi import APIRouter

from app.deps import CurrentUser

router = APIRouter(prefix="/api/quality", tags=["quality"])
RESULTS = Path(__file__).parents[1] / "evals" / "results"


@router.get("")
def get_quality(_: CurrentUser) -> dict:
    """The saved results of the last evaluation."""
    return {
        name: json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        for name in ("retrieval", "access")
        for path in [RESULTS / f"{name}.json"]
    }
