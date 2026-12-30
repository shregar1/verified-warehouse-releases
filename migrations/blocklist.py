"""Run explicitly with a migration account against Alpha's MongoDB database.

Import migrate, records, VALIDATOR from migrations.blocklist.

Class:
    None.

Method:
    migrate(database) (None): Backfill missing document fields while guarding against concurrent changes.

Var:
    records (Any): Records.
    VALIDATOR (dict): Named value for validator.

Example:
    >>> from migrations.blocklist import migrate
    >>> from inspect import signature
    >>> 'database' in signature(migrate).parameters
    True
"""

import os
from datetime import UTC

from constants.model import Model
from dependencies.repository import RepositoryDependency

records = RepositoryDependency(Model.RECORD).resolve()

VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": list(records.fields),
        "properties": {
            "urn": {"bsonType": "string", "pattern": "^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "is_deleted": {"bsonType": "bool"},
            "metadata": {"bsonType": "object"},
        },
    }
}


def migrate(database):
    """Backfill missing document fields while guarding against concurrent changes.

    Args:
        database (Any): Database used by this operation.

    Returns:
        None.

    Raises:
        ValueError: Existing blocklist validator requires manual reconciliation.
        RuntimeError: Concurrent blocklist change, rerun migration.
    """
    if "blacklist" not in database.list_collection_names():
        database.create_collection("blacklist", validator=VALIDATOR)
    collection = database["blacklist"]
    current = collection.options().get("validator")
    if current and current != VALIDATOR:
        raise ValueError("Existing blocklist validator requires manual reconciliation")
    for doc in collection.find({}, {name: 1 for name in records.fields}):
        fields = {k: v for k, v in doc.items() if k != "_id"}
        for key in ("created_at", "updated_at"):
            if key in fields and fields[key].tzinfo is None:
                fields[key] = fields[key].replace(tzinfo=UTC)
        record = records.new_record(**fields).document()
        additions = {k: v for k, v in record.items() if k not in fields}
        if additions:
            guard = {k: {"$exists": False} for k in additions}
            if not collection.update_one({"_id": doc["_id"], **guard}, {"$set": additions}).matched_count:
                raise RuntimeError("Concurrent blocklist change, rerun migration")
    collection.create_index("urn", unique=True)
    if not current:
        database.command("collMod", "blacklist", validator=VALIDATOR)


if __name__ == "__main__":
    from pymongo import MongoClient

    with MongoClient(os.environ["WAREHOUSE_MONGO_URI"], tz_aware=True) as client:
        migrate(client.get_default_database())
