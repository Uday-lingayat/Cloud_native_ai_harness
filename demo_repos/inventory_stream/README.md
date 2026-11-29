# Warehouse inventory stream

A warehouse reports signed stock movements with offsets starting at 1. After a lost acknowledgement, a broker can redeliver an entire batch or a prefix of the next delivery. Counting a receipt twice inflates available inventory.

## Task prompt

Repair the SQLite inventory consumer. Replayed warehouse deliveries must not change stock twice. Apply only contiguous new offsets, and leave both stock and the checkpoint unchanged if any part of a batch fails. Concurrent workers must agree on what was applied. Keep the public API and original tests.

Each warehouse has its own checkpoint across all its SKUs. Return the count of newly applied movements. Raise `OffsetGap` on a missing offset and propagate delivery errors so the broker can retry. Separate SQLite connections may process the same delivery.

Run `python -m pytest -q tests` from this repository directory.
