# Response Audit

[Interactive example](https://aangell1.github.io/angell-labs/#response-audit) · [Source and tests](.)

Check whether two versions of a prediction service return equivalent JSON Lines responses. Match requests by string ID even when concurrent workers finish out of order.

## Run with Python 3.10+

```sh
python3 -m unittest -v
python3 audit.py before.jsonl after.jsonl --tolerance 0.001
```

The demo intentionally exits **1** with four differences. The flag for q1 changed, q2 lost an explicit null field, q3 disappeared and q4 arrived. Remove the tolerance to see a fifth difference in q1's prediction. Compare before.jsonl to itself for exit **0**.

## Comparison contract

Each output line identifies a change by JSON Pointer under the request ID. Values are omitted, but IDs and field names remain visible. Object order is irrelevant and array positions matter. Duplicate record IDs fail validation. Decimal parsing makes the tolerance boundary inclusive for the example.

## Choose an execution plan

| Input | Option | Main cost |
| --- | --- | --- |
| Small and unordered | Default | Two in-memory indexes |
| Strictly increasing string IDs | `--sorted` | One record per cursor plus nested comparison state |
| Unordered and larger than memory | `--disk` | Temporary disk space and index construction |

```sh
python3 audit.py before.jsonl after.jsonl --disk --summary --tolerance 0.001
```

The shuffled fixture reports one addition, two removals and one changed value. The expected process exit code is 1. The disk and sorted modes are mutually exclusive.

The disk plan inserts each validated line into a temporary SQLite table keyed by (side, ID). A uniqueness constraint rejects duplicate IDs before findings are produced. Two ordered scans then reuse the streaming merge. Storing the original JSON text preserves decimal precision across the disk boundary. The index takes O(N log N) insertion work, followed by linear scans and per-record comparison.

Choose temporary storage with room for both inputs plus index overhead. The temporary directory holds raw request data. Its context manager removes files on normal completion, exceptions and explicit generator close. Abrupt process termination can leave files behind. SQLite's 4 MiB cache setting is a target, not a process memory limit.

### Reproduction

`python3 benchmark.py 50000` compares the three strategies on the same generated inputs. In one local run with allocation tracing, indexing took 5.11 s, presorted merge took 5.09 s and the disk plan took 8.90 s. Each found 500 differences. These inputs are already ordered, so this measures disk overhead under favorable insertion order. SQLite's native allocations and filesystem cache are outside the Python trace. [Disk tests](test_disk.py) check shuffled Unicode keys, exact decimal boundaries, duplicate rejection and cleanup after cancellation.

## Comparing exports larger than memory

The default path builds two indexes. For exports ordered by ID, use `--sorted` to merge two cursors. Equal keys trigger a recursive comparison. An unmatched smaller key is emitted immediately because it cannot occur later on the other side. Only the current records, parser state and nested comparison data need to fit in memory. Input IDs must be strictly increasing in Python string order. For example, "10" precedes "2". Sort by parsed ID upstream, never by the entire JSON line.

```sh
python3 audit.py before.jsonl before.jsonl --sorted --summary
python3 benchmark.py 1000 10000 50000
```

The first command returns an empty object. The after fixture is deliberately out of order and demonstrates why validation matters. Summary mode emits counts only. Exit 0 means equivalent, 1 means differences, and 2 means the audit was incomplete. If a late parse error occurs, discard any preceding findings from that run. Duplicate object keys, duplicate IDs and nonfinite JSON numbers fail validation.

## Measured trade-off

Both implementations compared the same two generated files. Every hundredth record changed. Peak figures measure traced Python allocations during comparison with CPython 3.12 on one local run. File generation, process baseline and OS caches are excluded. The files were already ordered.

| Rows per file | Differences | Indexed peak | Streaming peak |
| ---: | ---: | ---: | ---: |
| 1,000 | 10 | 981 KiB | 50 KiB |
| 10,000 | 100 | 9,484 KiB | 42 KiB |
| 50,000 | 500 | 48,432 KiB | 56 KiB |

At 50,000 rows, the indexed run took 4.98 seconds and streaming took 5.10 seconds with tracing enabled. The gain was memory usage. Input sorting would add cost. The benchmark has small fixed-size records. A single huge nested record can still dominate memory.

[Stream tests](test_stream.py) compare the two algorithms over 100 seeded random input pairs and check invalid order, lazy iteration and decimal boundaries. The [browser demo](https://aangell1.github.io/angell-labs/#response-audit) uses JavaScript numbers and in-memory parsing. Use the CLI for decimal comparisons and streaming. Absolute tolerance applies to every numeric field, so leave it at zero for mixed-unit records requiring exact comparison.
