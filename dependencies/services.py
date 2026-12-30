from dataclasses import dataclass

from fastapi import Request

from dependencies.abstraction import IDependency
from factories.services import ServiceFactory


@dataclass(frozen=True)
class ServiceDependency(IDependency):
    key: str

    @IDependency.step(__name__, "service.resolve")
    def resolve(self, factory: ServiceFactory):
        return factory.get_instance(self.key)

    def __call__(self, request: Request):
        return self.resolve(request.app.state.services)


accounts = ServiceDependency("accounts")
releases = ServiceDependency("releases")
credentials = ServiceDependency("credentials")
security = ServiceDependency("security")
