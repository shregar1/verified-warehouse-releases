"""Define the common interface for orchestrator.api.

Extend IAPIOrchestrator when adding implementations to orchestrator.api.

Class:
    IAPIOrchestrator: Define the shared API orchestrator contract.

Method:
    None.

Var:
    None.

Example:
    >>> from orchestrator.api.abstraction import IAPIOrchestrator
    >>> from inspect import signature
    >>> 'args' in signature(IAPIOrchestrator.execute).parameters
    True
"""

from abc import abstractmethod

from abstractions.orchestrator import Service
from orchestrator.abstraction import IOrchestrator


class IAPIOrchestrator(IOrchestrator[Service]):
    """Define the shared API orchestrator contract.

    Attributes:
        None.

    Methods:
        execute(*args, **kwargs) (None): Run the IAPI operation.

    Example:
        >>> from orchestrator.api.abstraction import IAPIOrchestrator
        >>> from inspect import signature
        >>> 'args' in signature(IAPIOrchestrator.execute).parameters
        True
    """

    @abstractmethod
    def execute(self, *args, **kwargs):
        """Run the IAPI operation.

        Args:
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            None.

        Raises:
            None.
        """
        pass
