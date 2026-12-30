from abstractions.orchestrator import OrchestratorLayer, Service


class IOrchestrator(OrchestratorLayer[Service]):
    """Shared interface for orchestrator."""
