from typing import Dict, Optional

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.agent import router as agent_router
from app.api.v1.analyzer import router as analyzer_router
from app.api.v1.auth import require_auth, router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.jobs import router as jobs_router
from app.core.config import Settings, get_settings


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    active_settings = settings or get_settings()
    application = FastAPI(
        title=active_settings.app_display_name,
        version="0.1.0",
        openapi_url=f"{active_settings.api_prefix}/openapi.json",
    )

    if active_settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(active_settings.cors_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @application.get(f"{active_settings.api_prefix}/health", tags=["health"])
    def health_check() -> Dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth_router, prefix=active_settings.api_prefix)
    protected = [Depends(require_auth)]
    application.include_router(
        jobs_router,
        prefix=active_settings.api_prefix,
        dependencies=protected,
    )
    application.include_router(
        dashboard_router,
        prefix=active_settings.api_prefix,
        dependencies=protected,
    )
    application.include_router(
        analyzer_router,
        prefix=active_settings.api_prefix,
        dependencies=protected,
    )
    application.include_router(
        agent_router,
        prefix=active_settings.api_prefix,
        dependencies=protected,
    )
    return application


app = create_app()
