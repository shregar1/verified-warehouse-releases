"""Optional distributed controls. Keep all external I/O off the ASGI loop.

Import SecurityStores, available, setting from repositories.security. Obtain the repository through its dependency provider.

Class:
    SecurityStores: Define security stores behavior for IRepository.

Method:
    available() (Iterator): Return available.
    setting(name) (Any): Return setting.

Var:
    log (Any): Callback for reporting progress.

Example:
    >>> from repositories.security import SecurityStores
    >>> callable(SecurityStores.close)
    True
"""

import logging
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from ipaddress import ip_address, ip_network
from time import monotonic

from constants.model import Model
from dependencies.exception import ExceptionDependency
from exceptions import app
from repositories.abstraction import IRepository
from repositories.record import RecordRepository

log = logging.getLogger("security")


@contextmanager
def available():
    """Return available.

    Args:
        None.

    Returns:
        Iterator: Values yielded during available.

    Raises:
        app.SecurityUnavailable: When the underlying operation raises Exception.
    """
    try:
        yield
    except app.ApplicationError:
        raise
    except Exception as exc:
        log.error("security backend unavailable error=%s", type(exc).__name__)
        raise ExceptionDependency.create(app.SecurityUnavailable) from None


def setting(name):
    """Return setting.

    Args:
        name (Any): Name that identifies the requested item.

    Returns:
        Any: Value returned to the caller.

    Raises:
        ValueError: Empty security setting name.
    """
    value = os.getenv("WAREHOUSE_" + name)
    if value is not None and not value.strip():
        raise ValueError(f"Empty security setting {name}")
    return value


class SecurityStores(IRepository):
    """Define security stores behavior for IRepository.

    Attributes:
        redis (Any): Redis.
        mongo (Any): Mongo.
        audit_dsn (Any): Audit dsn.
        blocks (Any): Blocks.
        records (Any): Records.

    Methods:
        close() (None): Close security stores.
        charge(subject, limit) (None): Charge security stores.
        check(**subjects) (None): Check security stores.
        audit(rid, phase, method, route, identity=None, status=None, started=None) (None): Audit security stores.

    Example:
        >>> from repositories.security import SecurityStores
        >>> callable(SecurityStores.close)
        True
    """
    redis = mongo = None

    @IRepository.step(__name__, "security.configure")
    def __init__(self, *, records: RecordRepository | None = None, repository_factory=None):
        """Initialize SecurityStores with records, repository_factory.

        Args:
            records (RecordRepository | None): Records.
            repository_factory (RepositoryFactory | None): Factory selecting repository implementations for this owner.

        Returns:
            None.

        Raises:
            None.
        """
        from dependencies.repository import RepositoryBinding

        self._records = records
        self._binding = RepositoryBinding(Model.RECORD, repository_factory)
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

    @property
    def records(self):
        """Return records for SecurityStores.

        Args:
            None.

        Returns:
            Any: Records result for SecurityStores.

        Raises:
            None.
        """
        return self._records if self._records is not None else self._binding.get()

    def close(self):
        """Close security stores.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for client in (self.mongo, self.redis):
            if client is not None:
                client.close()

    @IRepository.step(__name__, "security.quota")
    def charge(self, subject, limit):
        """Charge security stores.

        Args:
            subject (Any): Subject.
            limit (int): Upper bound enforced by the operation.

        Returns:
            None.

        Raises:
            app.RateLimited: When count > limit evaluates to true.
        """
        with available():
            key = "alpha:quota:" + sha256(subject.encode()).hexdigest()
            record = self.records.new_record()
            count, ttl = self.redis.eval(
                """
                local key = KEYS[1]
                local kind = redis.call('TYPE', key).ok
                if kind == 'none' or kind == 'string' then
                    local old, ttl = 0, 60000
                    if kind == 'string' then
                        old = tonumber(redis.call('GET', key))
                        ttl = redis.call('PTTL', key)
                        if not old or ttl < 0 then return redis.error_reply('Invalid quota') end
                        redis.call('DEL', key)
                    end
                    redis.call('HSET', key, 'count', old, 'urn', ARGV[1], 'created_at', ARGV[2],
                               'is_deleted', 'false', 'metadata', '{}')
                    redis.call('PEXPIRE', key, math.max(1, ttl))
                end
                local count = redis.call('HINCRBY', key, 'count', 1)
                redis.call('HSET', key, 'updated_at', ARGV[2])
                return {count, redis.call('TTL', key)}
            """,
                1,
                key,
                str(record.urn),
                record.created_at.isoformat(),
            )
            if count > limit:
                raise ExceptionDependency.create(app.RateLimited, retry_after=max(ttl, 1))

    @IRepository.step(__name__, "security.blocklist")
    def check(self, **subjects):
        """Check security stores.

        Args:
            subjects (dict): Subjects.

        Returns:
            None.

        Raises:
            ValueError: Blocklist exceeds supported size.
            app.AccessDenied: The operation reports access denied.
        """
        with available():
            now = datetime.now(UTC)
            query = {
                "type": {"$in": list(subjects)},
                "is_deleted": {"$ne": True},
                "$or": [{"expires_at": None}, {"expires_at": {"$gt": now}}],
            }
            for index, doc in enumerate(self.blocks.find(query, {"type": 1, "value": 1}).limit(10001)):
                if index >= 10000:
                    raise ValueError("Blocklist exceeds supported size")
                subject = subjects[doc["type"]]
                value = doc["value"]
                if subject == value or (
                    doc["type"] == "ip" and ip_address(subject) in ip_network(value)
                ):
                    raise ExceptionDependency.create(app.AccessDenied)

    @IRepository.step(__name__, "security.audit")
    def audit(self, rid, phase, method, route, identity=None, status=None, started=None):
        """Audit security stores.

        Args:
            rid (Any): Rid.
            phase (Any): Phase.
            method (str): HTTP verb for the operation.
            route (Any): Route.
            identity (Any): Principal associated with this request.
            status (Any): Outcome or current state of the operation.
            started (Any): Started.

        Returns:
            None.

        Raises:
            None.
        """
        import psycopg

        with (
            available(),
            psycopg.connect(
                self.audit_dsn, connect_timeout=2, options="-c statement_timeout=2000"
            ) as db,
        ):
            db.execute(
                """
                INSERT INTO public.alpha_audit
                (request_urn, phase, method, route, actor, role, status, elapsed_ms)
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
