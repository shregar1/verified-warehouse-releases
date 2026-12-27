from configurations.auth.agent import AgentConfiguration
from dtos.configuration.auth.agent import AgentConfigurationDTO


class SimulationAgentConfiguration(AgentConfiguration):
    """No agent may call. Nothing is read from MongoDB or the config files of a deployment."""

    def load(self) -> AgentConfigurationDTO:
        return self.validate({})
