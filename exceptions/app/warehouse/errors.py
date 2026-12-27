from constants.exception import ExceptionKey, ExceptionMessage
from constants.http import HTTPStatus
from exceptions.app.warehouse.abstraction import IWarehouseException

# Where the key is also a FailureCode, a run that fails with the exception records it.


class ContractError(IWarehouseException):
    KEY = ExceptionKey.CONTRACT_FAILED
    MESSAGE = ExceptionMessage.CONTRACT_FAILED


class PublicationError(IWarehouseException):
    KEY = ExceptionKey.PUBLICATION_REFUSED
    MESSAGE = ExceptionMessage.PUBLICATION_REFUSED
    STATUS = HTTPStatus.CONFLICT


class StaleReleaseError(PublicationError):
    KEY = ExceptionKey.STALE_BASE
    MESSAGE = ExceptionMessage.STALE_BASE


class PlanError(IWarehouseException):
    KEY = ExceptionKey.BUILD_FAILED
    MESSAGE = ExceptionMessage.BUILD_FAILED


class FencedError(IWarehouseException):
    KEY = ExceptionKey.FENCED
    MESSAGE = ExceptionMessage.FENCED
    STATUS = HTTPStatus.SERVICE_UNAVAILABLE


class SquadForbiddenError(IWarehouseException):
    KEY = ExceptionKey.SQUAD_FORBIDDEN
    MESSAGE = ExceptionMessage.SQUAD_FORBIDDEN
    STATUS = HTTPStatus.FORBIDDEN


class ForceForbiddenError(IWarehouseException):
    KEY = ExceptionKey.FORCE_FORBIDDEN
    MESSAGE = ExceptionMessage.FORCE_FORBIDDEN
    STATUS = HTTPStatus.FORBIDDEN


class ProductNotFoundError(IWarehouseException):
    KEY = ExceptionKey.PRODUCT_NOT_FOUND
    MESSAGE = ExceptionMessage.PRODUCT_NOT_FOUND
    STATUS = HTTPStatus.NOT_FOUND


class ReleaseNotFoundError(IWarehouseException):
    KEY = ExceptionKey.RELEASE_NOT_RETAINED
    MESSAGE = ExceptionMessage.RELEASE_NOT_RETAINED
    STATUS = HTTPStatus.NOT_FOUND


class RunNotFoundError(IWarehouseException):
    KEY = ExceptionKey.RUN_NOT_FOUND
    MESSAGE = ExceptionMessage.RUN_NOT_FOUND
    STATUS = HTTPStatus.NOT_FOUND


class RunConflictError(IWarehouseException):
    KEY = ExceptionKey.RUN_IN_PROGRESS
    MESSAGE = ExceptionMessage.RUN_IN_PROGRESS
    STATUS = HTTPStatus.CONFLICT


class IdempotencyMismatchError(RunConflictError):
    KEY = ExceptionKey.IDEMPOTENCY_MISMATCH
    MESSAGE = ExceptionMessage.IDEMPOTENCY_MISMATCH


class NoReleaseError(IWarehouseException):
    KEY = ExceptionKey.NO_RELEASE
    MESSAGE = ExceptionMessage.NO_RELEASE
    STATUS = HTTPStatus.SERVICE_UNAVAILABLE


class WarehouseBusyError(IWarehouseException):
    KEY = ExceptionKey.WAREHOUSE_BUSY
    MESSAGE = ExceptionMessage.WAREHOUSE_BUSY
    STATUS = HTTPStatus.SERVICE_UNAVAILABLE


class WarehouseUnavailableError(IWarehouseException):
    KEY = ExceptionKey.WAREHOUSE_UNAVAILABLE
    MESSAGE = ExceptionMessage.WAREHOUSE_UNAVAILABLE
    STATUS = HTTPStatus.SERVICE_UNAVAILABLE


class StartupError(IWarehouseException):
    """A start that is refused. The process exits with exit_status, one of ExitStatus."""

    KEY = ExceptionKey.STARTUP_FAILED
    MESSAGE = ExceptionMessage.STARTUP_FAILED
    STATUS = HTTPStatus.SERVICE_UNAVAILABLE

    def __init__(self, exit_status: int, detail: str = "") -> None:
        super().__init__(detail)
        self.exit_status = exit_status
