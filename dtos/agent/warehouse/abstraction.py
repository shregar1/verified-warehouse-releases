from pydantic import ConfigDict

from dtos.agent.abstraction import IAgentDTO


class IWarehouseAgentDTO(IAgentDTO):
    # A task or its result does not change once made.
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)
