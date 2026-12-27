from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from redis.asyncio import Redis
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException

from abstractions import ExceptionLayer
from configurations.auth.agent import AgentConfiguration
from configurations.runtime import Settings
from constants.api.definition import APIS
from constants.layer.utility import Utility
from constants.middleware import RateLimit
from constants.middleware.blacklist import BlacklistType
from controllers.api.v1 import CONTROLLERS
from controllers.health.metrics import MonitoringMiddleware
from controllers.health.routes import router as probes
from dependencies.utility import UtilityDependency
from dtos.middleware.rate_limit import RateLimitDTO
from middlewares import (
    AgentAccessMiddleware,
    BlacklistMiddleware,
    CompressionMiddleware,
    ExceptionMiddleware,
    JWTAuthenticationMiddleware,
    PathMiddleware,
    PayloadSizeMiddleware,
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    StaffAccessLogMiddleware,
    TransactionLogMiddleware,
    WebSocketContextMiddleware,
    WebSocketExceptionMiddleware,
    WebSocketMessageMiddleware,
    WebSocketOriginMiddleware,
    WhitelistMiddleware,
)
from repositories.blacklist import BlacklistRepository
from repositories.middleware_log import MiddlewareLogRepository
from services.transaction_log import TransactionLogWriter
from utilities.cache.redis import RedisUtility
from utilities.database.mongo import MongoDatabaseUtility
from utilities.database.postgres import PostgresDatabaseUtility
from utilities.request.client import trusted_proxies
from utilities.request.response import (
    handle_database_error,
    handle_exception,
    handle_http_error,
    handle_validation_error,
)
from utilities.security.blacklist import BlacklistUtility
from utilities.security.jwt import JWTUtility


def create_app(
    settings: Settings | None = None,
    *,
    blacklist_repository: BlacklistRepository | None = None,
    rate_limit: RateLimitDTO = RateLimit.GLOBAL,
    # Which agents may call. Left out, it is the deployment's configuration.
    agent_configuration: AgentConfiguration | None = None,
    # False builds the application without opening a warehouse. Its operations then answer 503.
    open_warehouse: bool = True,
) -> FastAPI:
    settings = settings or Settings.from_env()
    trusted_proxies()  # Reject invalid network settings before accepting requests.
    production = settings.environment == "production"
    jwt = JWTUtility(
        secret=settings.jwt_secret,
        refresh_secret=settings.refresh_secret,
        previous_secret=settings.previous_secret,
        previous_refresh_secret=settings.previous_refresh_secret,
    )
    blacklist = BlacklistUtility(max_stale_seconds=settings.blacklist_max_stale_seconds)
    cache = RedisUtility(url=settings.redis_url)
    rate_client = (
        Redis.from_url(
            settings.rate_limit_url,
            socket_timeout=RateLimit.REDIS_TIMEOUT_SECONDS,
            socket_connect_timeout=RateLimit.REDIS_TIMEOUT_SECONDS,
        )
        if settings.rate_limit_url
        else None
    )

    db = PostgresDatabaseUtility(url=settings.database_url) if settings.database_url else None
    mongo = (
        MongoDatabaseUtility(url=settings.mongo_url)
        if settings.mongo_url and blacklist_repository is None
        else None
    )
    if mongo is not None:
        blacklist_repository = BlacklistRepository(mongo_database=mongo)

    logs = MiddlewareLogRepository(db, settings.local_directory)
    transactions = TransactionLogWriter(logs)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            stack.push_async_callback(cache.close)
            if rate_client is not None:
                stack.push_async_callback(rate_client.aclose)
            if db is not None:
                stack.push_async_callback(db.disconnect)
            if mongo is not None:
                stack.push_async_callback(mongo.disconnect)
            if blacklist_repository is not None:
                stack.push_async_callback(blacklist.stop)
                await blacklist.start(blacklist_repository)
            await logs.initialize()
            await stack.enter_async_context(transactions.running())
            yield

    app = FastAPI(
        title=settings.title, lifespan=lifespan, openapi_url=None if production else "/openapi.json"
    )
    app.state.blacklist = blacklist
    app.state.last_readiness_check = 0
    app.state.database = db
    app.state.logs = logs
    app.state.jwt = jwt
    app.state.cache = cache
    app.dependency_overrides[UtilityDependency(Utility.REDIS)] = lambda: cache
    app.dependency_overrides[UtilityDependency(Utility.JWT)] = lambda: jwt
    app.dependency_overrides[UtilityDependency(Utility.BLACKLIST)] = lambda: blacklist
    if db is not None:
        app.dependency_overrides[UtilityDependency(Utility.POSTGRES_DATABASE)] = lambda: db
    if mongo is not None:
        app.dependency_overrides[UtilityDependency(Utility.MONGO_DATABASE)] = lambda: mongo

    app.add_exception_handler(ExceptionLayer, handle_exception)
    app.add_exception_handler(DBAPIError, handle_database_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.include_router(probes)
    router = APIRouter()
    for controller in CONTROLLERS:
        controller.register(router)
    app.include_router(router)

    # Read here, so that a configuration that cannot be read stops the boot. Left to the middleware,
    # it is read when Starlette builds the stack on the first call, which is uvicorn's lifespan call:
    # an error there passes for an application without a lifespan, and the server starts anyway, with
    # no block list and no log writer.
    if agent_configuration is None and any(api.agent_access.action for api in APIS):
        agent_configuration = AgentConfiguration.get_instance()

    public = ["/health", "/ready"]
    if not production:
        public.extend(("/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"))
    # Last added runs first. Compression needs the original ASGI response frames.
    app.add_middleware(StaffAccessLogMiddleware, apis=APIS, repository=logs)
    app.add_middleware(CompressionMiddleware)
    app.add_middleware(WhitelistMiddleware)
    app.add_middleware(
        RateLimitMiddleware, limit=rate_limit, client=rate_client, prefix=cache.prefix, use_environment=False
    )
    app.add_middleware(AgentAccessMiddleware, apis=APIS, agent_configuration=agent_configuration)
    app.add_middleware(BlacklistMiddleware, blacklist=blacklist, types=BlacklistType.AFTER_LOGIN)
    app.add_middleware(JWTAuthenticationMiddleware, jwt_utility=jwt, public_paths=public, apis=APIS)
    app.add_middleware(BlacklistMiddleware, blacklist=blacklist, types=BlacklistType.BEFORE_LOGIN)
    app.add_middleware(WebSocketMessageMiddleware)
    app.add_middleware(WebSocketOriginMiddleware)
    app.add_middleware(WebSocketContextMiddleware)
    app.add_middleware(WebSocketExceptionMiddleware)
    app.add_middleware(PayloadSizeMiddleware)
    app.add_middleware(PathMiddleware)
    app.add_middleware(ExceptionMiddleware)
    app.add_middleware(MonitoringMiddleware, token=settings.metrics_token)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(TransactionLogMiddleware, writer=transactions)
    app.add_middleware(RequestContextMiddleware)
    return app
