from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from constants.abstraction import IConstant
from constants.layer.agent import Agent


class Squad(IConstant):
    # The squads that own data products. A product is built and refreshed by its own squad.
    SHARED_MODELS: Final[str] = "SHARED_MODELS"
    SALES: Final[str] = "SALES"
    FULFILLMENT: Final[str] = "FULFILLMENT"
    REPORTING: Final[str] = "REPORTING"

    @property
    def entity(self) -> str:
        return "Squad"


# The squad as the build events print it.
SQUAD_LABEL: Final[Mapping[str, str]] = MappingProxyType(
    {
        Squad.SHARED_MODELS: "Shared models",
        Squad.SALES: "Sales",
        Squad.FULFILLMENT: "Fulfillment",
        Squad.REPORTING: "Reporting",
    }
)

# The one agent that builds the products of each squad.
SQUAD_BUILDER: Final[Mapping[str, str]] = MappingProxyType(
    {
        Squad.SHARED_MODELS: Agent.SHARED_MODELS_BUILDER,
        Squad.SALES: Agent.SALES_BUILDER,
        Squad.FULFILLMENT: Agent.FULFILLMENT_BUILDER,
        Squad.REPORTING: Agent.REPORTING_BUILDER,
    }
)
