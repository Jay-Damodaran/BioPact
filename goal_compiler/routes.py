"""HTTP endpoints for the goal compiler. Thin: the logic lives in service.py and debrief.py.

Mount in the main app with:  app.include_router(goal_compiler.routes.router)

    GET  /goals/metrics             the metrics a goal can use (ids, labels, units, shareable flag)
    GET  /goals/ranking-modes       how first place can be decided (the pact creator's options)
    POST /goals/compile             {"goal_text": "...", "research": false} -> CompileResult
    GET  /goals?approved_only=true  saved rules
    GET  /goals/{rule_id}           one saved rule
    POST /goals/{rule_id}/approve
    POST /goals/{rule_id}/reject    {"reason": "..."}
    POST /goals/{rule_id}/preview   {"days": 14, "mode": null} -> scoring_engine.preview (signed-in user's own data)
                                    plus "eligibility_problems": messages from check_eligibility ([] = fine)
    POST /goals/debrief             DebriefFacts -> {"debrief": DebriefText, "source": "ai" | "template"}

Who is signed in: the X-User-Id header (our User.id) for now. When login_consent has a real
login, override current_user in the main app with app.dependency_overrides.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from goal_compiler import debrief, service, store
from goal_compiler.agent.llm import AgentUnavailable
from goal_compiler.catalogue import default_catalogue
from goal_compiler.schema import RANKING_MODES, DebriefFacts, RankingMode
from scoring_engine import interface as scoring
from scoring_engine.rule_adapter import RuleError

router = APIRouter(prefix="/goals", tags=["goals"])


class CompileRequest(BaseModel):
    goal_text: str
    research: bool = False


class RejectRequest(BaseModel):
    reason: str = ""


class PreviewRequest(BaseModel):
    days: int = Field(default=14, ge=3, le=60)
    mode: Optional[RankingMode] = None  # None = completion


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Pick who you are first.")


@router.get("/metrics")
def metrics() -> List[dict]:
    return [m.model_dump(include={"id", "label", "unit", "category", "direction", "shareable", "description"})
            for m in default_catalogue().metrics]


@router.get("/ranking-modes")
def ranking_modes() -> List[dict]:
    return [{"id": mode, "label": label, "description": text} for mode, (label, text) in RANKING_MODES.items()]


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


@router.post("/{rule_id}/preview")
def preview_goal(rule_id: int, body: PreviewRequest, user_id: int = Depends(current_user)):
    """'Test this rule on my past data', scored by the scoring engine exactly as a pact would be.
    Only the signed-in user's own data. eligibility_problems says up front if the goal won't
    work for this person (for example no normal yet for a "% of normal" goal)."""
    row = store.get_row(rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such goal.")
    if not row.measurable:
        raise HTTPException(status_code=422, detail="This goal can't be tracked, so there is nothing to test.")
    try:
        engine = store.get_engine()
        result = scoring.preview(row.rule_json, user_id, body.days, body.mode, engine=engine)
        result["eligibility_problems"] = scoring.check_eligibility(row.rule_json, user_id, engine=engine)
        return result
    except (RuleError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/debrief")
def write_debrief(facts: DebriefFacts):
    return debrief.debrief_for(facts)
