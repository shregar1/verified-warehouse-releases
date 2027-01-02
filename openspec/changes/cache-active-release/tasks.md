# Tasks

## 1. Cache

- [x] 1.1 Add tests in `tests/services/test_warehouse.py` for the three spec scenarios, and one that a second read does not query the release again; confirm that last one fails first
- [x] 1.2 Add the attribute to `Warehouse`, use it in `reader()` and clear it in `publish()`

## 2. Verification

- [x] 2.1 Run `make check` and `openspec validate --all --strict`
- [x] 2.2 Compare before and after in back-to-back Ubuntu runs at 64, 256 and 2,048 connections, and report the numbers even if the gain is smaller than expected
