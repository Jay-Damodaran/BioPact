"""Scoring endpoints for the app. Mount with app.include_router(scoring_engine.routes.router).

    GET /replay/goals                 the preset goals that can be replayed
    GET /replay?goal=steps&days=6     season replay: real days ranked under every mode

Signed-in users only: `current_user` reads X-User-Id until main.py overrides it with
the login dependency, as for the other modules. Read-only.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException

from DB.engine import get_engine
from scoring_engine import replay

router = APIRouter(tags=["scoring"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Please log in first.")


@router.get("/replay/goals")
def replay_goals(_user: int = Depends(current_user)) -> dict[str, str]:
    return {key: rule["title"] for key, rule in replay.PRESETS.items()}


@router.get("/replay")
def season_replay(goal: str = "steps", days: int = replay.DEFAULT_DAYS, with_demo: bool = False,
                  _user: int = Depends(current_user)) -> dict:
    try:
        return replay.season_replay(get_engine(), goal, days, include_demo=with_demo)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
