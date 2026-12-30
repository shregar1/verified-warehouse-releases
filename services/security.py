"""Apply shared access policy through the configured security stores."""

from services.abstraction import IService


class SecurityService(IService):
    def __init__(self, stores):
        self.stores = stores

    @property
    def limits_enabled(self):
        return self.stores.redis is not None

    @property
    def blocks_enabled(self):
        return self.stores.mongo is not None

    @property
    def audit_enabled(self):
        return bool(self.stores.audit_dsn)

    @IService.step(__name__, "security.charge")
    def charge(self, subject, limit):
        self.stores.charge(subject, limit)

    @IService.step(__name__, "security.check")
    def check(self, **subjects):
        self.stores.check(**subjects)

    @IService.step(__name__, "security.audit")
    def audit(
        self, urn, phase, method, route, identity=None, status=None, started=None
    ):
        self.stores.audit(urn, phase, method, route, identity, status, started)
