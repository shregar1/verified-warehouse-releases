from dependencies.abstraction import IDependency
from exceptions.app import ApplicationError
from exceptions.http import ControllerError
from factories.exception import Error, ExceptionFactory


class ExceptionDependency(IDependency):
    @staticmethod
    @IDependency.step(__name__, "exception.resolve")
    def create(error_type: type[Error], *args, **kwargs) -> Error:
        return ExceptionFactory.get_instance(error_type, *args, **kwargs)

    @classmethod
    def resolve(cls, error: ApplicationError) -> ControllerError:
        return cls.create(ControllerError, error)
