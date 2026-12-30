from types import MappingProxyType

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
