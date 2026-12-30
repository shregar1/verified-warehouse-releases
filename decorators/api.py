from collections.abc import Callable, Sequence

from fastapi import params

from decorators.abstraction import IDecorator
from dtos.middleware.api import APIDTO


class APIDecorator(IDecorator):
    def decorate(
        self, definition: APIDTO, *, dependencies: Sequence[params.Depends] = ()
    ) -> Callable:
        def decorator(handle: Callable) -> Callable:
            if hasattr(handle, "__api__"):
                raise ValueError("Duplicate API declaration")
            handle.__api__ = (definition, tuple(dependencies))
            return handle

        return decorator


api = APIDecorator().decorate
