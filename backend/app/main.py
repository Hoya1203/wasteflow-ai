from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .engine import WasteFlowEngine
from .ledger import verify as verify_ledger
from .models import Ledger, PlanResult

VERSION = "1.0.0"

app = FastAPI(
    title="WasteFlow AI",
    version=VERSION,
    summary="Turn kitchen surplus into an auditable diversion plan in one call.",
    description=(
        "A deterministic safety gate, a recipient matcher and a hash-chained "
        "diversion ledger for food-service surplus. No API keys, no model in "
        "the decision path."
    ),
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

engine = WasteFlowEngine()

WEB_DIR = Path(__file__).resolve().parents[2] / "web"


class PlanRequest(BaseModel):
    scenario_id: str = "gwangalli-banquet"
    now: str | None = None


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": VERSION,
        "engine": "deterministic",
        "rules": len(engine.rules()),
        "scenarios": len(engine.scenarios),
        "factors_version": engine.factors.version,
    }


@app.get("/api/scenarios")
def scenarios() -> dict:
    return {"scenarios": engine.scenario_list()}


@app.get("/api/recipients")
def recipients() -> dict:
    return {"recipients": [r.model_dump() for r in engine.recipients]}


@app.get("/api/rules")
def rules() -> dict:
    return {"rules": engine.rules(),
            "factors": engine.factors.model_dump()}


@app.post("/api/plan", response_model=PlanResult)
def make_plan(request: PlanRequest) -> PlanResult:
    try:
        return engine.plan(request.scenario_id, request.now)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown scenario: {request.scenario_id}") from None


@app.get("/api/plan/{plan_id}", response_model=PlanResult)
def get_plan(plan_id: str) -> PlanResult:
    plan = engine.plans.get(plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="plan not found; POST /api/plan first")
    return plan


@app.post("/api/verify")
def verify(request: Ledger) -> dict:
    ok = verify_ledger(request)
    return {"verified": ok, "entries": len(request.entries),
            "root": request.root if ok else None,
            "message": "chain intact" if ok else "hash chain broken"}


if WEB_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
