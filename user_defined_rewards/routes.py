"""HTTP endpoints for friend-defined rewards. Mount with: app.include_router(user_defined_rewards.routes.router)

    GET    /user-rewards?pact_id=...          a pact's rewards and forfeits
    POST   /user-rewards                      {"pact_id", "kind", "text", "applies_to"}
    POST   /user-rewards/{reward_id}/accept   opt in to a forfeit
    DELETE /user-rewards/{reward_id}          only the person who added it

Who is signed in: the X-User-Id header for now. When login_consent has a real login,
override current_user in the main app with app.dependency_overrides.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from user_defined_rewards import service

router = APIRouter(prefix="/user-rewards", tags=["user rewards"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> str:
    if not x_user_id:
        raise HTTPException(status_code=401, detail="Pick who you are first.")
    return x_user_id


class NewReward(BaseModel):
    pact_id: str
    kind: str  # reward | forfeit
    text: str
    applies_to: str


@router.get("")
def list_rewards(pact_id: str):
    return service.list_rewards(pact_id)


@router.post("")
def add_reward(body: NewReward, user_id: str = Depends(current_user)):
    try:
        return service.add_reward(body.pact_id, user_id, body.kind, body.text, body.applies_to)
    except service.RewardError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/{reward_id}/accept")
def accept(reward_id: int, user_id: str = Depends(current_user)):
    try:
        return service.accept(reward_id, user_id)
    except service.RewardError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/{reward_id}")
def remove(reward_id: int, user_id: str = Depends(current_user)):
    try:
        service.remove(reward_id, user_id)
    except service.RewardError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"removed": reward_id}
