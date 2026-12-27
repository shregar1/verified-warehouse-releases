"""What a release boots with: the settings a production deployment must give, and the ASGI factory."""

import os
from dataclasses import replace

from fastapi import FastAPI

from application import create_app
from configurations.runtime import Settings
from scripts.release_identity import ReleaseIdentity, installed_digest
from utilities.database.target import postgres_url


def production_settings() -> Settings:
    settings = Settings.from_env()
    if settings.environment != "production" or not settings.metrics_token:
        raise RuntimeError("Release requires WAREHOUSE_ENV=production and METRICS_TOKEN")
    if os.getenv("WAREHOUSE_STAGE") not in {"staging", "production"}:
        raise RuntimeError("Set WAREHOUSE_STAGE to staging or production")
    # PostgreSQL only keeps the access logs, so a release may run without it.
    if not settings.database_url:
        return settings
    return replace(settings, database_url=postgres_url(settings.database_url))


def production_app() -> FastAPI:
    """ASGI factory for serving releases. Recheck deployment policy on every boot."""
    settings = production_settings()
    app = create_app(settings)
    digest = installed_digest()
    if digest:
        app.add_middleware(
            ReleaseIdentity, stage=os.environ["WAREHOUSE_STAGE"], digest=digest, token=settings.metrics_token
        )
    return app
