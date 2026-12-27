from typing import Final

from constants.abstraction import IConstant
from constants.api.path import APIPath
from constants.http import HTTPMethod
from dtos.middleware.rate_limit import RateLimitDTO, RateLimitRuleDTO


class RateLimit(IConstant):
    GLOBAL: Final[RateLimitDTO] = RateLimitDTO(requests=100, window_seconds=60)
    # Callers remembered in this process when Redis is not used.
    MAX_BUCKETS: Final[int] = 8192
    REDIS_TIMEOUT_SECONDS: Final[float] = 0.15
    MESSAGE: Final[str] = "Too many requests. Try again later."

    # Extra limits for single APIs, on top of the global one. Every rule that matches applies.
    # RateLimitRuleDTO(
    #     name="login",
    #     methods=("POST",),
    #     paths=("/api/v1/auth/*",),
    #     limit=RateLimitDTO(requests=5, window_seconds=60),
    # ),
    RULES: Final[tuple[RateLimitRuleDTO, ...]] = (
        # A release run is heavy work, and maintenance heavier.
        RateLimitRuleDTO(
            name="run_create",
            methods=(HTTPMethod.POST,),
            paths=(APIPath.RUN_CREATE.url,),
            limit=RateLimitDTO(requests=6, window_seconds=60),
        ),
        RateLimitRuleDTO(
            name="maintenance_create",
            methods=(HTTPMethod.POST,),
            paths=(APIPath.ADMIN_MAINTENANCE_CREATE.url,),
            limit=RateLimitDTO(requests=2, window_seconds=60),
        ),
    )

    @property
    def entity(self) -> str:
        return "RateLimit"
