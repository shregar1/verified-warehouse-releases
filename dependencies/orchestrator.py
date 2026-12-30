from dataclasses import dataclass

from fastapi import Depends

from dependencies.abstraction import IDependency
from factories.orchestrator import OrchestratorFactory


@dataclass(frozen=True)
class OrchestratorDependency(IDependency):
    key: str

    def provider(self):
        # Select the service dependency when registering routes, before FastAPI
        # inspects the signature. The service remains overridable per application.
        _, dependency = OrchestratorFactory.registry[self.key]

        def resolve(service=Depends(dependency)):
            with self.step(__name__, "orchestrator.resolve"):
                return OrchestratorFactory.get_instance(self.key, service)

        return resolve
