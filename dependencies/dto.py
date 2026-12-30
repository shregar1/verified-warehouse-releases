from dataclasses import dataclass

from dependencies.abstraction import IDependency
from factories.dto import DTOFactory


@dataclass(frozen=True)
class DTODependency(IDependency):
    operation: str | None

    @IDependency.step(__name__, "dto.resolve")
    def __call__(self):
        return DTOFactory.get_class(self.operation)
