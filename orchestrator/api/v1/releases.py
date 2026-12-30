from abstractions.abstraction import ILayer
from abstractions.orchestrator import OrchestratorLayer
from dtos.orchestrator.releases import ProductInput, RefreshInput, RefreshResult
from dtos.response.payloads import Definition, Health, Product, Release
from dtos.service.releases import ProductQuery, RefreshCommand
from services.releases import ReleaseService


def public_release(release) -> Release:
    return Release(id=release.id, artifacts=dict(release.artifacts))


class HealthOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.health")
    def execute(self) -> Health:
        self.service.health()
        return Health(status="ok")


class ReleaseOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.release")
    def execute(self) -> Release:
        return public_release(self.service.release())


class ProductsOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.products")
    def execute(self) -> dict[str, Definition]:
        return {
            name: Definition(owner=product.owner, dependencies=product.dependencies, grain=product.grain)
            for name, product in self.service.products().items()
        }


class ProductOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.product")
    def execute(self, query: ProductInput) -> Product:
        # Keep one reader pinned across both queries.
        name = query.name
        reader = self.service.product_reader(ProductQuery(name=name))
        return Product(
            product=name,
            release=reader.release.id,
            artifact=reader.release.artifacts[name],
            rows=reader.count(name),
            sample=self.service.sample(reader, name),
        )


class RefreshOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.refresh")
    def execute(self, body: RefreshInput) -> RefreshResult:
        command = RefreshCommand(products=body.products)
        with self.service.claim(command) as claim:
            if claim.previous is not None:
                return RefreshResult(release=public_release(claim.previous), replayed=True)
            with self.service.admit(command):
                self.service.prune()
                candidate = self.service.build(command.products)
                release = self.service.publish(candidate, claim.key)
                return RefreshResult(release=public_release(release), replayed=False)
