from typing import ClassVar

from constants.exception import ExceptionKey, ExceptionMessage
from constants.http import HTTPStatus
from exceptions.app.abstraction import IAppException


class IWarehouseException(IAppException):
    """A warehouse failure with a fixed response. The detail is for logs, tests and the run journal.

    A response carries only the key and the message, never the detail.
    """

    KEY: ClassVar[str] = ExceptionKey.INTERNAL_SERVER_ERROR
    MESSAGE: ClassVar[str] = ExceptionMessage.INTERNAL_SERVER_ERROR
    STATUS: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR

    def __init__(self, detail: str = "") -> None:
        super().__init__(self.MESSAGE, key=self.KEY, code=self.KEY, status_code=self.STATUS)
        self.detail = detail

    def __str__(self) -> str:
        return f"{self.message}: {self.detail}" if self.detail else self.message

    @property
    def entity(self) -> str:
        return type(self).__name__
