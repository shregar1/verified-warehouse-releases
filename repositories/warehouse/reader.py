import logging

from repositories.warehouse.abstraction import IWarehouseRepository
from utilities.tracing import stage

logger = logging.getLogger("warehouse")



class Reader(IWarehouseRepository):
    def __init__(self, warehouse, release):
        self.warehouse = warehouse
        self.release = release

    def count(self, product):
        return self._read(product, "SELECT count(*) FROM {}")[0][0]

    def sample(self, product):
        from migrations.records import BUSINESS

        return self._read(product, f"SELECT {BUSINESS} FROM {{}} ORDER BY ALL LIMIT 3")

    @stage(logger, "read")
    def _read(self, product, query):
        table = self.release.artifacts[product]
        with self.warehouse.connection() as connection:
            return connection.execute(query.format(table)).fetchall()
