"""Define API decorator behavior for IDecorator.

Import APIDecorator, api from decorators.api.

Class:
    APIDecorator: Define API decorator behavior for IDecorator.

Method:
    None.

Var:
    api (Any): Api.

Example:
    >>> from decorators.api import APIDecorator
    >>> from inspect import signature
    >>> 'definition' in signature(APIDecorator.decorate).parameters
    True
"""

from collections.abc import Callable, Sequence

from fastapi import params

from decorators.abstraction import IDecorator
from dtos.middleware.api import APIDTO


class APIDecorator(IDecorator):
    """Define API decorator behavior for IDecorator.

    Attributes:
        None.

    Methods:
        decorate(definition, *, dependencies=...) (Callable): Attach the API definition and dependencies to the decorated handler.

    Example:
        >>> from decorators.api import APIDecorator
        >>> from inspect import signature
        >>> 'definition' in signature(APIDecorator.decorate).parameters
        True
    """

    def decorate(
        self, definition: APIDTO, *, dependencies: Sequence[params.Depends] = ()
    ) -> Callable:
        """Attach the API definition and dependencies to the decorated handler.

        Args:
            definition (APIDTO): Definition.
            dependencies (Sequence[params.Depends]): Inputs required before this operation can run.

        Returns:
            Callable: Decorator returned to the caller.

        Raises:
            None.
        """
        def decorator(handle: Callable) -> Callable:
            """Attach the API definition and dependencies to the decorated handler.

            Args:
                handle (Callable): Handle.

            Returns:
                Callable: Handle returned to the caller.

            Raises:
                ValueError: Duplicate API declaration.
            """
            if hasattr(handle, "__api__"):
                raise ValueError("Duplicate API declaration")
            handle.__api__ = (definition, tuple(dependencies))
            return handle

        return decorator


api = APIDecorator().decorate
