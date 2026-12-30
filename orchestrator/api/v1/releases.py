from abstractions.abstraction import ILayer
from abstractions.orchestrator import OrchestratorLayer
from dtos.request.refresh import Refresh
from services.releases import ReleaseService


def public_release(release):
    return {"id": release.id, "artifacts": dict(release.artifacts)}


class HealthOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.health")
    def execute(self):
        self.service.health()
        return {"status": "ok"}


class ReleaseOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.release")
    def execute(self):
        return public_release(self.service.release())


class ProductsOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.products")
    def execute(self):
        return {
            name: {"owner": product.owner, "dependencies": product.dependencies, "grain": product.grain}
            for name, product in self.service.products().items()
        }


class ProductOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.product")
    def execute(self, name: str):
        # Keep one reader pinned across both queries.
        reader = self.service.product_reader(name)
        return {
            "product": name,
            "release": reader.release.id,
            "artifact": reader.release.artifacts[name],
            "rows": reader.count(name),
            "sample": self.service.sample(reader, name),
        }


class RefreshOrchestrator(OrchestratorLayer[ReleaseService]):
    @ILayer.step(__name__, "orchestrator.refresh")
    def execute(self, body: Refresh):
        with self.service.claim(body) as (replay, previous):
            if previous:
                return public_release(previous), True
            with self.service.admit(body):
                self.service.prune()
                candidate = self.service.build(body.products)
                return public_release(self.service.publish(candidate, replay)), False
