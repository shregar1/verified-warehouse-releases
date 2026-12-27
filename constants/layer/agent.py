from typing import Final

from constants.layer.abstraction import ILayerConstant


class Agent(ILayerConstant):
    DOCUMENT_READER: Final[str] = "DOCUMENT_READER"
    # The warehouse agents. One builder for each squad.
    SHARED_MODELS_BUILDER: Final[str] = "SHARED_MODELS_BUILDER"
    SALES_BUILDER: Final[str] = "SALES_BUILDER"
    FULFILLMENT_BUILDER: Final[str] = "FULFILLMENT_BUILDER"
    REPORTING_BUILDER: Final[str] = "REPORTING_BUILDER"
    CONTRACT_VERIFIER: Final[str] = "CONTRACT_VERIFIER"
    RELEASE_COORDINATOR: Final[str] = "RELEASE_COORDINATOR"
    JANITOR: Final[str] = "JANITOR"
    ANALYST: Final[str] = "ANALYST"

    @property
    def entity(self) -> str:
        return type(self).__name__


# These run only inside the coordinator. No key can be made for them, and no API lets them in.
IN_PROCESS_AGENTS: Final[frozenset[str]] = frozenset(
    {Agent.CONTRACT_VERIFIER, Agent.RELEASE_COORDINATOR, Agent.JANITOR}
)
