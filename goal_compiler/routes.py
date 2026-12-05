"""HTTP endpoints for the goal compiler. Thin: the logic lives in service.py and debrief.py.

Mount in the main app with:  app.include_router(goal_compiler.routes.router)

    GET  /goals/metrics             the metric catalogue (ids, labels, units, shareable flag)
    POST /goals/compile             {"goal_text": "...", "research": false} -> CompileResult
    GET  /goals?approved_only=true  saved rules
    GET  /goals/{rule_id}           one saved rule
    POST /goals/{rule_id}/approve
    POST /goals/{rule_id}/reject    {"reason": "..."}
    POST /goals/{rule_id}/preview   {"user_id": "...", "days": 14} -> per-day results + summary
    POST /goals/debrief             DebriefFacts -> {"debrief": DebriefText, "source": "ai" | "template"}
"""
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from goal_compiler import debrief, rules, service
from goal_compiler.agent.llm import AgentUnavailable
from goal_compiler.catalogue import default_catalogue
from goal_compiler.schema import DebriefFacts

router = APIRouter(prefix="/goals", tags=["goals"])


class CompileRequest(BaseModel):
    goal_text: str
    research: bool = False


class RejectRequest(BaseModel):
    reason: str = ""


class PreviewRequest(BaseModel):
    user_id: str
    days: int = Field(default=14, ge=3, le=60)


@router.get("/metrics")
def metrics() -> List[dict]:
    return [m.model_dump(include={"id", "label", "unit", "category", "direction", "shareable", "description"})
            for m in default_catalogue().metrics]


@router.post("/compile", response_model=service.CompileResult)
def compile_goal(body: CompileRequest):
    try:
        return service.compile_goal(body.goal_text, research=body.research)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except AgentUnavailable as e:
        raise HTTPException(status_code=503, detail=f"The goal assistant is unavailable right now ({e}). Try again, "
                                                    "or pick one of the saved goals.")


@router.get("", response_model=List[service.CompileResult])
def list_goals(approved_only: bool = True):
    return service.list_saved(approved_only=approved_only)


@router.get("/{rule_id}", response_model=service.CompileResult)
def get_goal(rule_id: int):
    found = service.get_saved(rule_id)
    if found is None:
        raise HTTPException(status_code=404, detail="No such goal.")
    return found


@router.post("/{rule_id}/approve", response_model=service.CompileResult)
def approve_goal(rule_id: int):
    found = service.approve(rule_id)
    if found is None:
        raise HTTPException(status_code=404, detail="No such goal.")
    return found


@router.post("/{rule_id}/reject", response_model=service.CompileResult)
def reject_goal(rule_id: int, body: RejectRequest):
    found = service.reject(rule_id, body.reason)
    if found is None:
        raise HTTPException(status_code=404, detail="No such goal.")
    return found


def _past_data(user_id: str, days: int):
    """Daily values and baselines come from Jay's scoring_engine (see goal_compiler/README.md)."""
    try:
        import scoring_engine as se

        daily = se.get_daily_values(user_id, days)
        baseline = se.get_baselines(user_id)
    except (ImportError, AttributeError):
        raise HTTPException(status_code=503, detail="Testing on past data needs scoring_engine.get_daily_values "
                                                    "and scoring_engine.get_baselines.")
    low_fn = getattr(se, "get_low_recovery_dates", None)
    low = set(low_fn(user_id, days)) if low_fn else set()
    return daily, baseline, low


@router.post("/{rule_id}/preview")
def preview_goal(rule_id: int, body: PreviewRequest):
    rule = service.get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="No such goal.")
    if not rule.trackable:
        raise HTTPException(status_code=422, detail="This goal can't be tracked, so there is nothing to test.")
    daily, baseline, low = _past_data(body.user_id, body.days)
    return rules.preview(rule, daily, baseline, low)


@router.post("/debrief")
def write_debrief(facts: DebriefFacts):
    return debrief.debrief_for(facts)
