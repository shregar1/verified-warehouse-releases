"""Optional distributed controls. Keep all external I/O off the ASGI loop."""

import logging
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from ipaddress import ip_address, ip_network
from time import monotonic

from fastapi import HTTPException

from abstractions.abstraction import ILayer

log = logging.getLogger("security")


@contextmanager
def available():
    try:
        yield
    except HTTPException:
        raise
    except Exception as exc:
        log.error("security backend unavailable error=%s", type(exc).__name__)
        raise HTTPException(503, "Security service unavailable") from None


def setting(name):
    value = os.getenv("WAREHOUSE_" + name)
    if value is not None and not value.strip():
        raise ValueError(f"Empty security setting {name}")
    return value


class SecurityStores(ILayer):
    redis = mongo = None

    @ILayer.step(__name__, "security.configure")
    def __init__(self):
        self.audit_dsn = setting("AUDIT_DSN")
        redis_url = setting("REDIS_URL")
        mongo_url = setting("MONGO_URI")
        if redis_url:
            from redis import Redis

            self.redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        if mongo_url:
            from pymongo import MongoClient

            self.mongo = MongoClient(mongo_url, connect=False, timeoutMS=2000, tz_aware=True)
            self.blocks = self.mongo.get_default_database()["blacklist"]

    def close(self):
        for client in (self.mongo, self.redis):
            if client is not None:
                client.close()

    @ILayer.step(__name__, "security.quota")
    def charge(self, subject, limit):
        with available():
            key = "alpha:quota:" + sha256(subject.encode()).hexdigest()
            count, ttl = self.redis.eval(
                """
                local count = redis.call('INCR', KEYS[1])
                if count == 1 then redis.call('EXPIRE', KEYS[1], 60) end
                return {count, redis.call('TTL', KEYS[1])}
            """,
                1,
                key,
            )
            if count > limit:
                raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(max(ttl, 1))})

    @ILayer.step(__name__, "security.blocklist")
    def check(self, **subjects):
        with available():
            now = datetime.now(UTC)
            query = {
                "type": {"$in": list(subjects)},
                "$or": [{"expires_at": None}, {"expires_at": {"$gt": now}}],
            }
            for index, doc in enumerate(self.blocks.find(query, {"type": 1, "value": 1}).limit(10001)):
                if index >= 10000:
                    raise ValueError("Blocklist exceeds supported size")
                subject = subjects[doc["type"]]
                value = doc["value"]
                if subject == value or (doc["type"] == "ip" and ip_address(subject) in ip_network(value)):
                    raise HTTPException(403, "Access denied")

    @ILayer.step(__name__, "security.audit")
    def audit(self, rid, phase, method, route, identity=None, status=None, started=None):
        import psycopg

        with (
            available(),
            psycopg.connect(self.audit_dsn, connect_timeout=2, options="-c statement_timeout=2000") as db,
        ):
            db.execute(
                """
                INSERT INTO public.alpha_audit
                (urn, phase, method, route, actor, role, status, elapsed_ms)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """,
                (
                    rid,
                    phase,
                    method[:16],
                    route,
                    (identity.username or "service") if identity else None,
                    identity.role if identity else None,
                    status,
                    None if started is None else int((monotonic() - started) * 1000),
                ),
            )
