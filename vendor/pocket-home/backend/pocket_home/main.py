from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import health, hooks, jobs, me, nudge, presence, push


def create_app() -> FastAPI:
    app = FastAPI(title="Pocket Home server")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_list,  # explicit origins only, no wildcard
        allow_methods=["GET", "POST", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(push.router)
    app.include_router(nudge.router)
    app.include_router(presence.router)
    app.include_router(hooks.router)
    app.include_router(jobs.router)
    return app


app = create_app()
