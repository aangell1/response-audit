"""Measure Python allocations during comparison, excluding input generation."""
import json
import sys
import time
import tracemalloc
from tempfile import TemporaryFile
from audit import index, merge, diff, disk_merge

for size in map(int, sys.argv[1:] or [1000, 10000, 50000]):
    with TemporaryFile("w+") as a, TemporaryFile("w+") as b:
        for i in range(size):
            row = {"id": f"{i:012d}", "value": i}
            print(json.dumps(row), file=a)
            row["value"] += int(i % 100 == 0)
            print(json.dumps(row), file=b)
        for mode in ("indexed", "stream", "disk"):
            a.seek(0)
            b.seek(0)
            tracemalloc.start()
            start = time.perf_counter()
            changes = (diff(index(a), index(b), 0) if mode == "indexed"
                       else (merge if mode == "stream" else disk_merge)(a, b, 0))
            count = sum(1 for _ in changes)
            elapsed = time.perf_counter() - start
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            assert count == (size + 99) // 100
            print(size, mode, count, f"{peak/1024:.1f} KiB", f"{elapsed:.3f}s", flush=True)
