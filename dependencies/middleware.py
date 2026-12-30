from dataclasses import dataclass

from dependencies.abstraction import IDependency
from factories.middleware import MiddlewareFactory


@dataclass(frozen=True)
class MiddlewareDependency(IDependency):
    key: str

    @IDependency.step(__name__, "middleware.resolve")
    def resolve(self):
        return MiddlewareFactory.get_class(self.key)
