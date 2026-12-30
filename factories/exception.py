"""Construct a new application or transport error without retaining its traceback.

Import ExceptionFactory, Error from factories.exception. Resolve registered implementations through the corresponding dependency.

Class:
    ExceptionFactory: Construct a new application or transport error without retaining its traceback.

Method:
    None.

Var:
    Error (TypeVar): Error.

Example:
    >>> from factories.exception import ExceptionFactory
    >>> from inspect import signature
    >>> 'error_type' in signature(ExceptionFactory.get_instance).parameters
    True
"""

from typing import TypeVar

from starlette.exceptions import HTTPException

from exceptions.app import ApplicationError
from factories.abstraction import IFactory

Error = TypeVar("Error", bound=ApplicationError | HTTPException)


class ExceptionFactory(IFactory):
    """Construct a new application or transport error without retaining its traceback.

    Attributes:
        None.

    Methods:
        get_instance(error_type, *args, **kwargs) (Error): Construct the registered implementation with the resolved dependencies.

    Example:
        >>> from factories.exception import ExceptionFactory
        >>> from inspect import signature
        >>> 'error_type' in signature(ExceptionFactory.get_instance).parameters
        True
    """

    @staticmethod
    @IFactory.step(__name__, "exception.get_instance")
    def get_instance(error_type: type[Error], *args, **kwargs) -> Error:
        """Construct the registered implementation with the resolved dependencies.

        Args:
            error_type (type[Error]): Error type.
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Error: New instance of the registered implementation.

        Raises:
            TypeError: Expected an application or HTTP exception class.
        """
        if not isinstance(error_type, type) or not issubclass(
            error_type, (ApplicationError, HTTPException)
        ):
            raise TypeError("Expected an application or HTTP exception class")
        return error_type(*args, **kwargs)
