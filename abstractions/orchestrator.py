"""Provide common behavior for the orchestrator layer.

Import OrchestratorLayer, Service from abstractions.orchestrator.

Class:
    OrchestratorLayer: Provide common behavior for the orchestrator layer.

Method:
    None.

Var:
    Service (TypeVar): Service.

Example:
    >>> from abstractions.orchestrator import OrchestratorLayer
    >>> from inspect import signature
    >>> 'service' in signature(OrchestratorLayer).parameters
    True
"""

from typing import Generic, TypeVar

from abstractions.abstraction import ILayer

Service = TypeVar("Service")


class OrchestratorLayer(ILayer, Generic[Service]):
    """Provide common behavior for the orchestrator layer.

    Attributes:
        service (Service): Service responsible for the underlying business operation.

    Methods:
        None.

    Example:
        >>> from abstractions.orchestrator import OrchestratorLayer
        >>> from inspect import signature
        >>> 'service' in signature(OrchestratorLayer).parameters
        True
    """

    def __init__(self, service: Service):
        """Initialize OrchestratorLayer with service.

        Args:
            service (Service): Service responsible for the underlying business operation.

        Returns:
            None.

        Raises:
            None.
        """
        self.service = service
