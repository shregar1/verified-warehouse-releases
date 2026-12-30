"""Run a deterministic publication race over genuine TPC-H products.

Run python -m scripts.demo from the repository root.

Class:
    None.

Method:
    main() (None): Run the demo command using the supplied command-line options.

Var:
    SHARED (str): Named value for shared.
    SALES (str): Named value for sales.
    REPORT (str): Named value for report.

Example:
    None.
"""

import argparse
import logging
import sys
from pathlib import Path

from exceptions.warehouse import StaleRelease
from services.warehouse import Warehouse

SHARED = "line_financials"
SALES = "daily_region_sales"
REPORT = "monthly_commercial_summary"


def main():
    """Run the demo command using the supplied command-line options.

    Args:
        None.

    Returns:
        None.

    Raises:
        AssertionError: The stale candidate became visible.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    base = warehouse.active()
    if base.id is None:
        base = warehouse.publish(warehouse.build(base, ()))
    pinned = warehouse.reader()
    print(f"BASE {base.id} source={warehouse.source} SF={args.scale:g}")

    print("Sales verifies a candidate and pauses before publication.")
    stale = warehouse.build(base, (SALES,))
    print("Shared models publishes a replacement with rebuilt consumers.")
    upstream = warehouse.publish(warehouse.build(base, (SHARED,)))
    print(f"UPSTREAM RELEASE {upstream.id}")

    try:
        warehouse.publish(stale)
    except StaleRelease as error:
        print(f"REJECTED {error}")
    else:
        raise AssertionError("The stale candidate became visible")

    assert warehouse.reader().release.id == upstream.id
    recovered = warehouse.publish(warehouse.build(upstream, (SALES,)))
    assert recovered.artifacts[SHARED] == upstream.artifacts[SHARED]
    assert warehouse.reader().release.id == recovered.id
    assert pinned.release.id == base.id
    print(f"RECOVERED {recovered.id} shared={recovered.artifacts[SHARED]}")
    warehouse.prune()
    print(f"PINNED {pinned.release.id} monthly_rows={pinned.count(REPORT)}")
    print("MONTHLY SAMPLE (month, booked net, shipped lines, on-time lines)")
    for row in warehouse.reader().sample(REPORT):
        print(*row)
    warehouse.close()


if __name__ == "__main__":
    main()
