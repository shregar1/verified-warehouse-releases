from types import MappingProxyType

from starlette.middleware import Middleware

from dependencies.middleware import MiddlewareDependency
from dependencies.services import accounts, credentials, security
from factories.abstraction import IFactory
from middlewares.access import Access
from middlewares.request.context import RequestContextMiddleware


class MiddlewareFactory(IFactory):
    registry = MappingProxyType({"access": Access, "request_context": RequestContextMiddleware})

    @classmethod
    @IFactory.step(__name__, "middleware.get_class")
    def get_class(cls, key):
        # Starlette constructs the middleware with the next ASGI app.
        return cls.registry[key]

    @classmethod
    @IFactory.step(__name__, "middleware.build_stack")
    def build_stack(cls, *, services, signer, tokens, clock, routes, policy) -> list[Middleware]:
        # FastAPI accepts descriptors in inbound order, outermost first.
        return [
            Middleware(MiddlewareDependency("request_context").resolve(cls), signer=signer),
            Middleware(
                MiddlewareDependency("access").resolve(cls),
                credentials=credentials.resolve(services),
                security=security.resolve(services),
                accounts=accounts.resolve(services),
                tokens=tokens,
                clock=clock,
                routes=routes,
                policy=policy,
            ),
        ]
