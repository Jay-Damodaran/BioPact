"""BioPact server: the API plus the web app in app/.

Run:  .venv/bin/uvicorn main:app --reload      then open http://127.0.0.1:8000

Owner: not decided yet (DECISIONS.md, "Open"). Reyan wrote this to serve app/ and
mount every module's router. Modules not merged yet are skipped, so each branch runs.
"""
import asyncio
import importlib
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

import configs
from login_consent import routes as login_routes
from login_consent.db import engine, local_today, session_scope
from login_consent.routes import current_user
from messaging import routes as messaging_routes
from pact_services import lifecycle
from pact_services import routes as pact_routes

LIFECYCLE_EVERY_S = 600  # start and end pacts on schedule

# Other people's routers, mounted when their code is present. (module, seed function)
OPTIONAL_ROUTERS = [
    ("goal_compiler.routes", "goal_compiler.service", "seed_saved_rules"),
    ("coupon_catalog.routes", "coupon_catalog.service", "seed_offers"),
    ("user_defined_rewards.routes", None, None),
]


def _user_id_as_str(me: int = Depends(current_user)) -> str:
    """Bilal's routers identify users with a string ID (X-User-Id until login existed)."""
    return str(me)


def _advance_pacts() -> None:
    with session_scope() as session:
        lifecycle.advance(session, local_today())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine()  # create tables
    for _, seed_module, seed_fn in OPTIONAL_ROUTERS:
        if seed_module:
            try:
                getattr(importlib.import_module(seed_module), seed_fn)()
            except ImportError:
                pass

    async def tick():
        while True:
            await asyncio.to_thread(_advance_pacts)
            await asyncio.sleep(LIFECYCLE_EVERY_S)

    task = asyncio.create_task(tick())
    yield
    task.cancel()


app = FastAPI(title="BioPact", lifespan=lifespan)
app.include_router(login_routes.router)
app.include_router(pact_routes.router)
app.include_router(messaging_routes.router)

for router_module, _, _ in OPTIONAL_ROUTERS:
    try:
        module = importlib.import_module(router_module)
    except ImportError:
        continue
    app.include_router(module.router)
    if hasattr(module, "current_user"):
        app.dependency_overrides[module.current_user] = _user_id_as_str

# Last, so API routes win. html=True serves index.html at "/".
app.mount("/", StaticFiles(directory=configs.APP_DIR, html=True), name="app")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=configs.HOST, port=configs.PORT, reload=True)
