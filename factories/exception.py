from exceptions.app import ApplicationError
from exceptions.http import ControllerError
from factories.abstraction import IFactory


class ExceptionFactory(IFactory):
    @staticmethod
    @IFactory.step(__name__, "exception.get_instance")
    def get_instance(error: ApplicationError) -> ControllerError:
        return ControllerError(error)
