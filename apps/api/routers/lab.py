from __future__ import annotations
import json

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/lab", tags=["lab"])


@router.get("/latest")
def latest_report(request: Request) -> dict:
    """Serves the committed Recovery Lab report verbatim.

    Lab runs stay CLI-only (`python -m recoverai.evaluation.run_experiment`);
    no background training infrastructure in this phase.
    """
    path = request.app.state.settings.results_dir / "recovery_lab_report.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="no lab report found - run python -m recoverai.evaluation.run_experiment",
        )
    return json.loads(path.read_text(encoding="utf-8"))
