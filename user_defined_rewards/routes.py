"""HTTP endpoints for friend-defined rewards. Mount with: app.include_router(user_defined_rewards.routes.router)

    GET    /user-rewards/mine           rewards the signed-in person wrote (to pick one for a new pact)
    POST   /user-rewards                {"text": "Winner picks the restaurant"}
    GET    /user-rewards/{reward_id}    one reward (pact creation checks the choice)
    DELETE /user-rewards/{reward_id}    only its author, and only while no pact uses it

Who is signed in: the X-User-Id header (our User.id) for now. When login_consent has a real
login, override current_user in the main app with app.dependency_overrides.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from user_defined_rewards import service

router = APIRouter(prefix="/user-rewards", tags=["user rewards"])


def current_user(x_user_id: Optional[str] = Header(default=None)) -> int:
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Pick who you are first.")


class NewReward(BaseModel):
    text: str


@router.get("/mine")
def mine(user_id: int = Depends(current_user)):
    return service.my_rewards(user_id)


@router.post("")
def add_reward(body: NewReward, user_id: int = Depends(current_user)):
    try:
        return service.add_reward(user_id, body.text)
    except service.RewardError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/{reward_id}")
def get_reward(reward_id: int):
    try:
        return service.get_reward(reward_id)
    except service.RewardError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{reward_id}")
def remove(reward_id: int, user_id: int = Depends(current_user)):
    try:
        service.remove(reward_id, user_id)
    except service.RewardError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"removed": reward_id}
