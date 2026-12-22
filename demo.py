"""Run a deterministic publication race over genuine TPC-H products."""

import argparse
from pathlib import Path
from threading import Lock

from warehouse import StaleRelease, Warehouse


SHARED = "line_financials"
SALES = "daily_region_sales"
REPORT = "monthly_commercial_summary"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    args = parser.parse_args()

    output_lock = Lock()

    def log(message):
        with output_lock:
            print(message, flush=True)

    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    base = warehouse.active()
    if base.id is None:
        base = warehouse.publish(base, warehouse.build(base, (), log=log))
    pinned = warehouse.reader()
    print(f"BASE {base.id} source={warehouse.source} SF={args.scale:g}")

    print("Sales verifies a candidate and pauses before publication.")
    stale = warehouse.build(base, (SALES,), log=log)
    print("Shared models publishes a replacement with rebuilt consumers.")
    upstream = warehouse.publish(base, warehouse.build(base, (SHARED,), log=log))
    print(f"UPSTREAM RELEASE {upstream.id}")

    try:
        warehouse.publish(base, stale)
    except StaleRelease as error:
        print(f"REJECTED {error}")
    else:
        raise AssertionError("The stale candidate became visible")

    assert warehouse.reader().release.id == upstream.id
    recovered = warehouse.publish(upstream, warehouse.build(upstream, (SALES,), log=log))
    assert recovered.artifacts[SHARED] == upstream.artifacts[SHARED]
    assert warehouse.reader().release.id == recovered.id
    assert pinned.release.id == base.id
    print(f"RECOVERED {recovered.id} shared={recovered.artifacts[SHARED]}")
    print(f"PINNED {pinned.release.id} monthly_rows={pinned.count(REPORT)}")
    print("MONTHLY SAMPLE (month, booked net, shipped lines, on-time lines)")
    for row in warehouse.reader().sample(REPORT):
        print(*row)


if __name__ == "__main__":
    main()
