from dataclasses import dataclass
from inspect import Signature

from abstractions.dependency import resolve_dependency
from dependencies.abstraction import IDependency
from factories.dto import DTOFactory


@dataclass(frozen=True)
class DTODependency(IDependency):
    """A FastAPI provider and a lazy class binding for non-HTTP consumers."""

    # Make the zero-argument provider explicit for FastAPI's descriptor inspection.
    __signature__ = Signature()
    operation: str | type | None

    @IDependency.step(__name__, "dto.resolve")
    def resolve(self, factory):
        return factory.get_class(self.operation)

    def __call__(self):
        return resolve_dependency(self, DTOFactory)

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return self()
