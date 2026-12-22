# Response Audit

Check whether two versions of a prediction service return equivalent JSON Lines responses. Match requests by string ID even when concurrent workers finish out of order.

## Run with Python 3.10+

```sh
python3 -m unittest -v
python3 audit.py before.jsonl after.jsonl --tolerance 0.001
```

The demo intentionally exits **1** with four differences. The flag for q1 changed, q2 lost an explicit null field, q3 disappeared and q4 arrived. Remove the tolerance to see a fifth difference in q1's prediction. Compare before.jsonl to itself for exit **0**.

## Comparison contract

Each output line identifies a change by JSON Pointer under the request ID. Values are omitted, but IDs and field names remain visible. Object order is irrelevant and array positions matter. Duplicate record IDs fail validation. Decimal parsing makes the tolerance boundary inclusive for the example.

Both files must fit in memory. The absolute tolerance applies to every number, so use the default zero for exact fields. A production migration with mixed units would need separate tolerances per path.
