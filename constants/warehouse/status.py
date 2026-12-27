from typing import Final

from constants.abstraction import IConstant


class RunStatus(IConstant):
    # A run is RUNNING and then ends in exactly one of the others.
    RUNNING: Final[str] = "RUNNING"
    PUBLISHED: Final[str] = "PUBLISHED"
    UNCHANGED: Final[str] = "UNCHANGED"
    SUCCEEDED: Final[str] = "SUCCEEDED"
    FAILED: Final[str] = "FAILED"

    @property
    def entity(self) -> str:
        return "RunStatus"


class RunKind(IConstant):
    RELEASE: Final[str] = "RELEASE"
    PRUNE: Final[str] = "PRUNE"
    BACKUP: Final[str] = "BACKUP"
    INTEGRITY: Final[str] = "INTEGRITY"

    @property
    def entity(self) -> str:
        return "RunKind"


# The kinds that maintenance can be asked for.
MAINTENANCE_KINDS: Final[tuple[str, ...]] = (RunKind.PRUNE, RunKind.BACKUP, RunKind.INTEGRITY)


class RunAction(IConstant):
    # What a release run did for one product.
    PLANNED: Final[str] = "PLANNED"
    BUILT: Final[str] = "BUILT"
    REUSED: Final[str] = "REUSED"

    @property
    def entity(self) -> str:
        return "RunAction"


class SourceKind(IConstant):
    FIXTURE: Final[str] = "FIXTURE"
    TPCH: Final[str] = "TPCH"

    @property
    def entity(self) -> str:
        return "SourceKind"


class FailureCode(IConstant):
    # Why a run failed.
    CONTRACT_FAILED: Final[str] = "CONTRACT_FAILED"
    BUILD_FAILED: Final[str] = "BUILD_FAILED"
    RESOURCE_EXHAUSTED: Final[str] = "RESOURCE_EXHAUSTED"
    BUILD_TIMEOUT: Final[str] = "BUILD_TIMEOUT"
    RUN_TIMEOUT: Final[str] = "RUN_TIMEOUT"
    STALE_BASE: Final[str] = "STALE_BASE"
    FENCED: Final[str] = "FENCED"
    PUBLICATION_REFUSED: Final[str] = "PUBLICATION_REFUSED"
    PRUNE_FAILED: Final[str] = "PRUNE_FAILED"
    BACKUP_FAILED: Final[str] = "BACKUP_FAILED"
    INTEGRITY_FAILED: Final[str] = "INTEGRITY_FAILED"
    SHUTDOWN: Final[str] = "SHUTDOWN"
    INTERRUPTED: Final[str] = "INTERRUPTED"
    INTERNAL: Final[str] = "INTERNAL"

    @property
    def entity(self) -> str:
        return "FailureCode"


class GateState(IConstant):
    # Whether the coordinator serves. It starts, becomes ACTIVE, and ends fenced or stopping.
    STARTING: Final[str] = "STARTING"
    ACTIVE: Final[str] = "ACTIVE"
    FENCED: Final[str] = "FENCED"
    STOPPING: Final[str] = "STOPPING"

    @property
    def entity(self) -> str:
        return "GateState"


class ExitStatus(IConstant):
    # The process exit status. The service unit restarts after every failure but CONFIGURATION.
    CLEAN: Final[int] = 0
    ENGINE_FAILED: Final[int] = 70
    DATABASE_NOT_OWNED: Final[int] = 75
    CONFIGURATION: Final[int] = 78

    @property
    def entity(self) -> str:
        return "ExitStatus"
