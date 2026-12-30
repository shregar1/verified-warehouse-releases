from typing import TypeVar

from starlette.exceptions import HTTPException

from exceptions.app import ApplicationError
from factories.abstraction import IFactory

Error = TypeVar("Error", bound=ApplicationError | HTTPException)


class ExceptionFactory(IFactory):
    """Construct a new application or transport error without retaining its traceback."""

    @staticmethod
    @IFactory.step(__name__, "exception.get_instance")
    def get_instance(error_type: type[Error], *args, **kwargs) -> Error:
        if not isinstance(error_type, type) or not issubclass(
            error_type, (ApplicationError, HTTPException)
        ):
            raise TypeError("Expected an application or HTTP exception class")
        return error_type(*args, **kwargs)
