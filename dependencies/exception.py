"""Resolve exception providers for dependency injection.

Import ExceptionDependency from dependencies.exception. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    ExceptionDependency: Resolve exception providers for dependency injection.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.exception import ExceptionDependency
    >>> from inspect import signature
    >>> 'error_type' in signature(ExceptionDependency.create).parameters
    True
"""

from dependencies.abstraction import IDependency
from exceptions.app import ApplicationError
from exceptions.http import ControllerError
from factories.exception import Error, ExceptionFactory


class ExceptionDependency(IDependency):
    """Resolve exception providers for dependency injection.

    Attributes:
        None.

    Methods:
        create(error_type, *args, **kwargs) (Error): Construct a fresh exception through the registered exception factory.
        resolve(error) (ControllerError): Resolve the requested exception binding.

    Example:
        >>> from dependencies.exception import ExceptionDependency
        >>> from inspect import signature
        >>> 'error_type' in signature(ExceptionDependency.create).parameters
        True
    """

    @staticmethod
    @IDependency.step(__name__, "exception.resolve")
    def create(error_type: type[Error], *args, **kwargs) -> Error:
        """Construct a fresh exception through the registered exception factory.

        Args:
            error_type (type[Error]): Error type.
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Error: Create result for ExceptionDependency.

        Raises:
            None.
        """
        return ExceptionFactory.get_instance(error_type, *args, **kwargs)

    @classmethod
    def resolve(cls, error: ApplicationError) -> ControllerError:
        """Resolve the requested exception binding.

        Args:
            error (ApplicationError): Failure to report or translate.

        Returns:
            ControllerError: Value selected by the dependency provider.

        Raises:
            None.
        """
        return cls.create(ControllerError, error)
