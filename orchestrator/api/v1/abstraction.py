from abstractions.orchestrator import Service
from orchestrator.api.abstraction import IAPIOrchestrator


class IV1Orchestrator(IAPIOrchestrator[Service]):
    """Shared interface for orchestrator/api/v1."""
