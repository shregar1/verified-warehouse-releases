from abc import abstractmethod
from typing import Generic, TypeVar

from abstractions.abstraction import ILayer

Service = TypeVar("Service")


class OrchestratorLayer(ILayer, Generic[Service]):
    def __init__(self, service: Service):
        self.service = service

    @abstractmethod
    def execute(self, *args, **kwargs):
        pass
