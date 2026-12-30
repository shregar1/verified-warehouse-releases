from dataclasses import dataclass
from inspect import Parameter, Signature

from fastapi import Depends

from dependencies.abstraction import IDependency
from factories.orchestrator import OrchestratorFactory


@dataclass(frozen=True)
class OrchestratorDependency(IDependency):
    key: str

    def provider(self):
        _, *dependencies = OrchestratorFactory.registry[self.key]
        if not dependencies:
            raise ValueError(f"No services declared for {self.key}")
        # Expose every provider to FastAPI for request caching and overrides.
        params = [
            Parameter(f"service_{i}", Parameter.KEYWORD_ONLY, default=Depends(dependency))
            for i, dependency in enumerate(dependencies)
        ]

        def resolve(**services):
            with self.step(__name__, "orchestrator.resolve"):
                return OrchestratorFactory.get_instance(self.key, *(services[p.name] for p in params))

        resolve.__signature__ = Signature(params)
        return resolve
