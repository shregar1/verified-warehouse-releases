from dependencies.abstraction import IDependency
from exceptions.app import ApplicationError
from factories.exception import ExceptionFactory


class ExceptionDependency(IDependency):
    @staticmethod
    @IDependency.step(__name__, "exception.resolve")
    def resolve(error: ApplicationError):
        return ExceptionFactory.get_instance(error)
