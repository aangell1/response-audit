"""Compare JSON Lines responses by request ID and JSON Pointer."""
import argparse
import json
from decimal import Decimal


def index(lines):
    records = {}
    for line in lines:
        row = json.loads(line, parse_float=Decimal, parse_int=Decimal)
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in records:
            raise ValueError("Expected unique nonempty string IDs")
        records[key] = row
    return records


def diff(left, right, tolerance, path=""):
    if type(left) != type(right):
        yield path, "type"
    elif isinstance(left, (dict, list)):
        if isinstance(left, list):
            left, right = dict(enumerate(left)), dict(enumerate(right))
        for key in sorted(left.keys() | right.keys()):
            token = str(key).replace("~", "~0").replace("/", "~1")
            child = f"{path}/{token}"
            if key not in left:
                yield child, "added"
            elif key not in right:
                yield child, "removed"
            else:
                yield from diff(left[key], right[key], tolerance, child)
    elif isinstance(left, Decimal):
        if not left.is_finite() or not right.is_finite() or abs(left-right) > tolerance:
            yield path, "numeric"
    elif left != right:
        yield path, "value"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--tolerance", type=Decimal, default=Decimal(0))
    args = parser.parse_args()
    if not args.tolerance.is_finite() or args.tolerance < 0:
        parser.error("Tolerance must be finite and nonnegative")
    with open(args.before) as before, open(args.after) as after:
        findings = list(diff(index(before), index(after), args.tolerance))
    for pointer, reason in findings:
        print(json.dumps({"path": pointer, "change": reason}))
    raise SystemExit(int(bool(findings)))
