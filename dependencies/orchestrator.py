"""Resolve orchestrator providers for dependency injection.

Import OrchestratorDependency from dependencies.orchestrator. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    OrchestratorDependency: Resolve orchestrator providers for dependency injection.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.orchestrator import OrchestratorDependency
    >>> OrchestratorDependency.__name__
    'OrchestratorDependency'
"""

from dataclasses import dataclass
from inspect import Parameter, Signature

from fastapi import Depends

from dependencies.abstraction import IDependency
from factories.orchestrator import OrchestratorFactory


@dataclass(frozen=True)
class OrchestratorDependency(IDependency):
    """Resolve orchestrator providers for dependency injection.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from dependencies.orchestrator import OrchestratorDependency
        >>> OrchestratorDependency.__name__
        'OrchestratorDependency'
    """
    key: str

    @property
    def __signature__(self):
        """Expose the parameters FastAPI should resolve for this provider.

        Args:
            None.

        Returns:
            Signature: Parameters exposed to the dependency resolver.

        Raises:
            ValueError: No services declared for self.key.
        """
        _, *dependencies = OrchestratorFactory.registry[self.key]
        if not dependencies:
            raise ValueError(f"No services declared for {self.key}")
        # Expose every provider to FastAPI for request caching and overrides.
        params = [
            Parameter(f"service_{i}", Parameter.KEYWORD_ONLY, default=Depends(dependency))
            for i, dependency in enumerate(dependencies)
        ]

        return Signature(params)

    def __call__(self, **services):
        """Invoke OrchestratorDependency with the supplied arguments.

        Args:
            services (dict): Services.

        Returns:
            Any: Value produced by invoking OrchestratorDependency.

        Raises:
            None.
        """
        with self.step(__name__, "orchestrator.resolve"):
            return OrchestratorFactory.get_instance(
                self.key, *(services[f"service_{i}"] for i in range(len(services)))
            )
