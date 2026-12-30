from fastapi import Depends

from abstractions.controller import ControllerLayer
from decorators.access import Role, access
from dependencies.services import releases
from dtos.request.refresh import Refresh
from services.releases import ReleaseService


class WarehouseController(ControllerLayer):
    def __init__(self, service: ReleaseService = Depends(releases)):
        self.service = service


@access(Role.PUBLIC)
class HealthController(WarehouseController):
    path = "/health"
    name = "health"

    def handle(self):
        return self.service.health()


@access(Role.READER)
class ReleaseFetchController(WarehouseController):
    path = "/release"
    name = "release"

    def handle(self):
        return self.service.release()


@access(Role.READER)
class ProductsController(WarehouseController):
    path = "/products"
    name = "products"

    def handle(self):
        return self.service.products()


@access(Role.READER)
class ProductController(WarehouseController):
    path = "/products/{name}"
    name = "product"

    def handle(self, name: str):
        return self.service.product(name)


@access(Role.OPERATOR)
class RefreshController(WarehouseController):
    path = "/refresh"
    name = "refresh"
    methods = ("POST",)

    def handle(self, body: Refresh):
        return self.service.refresh(body)
