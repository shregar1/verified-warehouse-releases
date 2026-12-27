import math
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from constants.warehouse import SourceKind, WarehouseLimit, WarehousePattern
from utilities.env import first_env


def _flag(name: str) -> bool:
    value = first_env(name, default="false").strip().lower()
    if value not in ("1", "true", "0", "false"):
        raise ValueError(f"{name} must be true or false")
    return value in ("1", "true")


def _integer(name: str, default: int) -> int:
    try:
        return int(first_env(name, default=str(default)))
    except ValueError:
        raise ValueError(f"{name} must be a whole number") from None


def _number(name: str, default: float) -> float:
    try:
        return float(first_env(name, default=str(default)))
    except ValueError:
        raise ValueError(f"{name} must be a number") from None


@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    title: str = "verified-warehouse"
    jwt_secret: str = field(default="", repr=False)
    refresh_secret: str = field(default="", repr=False)
    previous_secret: str = field(default="", repr=False)
    previous_refresh_secret: str = field(default="", repr=False)
    metrics_token: str = field(default="", repr=False)
    scanner_socket: Path | None = None
    document_read: bool = False
    max_concurrent_uploads: int = 4
    blacklist_max_stale_seconds: int = 300
    database_url: str = field(default="", repr=False)
    mongo_url: str = field(default="", repr=False)
    redis_url: str = field(default="", repr=False)
    rate_limit_url: str = field(default="", repr=False)
    bucket: str = ""
    local_directory: Path = Path(".local/documents")
    # The warehouse database: a file, by default warehouse.duckdb in local_directory, or md:<name>.
    # A path object is accepted and kept as text.
    warehouse_database: str = ""
    warehouse_allow_motherduck: bool = False
    warehouse_force_takeover: bool = False
    warehouse_source: str = SourceKind.FIXTURE
    warehouse_scale: float = 0.01
    warehouse_threads: int = 2
    # Empty leaves the engine's default.
    warehouse_memory_limit: str = ""
    warehouse_build_timeout_seconds: int = 900
    warehouse_run_timeout_seconds: int = 3600
    # 0 turns the scheduled job off.
    warehouse_prune_interval_seconds: int = 3600
    warehouse_backup_interval_seconds: int = 86400
    warehouse_integrity_interval_seconds: int = 21600
    # By default "backups" beside the database file. A MotherDuck database has none.
    warehouse_backup_directory: Path | None = None
    warehouse_backup_keep: int = 3
    warehouse_audit_retention_days: int = 400

    def __post_init__(self) -> None:
        if self.environment not in ("production", "development"):
            raise ValueError("WAREHOUSE_ENV must be production or development")
        if not 1 <= self.max_concurrent_uploads <= 128 or self.blacklist_max_stale_seconds < 1:
            raise ValueError("Invalid upload concurrency or blacklist age limit")
        if self.scanner_socket and not self.scanner_socket.is_absolute():
            raise ValueError("CLAMD_SOCKET must be absolute")
        if self.metrics_token and (
            len(self.metrics_token) < 32
            or not self.metrics_token.isascii()
            or any(c.isspace() for c in self.metrics_token)
        ):
            raise ValueError("METRICS_TOKEN must contain at least 32 ASCII characters without spaces")
        if self.environment == "production":
            if not (self.database_url.strip() and self.bucket.strip()):
                raise ValueError("Production requires DATABASE_URL and STORAGE_BUCKET")
            if min(len(self.jwt_secret.strip().encode()), len(self.refresh_secret.strip().encode())) < 32:
                raise ValueError("Production requires JWT_SECRET and JWT_REFRESH_SECRET of at least 32 bytes")
            keys = [
                k
                for k in (
                    self.jwt_secret,
                    self.refresh_secret,
                    self.previous_secret,
                    self.previous_refresh_secret,
                    self.metrics_token,
                )
                if k
            ]
            if any(len(k.strip().encode()) < 32 for k in keys):
                raise ValueError("Previous signing keys must also contain at least 32 bytes")
            if len(set(keys)) != len(keys):
                raise ValueError("Use separate signing keys for access and refresh")
        self._check_warehouse()
        for key in ("jwt_secret", "refresh_secret"):
            if not getattr(self, key):
                object.__setattr__(self, key, secrets.token_urlsafe(48))

    # Everything is checked before the warehouse opens a file or a connection.
    def _check_warehouse(self) -> None:
        database = self.warehouse_database
        if database == "":
            database = self.local_directory / "warehouse.duckdb"
        database = os.fspath(database)  # None, or anything else that is no path, raises TypeError.
        if not isinstance(database, str):
            raise TypeError("WAREHOUSE_DATABASE must be a file path or md:<name>")
        motherduck = database.startswith("md:")
        if motherduck:
            if not re.fullmatch(WarehousePattern.MOTHERDUCK_DATABASE, database):
                raise ValueError("WAREHOUSE_DATABASE must name a MotherDuck database as md:<name>")
            if not self.warehouse_allow_motherduck:
                raise ValueError("An md: database needs WAREHOUSE_ALLOW_MOTHERDUCK=1")
        # A stray space or another scheme would silently open a new local file instead, and
        # ":memory:" one that is gone at the next start.
        elif (
            database != database.strip()
            or database.startswith(":")
            or re.match(WarehousePattern.SCHEME, database)
        ):
            raise ValueError("WAREHOUSE_DATABASE must be a file path or md:<name>")
        if self.warehouse_source not in (SourceKind.FIXTURE, SourceKind.TPCH):
            raise ValueError("WAREHOUSE_SOURCE must be FIXTURE or TPCH")
        if not (math.isfinite(self.warehouse_scale) and self.warehouse_scale > 0):
            raise ValueError("WAREHOUSE_SCALE must be finite and positive")
        if not 1 <= self.warehouse_threads <= WarehouseLimit.THREADS_MAX:
            raise ValueError(f"WAREHOUSE_THREADS must be from 1 to {WarehouseLimit.THREADS_MAX}")
        if self.warehouse_memory_limit:
            size = re.fullmatch(WarehousePattern.MEMORY_LIMIT, self.warehouse_memory_limit, re.IGNORECASE)
            if size is None or float(size[1]) <= 0:
                raise ValueError("WAREHOUSE_MEMORY_LIMIT must be a size such as 8GB or 512MiB")
        if self.warehouse_build_timeout_seconds < 1:
            raise ValueError("WAREHOUSE_BUILD_TIMEOUT_SECONDS must be at least 1")
        if self.warehouse_run_timeout_seconds < self.warehouse_build_timeout_seconds:
            raise ValueError("WAREHOUSE_RUN_TIMEOUT_SECONDS cannot be below the build timeout")
        for name, seconds in (
            ("WAREHOUSE_PRUNE_INTERVAL_SECONDS", self.warehouse_prune_interval_seconds),
            ("WAREHOUSE_BACKUP_INTERVAL_SECONDS", self.warehouse_backup_interval_seconds),
            ("WAREHOUSE_INTEGRITY_INTERVAL_SECONDS", self.warehouse_integrity_interval_seconds),
        ):
            if seconds < 0:
                raise ValueError(f"{name} cannot be negative. 0 turns the job off.")
        if motherduck and self.warehouse_backup_interval_seconds:
            raise ValueError("WAREHOUSE_BACKUP_INTERVAL_SECONDS must be 0 for an md: database")
        if not 1 <= self.warehouse_backup_keep <= WarehouseLimit.BACKUP_KEEP_MAX:
            raise ValueError(f"WAREHOUSE_BACKUP_KEEP must be from 1 to {WarehouseLimit.BACKUP_KEEP_MAX}")
        if self.warehouse_audit_retention_days < 1:
            raise ValueError("WAREHOUSE_AUDIT_RETENTION_DAYS must be at least 1")
        backups = self.warehouse_backup_directory
        if backups is not None:
            backups = Path(backups)
        elif not motherduck:
            backups = Path(database).parent / "backups"
        if self.environment == "production":
            if not (motherduck or Path(database).is_absolute()):
                raise ValueError("Production requires an absolute WAREHOUSE_DATABASE or an allowed md: name")
            if backups is not None and not backups.is_absolute():
                raise ValueError("Production requires an absolute WAREHOUSE_BACKUP_DIR")
            if not self.warehouse_memory_limit:
                raise ValueError("Production requires WAREHOUSE_MEMORY_LIMIT, such as 8GB")
        object.__setattr__(self, "warehouse_database", database)
        object.__setattr__(self, "warehouse_backup_directory", backups)

    @classmethod
    def from_env(cls) -> "Settings":
        policy = os.getenv("DOCUMENT_SCAN_POLICY", "")
        if policy and policy not in ("required", "private-only"):
            raise ValueError("Invalid DOCUMENT_SCAN_POLICY")
        if policy == "required" and not os.getenv("CLAMD_SOCKET"):
            raise ValueError("Scanning requires CLAMD_SOCKET")
        read = first_env("WAREHOUSE_DOCUMENT_READ", default="false").lower()
        if read not in ("true", "false"):
            raise ValueError("WAREHOUSE_DOCUMENT_READ must be true or false")
        backups = first_env("WAREHOUSE_BACKUP_DIR", default="")
        return cls(
            previous_secret=os.getenv("JWT_PREVIOUS_SECRET", ""),
            previous_refresh_secret=os.getenv("JWT_PREVIOUS_REFRESH_SECRET", ""),
            metrics_token=os.getenv("METRICS_TOKEN", ""),
            scanner_socket=Path(os.environ["CLAMD_SOCKET"]) if os.getenv("CLAMD_SOCKET") else None,
            document_read=read == "true",
            max_concurrent_uploads=int(first_env("MAX_CONCURRENT_UPLOADS", default="4")),
            blacklist_max_stale_seconds=int(first_env("BLACKLIST_MAX_STALE_SECONDS", default="300")),
            environment=os.getenv("WAREHOUSE_ENV", "development"),
            title=first_env("PROJECT_NAME", default="verified-warehouse"),
            jwt_secret=os.getenv("JWT_SECRET", ""),
            refresh_secret=os.getenv("JWT_REFRESH_SECRET", ""),
            database_url=os.getenv("DATABASE_URL", ""),
            mongo_url=os.getenv("MONGO_URL", ""),
            redis_url=os.getenv("REDIS_URL", ""),
            rate_limit_url=first_env("RATE_LIMIT_REDIS_URL", "REDIS_URL", default=""),
            bucket=os.getenv("STORAGE_BUCKET", ""),
            local_directory=Path(first_env("LOCAL_DOCUMENT_DIR", default=".local/documents")),
            warehouse_database=first_env("WAREHOUSE_DATABASE", default=""),
            warehouse_allow_motherduck=_flag("WAREHOUSE_ALLOW_MOTHERDUCK"),
            warehouse_force_takeover=_flag("WAREHOUSE_FORCE_TAKEOVER"),
            warehouse_source=first_env("WAREHOUSE_SOURCE", default=SourceKind.FIXTURE),
            warehouse_scale=_number("WAREHOUSE_SCALE", cls.warehouse_scale),
            warehouse_threads=_integer("WAREHOUSE_THREADS", cls.warehouse_threads),
            warehouse_memory_limit=first_env("WAREHOUSE_MEMORY_LIMIT", default=""),
            warehouse_build_timeout_seconds=_integer(
                "WAREHOUSE_BUILD_TIMEOUT_SECONDS", cls.warehouse_build_timeout_seconds
            ),
            warehouse_run_timeout_seconds=_integer(
                "WAREHOUSE_RUN_TIMEOUT_SECONDS", cls.warehouse_run_timeout_seconds
            ),
            warehouse_prune_interval_seconds=_integer(
                "WAREHOUSE_PRUNE_INTERVAL_SECONDS", cls.warehouse_prune_interval_seconds
            ),
            warehouse_backup_interval_seconds=_integer(
                "WAREHOUSE_BACKUP_INTERVAL_SECONDS", cls.warehouse_backup_interval_seconds
            ),
            warehouse_integrity_interval_seconds=_integer(
                "WAREHOUSE_INTEGRITY_INTERVAL_SECONDS", cls.warehouse_integrity_interval_seconds
            ),
            warehouse_backup_directory=Path(backups) if backups else None,
            warehouse_backup_keep=_integer("WAREHOUSE_BACKUP_KEEP", cls.warehouse_backup_keep),
            warehouse_audit_retention_days=_integer(
                "WAREHOUSE_AUDIT_RETENTION_DAYS", cls.warehouse_audit_retention_days
            ),
        )
