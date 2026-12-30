"""Upgrade a local account database in one transaction with foreign keys enabled.

Import migrate, NOW, COMMON from migrations.accounts.

Class:
    None.

Method:
    migrate(db) (None): Bring the identity schema and existing account records up to date.

Var:
    NOW (str): Named value for now.
    COMMON (str): Named value for common.
    TABLES (dict): Named value for tables.
    TYPES (tuple): Named value for types.

Example:
    >>> from migrations.accounts import migrate
    >>> from inspect import signature
    >>> 'db' in signature(migrate).parameters
    True
"""

from migrations.abstraction import IMigration

NOW = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"
COMMON = f"""
    urn TEXT NOT NULL UNIQUE DEFAULT (
        lower(hex(randomblob(4)) || '-' || hex(randomblob(2)) || '-4' ||
        substr(hex(randomblob(2)),2) || '-' || substr('89ab',1+(random() & 3),1) ||
        substr(hex(randomblob(2)),2) || '-' || hex(randomblob(6)))
    ),
    created_at TEXT NOT NULL DEFAULT ({NOW}),
    updated_at TEXT NOT NULL DEFAULT ({NOW}),
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK(is_deleted IN (0,1)),
    metadata JSON NOT NULL DEFAULT '{{}}' CHECK(json_valid(metadata) AND json_type(metadata)='object')
"""
TABLES = {
    "user_type_lk": """
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE CHECK(code IN ('reader','operator')),
        description TEXT NOT NULL, label TEXT NOT NULL""",
    "users": """
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
        user_type_id INTEGER NOT NULL REFERENCES user_type_lk(id),
        salt BLOB NOT NULL, verifier BLOB NOT NULL""",
    "sessions": """
        digest BLOB PRIMARY KEY NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires INTEGER NOT NULL""",
    "revoked": "digest BLOB PRIMARY KEY NOT NULL, expires INTEGER NOT NULL",
}
TYPES = (
    (1, "reader", "Read products and published releases", "Reader"),
    (2, "operator", "Read and refresh products and manage local users", "Operator"),
)


@IMigration.step(__name__, "migrations.accounts")
def migrate(db):
    """Bring the identity schema and existing account records up to date.

    Args:
        db (Any): Db.

    Returns:
        None.

    Raises:
        ValueError: Invalid account relationships.
    """
    db.execute("BEGIN IMMEDIATE")
    legacy = []
    sequence = None
    for table in ("users", "sessions", "revoked"):
        columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if columns and "urn" not in columns:
            if table == "users":
                sequence = db.execute("SELECT seq FROM sqlite_sequence WHERE name='users'").fetchone()
            db.execute(f"ALTER TABLE {table} RENAME TO legacy_{table}")
            legacy.append(table)

    for table, columns in TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns}, {COMMON})")
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS touch_{table} AFTER UPDATE ON {table}
            WHEN NEW.updated_at = OLD.updated_at AND NEW.updated_at <> {NOW}
            BEGIN UPDATE {table} SET updated_at = {NOW} WHERE rowid = NEW.rowid; END
        """)
    db.executemany(
        """
        INSERT INTO user_type_lk(id,code,description,label) VALUES (?,?,?,?)
        ON CONFLICT(code) DO NOTHING
    """,
        TYPES,
    )
    if "users" in legacy:
        db.execute("""
            INSERT INTO users(id,username,user_type_id,salt,verifier)
            SELECT id,username,(SELECT id FROM user_type_lk WHERE code=legacy_users.role),salt,verifier
            FROM legacy_users
        """)
        if sequence:
            db.execute("UPDATE sqlite_sequence SET seq=max(seq,?) WHERE name='users'", sequence)
    if "sessions" in legacy:
        db.execute(
            "INSERT INTO sessions(digest,user_id,expires) SELECT digest,user_id,expires FROM legacy_sessions"
        )
    if "revoked" in legacy:
        db.execute("INSERT INTO revoked(digest,expires) SELECT digest,expires FROM legacy_revoked")
    for table in reversed(legacy):
        db.execute(f"DROP TABLE legacy_{table}")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Invalid account relationships")
