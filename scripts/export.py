"""Export one published product from a closed warehouse to a new local file.

Run python -m scripts.export --db .demo/warehouse.duckdb monthly_commercial_summary report.parquet.

Class:
    None.

Method:
    main(argv=None) (None): Export one published product in read-only mode.

Var:
    None.

Example:
    None.
"""

import argparse
import json
from contextlib import closing
from pathlib import Path

from constants.model import Model
from dependencies.repository import RepositoryDependency


def main(argv=None):
    """Use the active manifest of an existing warehouse without running migrations.

    Args:
        argv (list | None): Command arguments or the process arguments by default.

    Returns:
        None.

    Raises:
        SystemExit: The input or product is missing or the destination is invalid.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("product")
    parser.add_argument("destination", type=Path, help="New .csv, .json or .parquet file")
    args = parser.parse_args(argv)
    if not args.db.is_file():
        parser.error("Use an existing, closed warehouse")
    # DuckDB holds a shared file lock for this entire read-only session.
    with closing(RepositoryDependency("database").resolve(path=args.db, read_only=True)) as storage:
        with storage.connection() as cursor:
            release = RepositoryDependency(Model.RELEASE).resolve().active(cursor)
        if args.product not in release.artifacts:
            parser.error("Product missing from the published release")
        reader = RepositoryDependency("reader").resolve(warehouse=storage, release=release)
        try:
            rows = reader.export(args.product, args.destination)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        print(json.dumps({
            "release": release.id,
            "product": args.product,
            "artifact": release.artifacts[args.product],
            "rows": rows,
            "destination": str(args.destination),
        }))


if __name__ == "__main__":
    main()
