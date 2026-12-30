from abc import abstractmethod

from abstractions.orchestrator import Service
from orchestrator.abstraction import IOrchestrator


class IAPIOrchestrator(IOrchestrator[Service]):
    """Shared interface for orchestrator/api."""

    @abstractmethod
    def execute(self, *args, **kwargs):
        pass
