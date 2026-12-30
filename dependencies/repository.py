from dataclasses import dataclass
from functools import cached_property

from abstractions.abstraction import ILayer
from abstractions.dependency import in_request, resolve_dependency
from constants.model import Model
from factories.repository import RepositoryFactory


@dataclass(frozen=True)
class RepositoryDependency(ILayer):
    key: Model

    @ILayer.step(__name__, "repository.resolve")
    def resolve(self, factory: RepositoryFactory | None = None, **kwargs):
        return (factory or RepositoryFactory()).get_instance(self.key, **kwargs)


class RepositoryBinding:
    """An application binding with a separate fallback for standalone callers."""

    def __init__(self, key, factory, **kwargs):
        self.dependency = RepositoryDependency(key)
        self.factory = factory
        self.kwargs = kwargs

    @cached_property
    def standalone(self):
        return self.dependency.resolve(self.factory, **self.kwargs)

    def get(self):
        if not in_request():
            return self.standalone
        return resolve_dependency(self.dependency, self.factory, **self.kwargs)
