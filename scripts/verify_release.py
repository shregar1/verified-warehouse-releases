"""Deployment checks of the release: its configuration, a preflight boot, the running listener and a
staging smoke test."""

import argparse
import asyncio
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values, load_dotenv

from application import create_app
from configurations.runtime import Settings
from constants.api.definition import APIDefinition
from production import (
    production_app,  # noqa: F401 - the service unit starts this module's production_app
    production_settings,
)
from scripts.release_identity import installed_digest


async def preflight(settings: Settings) -> None:
    from scripts.check_quotas import verify_quotas

    app = create_app(settings)
    if app.openapi_url is not None:
        raise RuntimeError("The release exposes the API schema")
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://release"
        ) as client:
            expect(await client.get("/ready"), 200)
            expect(await client.get("/health"), 200)
            expect(await client.get("/metrics", headers=bearer(settings.metrics_token)), 200)
        # A shared quota store is optional. One that is configured has to work.
        if settings.rate_limit_url:
            await verify_quotas(settings)


def expect(response: httpx.Response, status: int) -> None:
    if response.status_code != status:
        raise RuntimeError(
            f"Expected {status}, received {response.status_code}, transaction {response.headers.get('x-transaction-urn', 'unknown')}"
        )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def ingress_url() -> str:
    url = os.getenv("WAREHOUSE_INGRESS_URL", "")
    target = urlsplit(url)
    if (
        not target.hostname
        or target.username is not None
        or target.password is not None
        or any(char.isspace() for char in url)
        or "\\" in url
        or target.query
        or target.fragment
        or (
            target.scheme != "https"
            and not (target.scheme == "http" and target.hostname in {"localhost", "127.0.0.1", "::1"})
        )
    ):
        raise RuntimeError("Use a trusted HTTPS WAREHOUSE_INGRESS_URL or loopback")
    return url.rstrip("/")


def staging_url() -> str:
    if os.getenv("WAREHOUSE_STAGE") != "staging":
        raise RuntimeError("Smoke tests require a staging deployment")
    url = ingress_url()
    if os.getenv("STAGING_BASE_URL", url).rstrip("/") != url:
        raise RuntimeError("Staging URL does not match the configured ingress")
    return url


async def verify_identity(client: httpx.AsyncClient, settings: Settings) -> None:
    digest = installed_digest()
    if not digest:
        raise RuntimeError("A managed installation is required to verify running code")
    response = await client.get(
        "/ready", headers={**bearer(settings.metrics_token), "Cache-Control": "no-cache"}
    )
    expect(response, 200)
    if (
        response.headers.get("x-warehouse-stage") != os.environ["WAREHOUSE_STAGE"]
        or response.headers.get("x-warehouse-release") != digest
    ):
        raise RuntimeError("Running stage or bundle digest does not match the selected release")


async def running(settings: Settings) -> None:
    """Verify the actual listener and the single-host ingress after a restart."""
    targets = ("http://127.0.0.1:8000", ingress_url())
    deadline = time.monotonic() + 60
    while True:
        try:
            for url in targets:
                async with httpx.AsyncClient(
                    base_url=url, timeout=4, trust_env=False, follow_redirects=False
                ) as client:
                    await verify_identity(client, settings)
            return
        except (httpx.HTTPError, RuntimeError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError("Running release failed loopback or ingress verification") from exc
            await asyncio.sleep(1)


async def staging(settings: Settings) -> None:
    """Smoke test the staging ingress: it runs this release, and reads need a signed-in caller."""
    url = staging_url()
    async with httpx.AsyncClient(base_url=url, timeout=60, trust_env=False, follow_redirects=False) as client:
        await verify_identity(client, settings)
        expect(await client.get("/health"), 200)
        expect(await client.get(APIDefinition.RELEASE_FETCH.url), 401)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["config", "preflight", "running", "smoke"])
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--stage", choices=["staging", "production"])
    parser.add_argument("--staging-file", type=Path)
    args = parser.parse_args()
    if args.env_file:
        if not args.env_file.is_file():
            parser.error("Environment file missing")
        runtime = dotenv_values(args.env_file, interpolate=False)
        if args.stage and runtime.get("WAREHOUSE_STAGE") != args.stage:
            parser.error("Deployment stage does not match configured host file")
        if not runtime.get("WAREHOUSE_INGRESS_URL"):
            parser.error("Missing WAREHOUSE_INGRESS_URL")
        load_dotenv(args.env_file, override=True, interpolate=False)
    if args.stage and os.getenv("WAREHOUSE_STAGE") != args.stage:
        parser.error("Deployment stage does not match configured host")
    if args.staging_file:
        if args.action != "smoke":
            parser.error("A staging file is for the smoke check only")
        if not args.staging_file.is_file():
            parser.error("Staging file missing")
        values = dotenv_values(args.staging_file, interpolate=False)
        if "STAGING_BASE_URL" in values:
            os.environ["STAGING_BASE_URL"] = values["STAGING_BASE_URL"] or ""
    settings = production_settings()
    ingress_url()
    if not installed_digest():
        parser.error("Use the installed release to verify deployment")
    if args.action == "preflight":
        await preflight(settings)
    elif args.action == "running":
        await running(settings)
    elif args.action == "smoke":
        await staging(settings)
    print(f"{args.action} passed")


if __name__ == "__main__":
    asyncio.run(main())
