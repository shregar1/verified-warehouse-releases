from fastapi import Response

from constants.api.definition import APIDefinition
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from decorators.timer import timer
from dependencies.dto import DTODependency
from dtos.orchestrator.releases import ProductInput, RefreshInput
from dtos.request.refresh import Refresh


class HealthController(IV1Controller):
    @api(APIDefinition.HEALTH)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ReleaseFetchController(IV1Controller):
    @api(APIDefinition.RELEASE)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ProductsController(IV1Controller):
    @api(APIDefinition.PRODUCTS)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ProductController(IV1Controller):
    product_input_dto = DTODependency(ProductInput)

    @api(APIDefinition.PRODUCT)
    @timer("controller")
    def handle(self, name: str):
        return self.orchestrator.execute(self.product_input_dto(name=name))


class RefreshController(IV1Controller):
    refresh_input_dto = DTODependency(RefreshInput)

    @api(APIDefinition.REFRESH)
    @timer("controller")
    def handle(self, body: Refresh, response: Response):
        result = self.orchestrator.execute(self.refresh_input_dto(products=tuple(body.products)))
        if self.request_idempotency_key:
            response.headers["Idempotency-Replayed"] = str(result.replayed).lower()
        return result.release
