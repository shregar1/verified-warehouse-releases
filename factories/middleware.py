"""Select and construct middleware implementations.

Import MiddlewareFactory from factories.middleware. Resolve registered implementations through the corresponding dependency.

Class:
    MiddlewareFactory: Select and construct middleware implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.middleware import MiddlewareFactory
    >>> from inspect import signature
    >>> 'key' in signature(MiddlewareFactory.get_class).parameters
    True
"""

from types import MappingProxyType

from starlette.middleware import Middleware

from dependencies.middleware import MiddlewareDependency
from dependencies.services import accounts, credentials, security
from dependencies.utility import UtilityDependency
from factories.abstraction import IFactory
from middlewares.access import Access
from middlewares.compression import CompressionMiddleware
from middlewares.request.context import RequestContextMiddleware


class MiddlewareFactory(IFactory):
    """Select and construct middleware implementations.

    Attributes:
        registry (MappingProxyType): Mapping from supported keys to their implementations.

    Methods:
        get_class(key) (Any): Look up the implementation type registered for the supplied key.
        build_stack(*, services, signer, tokens, clock, routes, policy, request_slots, read_limit) (list[Middleware]): Install the middleware chain in the intended processing order.

    Example:
        >>> from factories.middleware import MiddlewareFactory
        >>> from inspect import signature
        >>> 'key' in signature(MiddlewareFactory.get_class).parameters
        True
    """
    registry = MappingProxyType({
        "access": Access,
        "compression": CompressionMiddleware,
        "request_context": RequestContextMiddleware,
    })

    @classmethod
    @IFactory.step(__name__, "middleware.get_class")
    def get_class(cls, key):
        # Starlette constructs the middleware with the next ASGI app.
        """Look up the implementation type registered for the supplied key.

        Args:
            key (Any): Lookup key for the requested entry.

        Returns:
            Any: Registered implementation type.

        Raises:
            None.
        """
        return cls.registry[key]

    @classmethod
    @IFactory.step(__name__, "middleware.build_stack")
    def build_stack(
        cls, *, services, signer, tokens, clock, routes, policy, request_slots, read_limit
    ) -> list[Middleware]:
        # FastAPI accepts descriptors in inbound order, outermost first.
        """Install the middleware chain in the intended processing order.

        Args:
            services (Any): Services.
            signer (Any): Signer.
            tokens (Any): Tokens.
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            routes (Any): Operations registered with the application.
            policy (Any): Policy.
            request_slots (RequestBudget): Application-wide HTTP admission budget.
            read_limit (int | None): Optional separate local benchmark reader budget.

        Returns:
            list[Middleware]: Build stack result for MiddlewareFactory.

        Raises:
            None.
        """
        return [
            Middleware(
                MiddlewareDependency("request_context").resolve(cls),
                signer=signer,
                request_slots=request_slots,
            ),
            Middleware(
                MiddlewareDependency("access").resolve(cls),
                credentials=credentials.resolve(services),
                security=security.resolve(services),
                accounts=accounts.resolve(services),
                tokens=tokens,
                clock=clock,
                routes=routes,
                policy=policy,
                read_limit=read_limit,
            ),
            Middleware(
                MiddlewareDependency("compression").resolve(cls),
                compressor=UtilityDependency("payload_compression")(),
            ),
        ]
