from dataclasses import dataclass
from functools import cache

from abstractions.dependency import resolve_dependency
from dependencies.abstraction import IDependency
from factories.utility import UtilityFactory


@dataclass(frozen=True)
class UtilityDependency(IDependency):
    key: str

    @IDependency.step(__name__, "utility.resolve")
    def resolve(self, factory):
        return factory.get_provider(self.key)

    def get(self):
        return resolve_dependency(self, UtilityFactory)

    def __call__(self, *args, **kwargs):
        return self.get()(*args, **kwargs)


@cache
def identity_masker():
    # This provider creates log fields for dependency resolution itself.
    # Tracing its own lookup would recursively start another log record.
    return UtilityFactory.provider("log_identity")
