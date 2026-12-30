from dataclasses import dataclass

from dependencies.abstraction import IDependency


@dataclass(frozen=True)
class MiddlewareDependency(IDependency):
    key: str

    @IDependency.step(__name__, "middleware.resolve")
    def resolve(self, factory=None):
        if factory is None:
            from factories.middleware import MiddlewareFactory

            factory = MiddlewareFactory
        return factory.get_class(self.key)
