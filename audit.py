"""Compare JSON Lines responses by request ID and JSON Pointer."""
import argparse
import json
from decimal import Decimal, DecimalException, localcontext, ROUND_UP
from collections import Counter
import sys


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


def invalid_number(_):
    raise ValueError("Nonfinite JSON number")


def records(lines, ordered=False):
    previous = None
    for line_no, line in enumerate(lines, 1):
        try:
            row = json.loads(line, parse_float=Decimal, parse_int=Decimal,
                             parse_constant=invalid_number, object_pairs_hook=unique_fields)
            key = row.get("id") if isinstance(row, dict) else None
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Expected a nonempty string ID")
            if ordered and previous is not None and key <= previous:
                raise ValueError("IDs must be unique and strictly increasing")
        except ValueError as error:
            raise ValueError(f"{getattr(lines, 'name', 'input')} line {line_no}: {error}") from error
        previous = key
        yield key, row


def index(lines):
    result = {}
    for key, row in records(lines):
        if key in result:
            raise ValueError("Duplicate record ID")
        result[key] = row
    return result


def escape(key):
    return str(key).replace("~", "~0").replace("/", "~1")


def merge(before, after, tolerance):
    """Advance only the smaller cursor. Equal IDs consume both rows."""
    left, right = records(before, True), records(after, True)
    a, b = next(left, None), next(right, None)
    while a or b:
        if not b or (a and a[0] < b[0]):
            yield "/" + escape(a[0]), "removed"
            a = next(left, None)
        elif not a or b[0] < a[0]:
            yield "/" + escape(b[0]), "added"
            b = next(right, None)
        else:
            yield from diff(a[1], b[1], tolerance, "/" + escape(a[0]))
            a, b = next(left, None), next(right, None)


def diff(left, right, tolerance, path=""):
    if type(left) != type(right):
        yield path, "type"
    elif isinstance(left, (dict, list)):
        if isinstance(left, list):
            left, right = dict(enumerate(left)), dict(enumerate(right))
        for key in sorted(left.keys() | right.keys()):
            token = escape(key)
            child = f"{path}/{token}"
            if key not in left:
                yield child, "added"
            elif key not in right:
                yield child, "removed"
            else:
                yield from diff(left[key], right[key], tolerance, child)
    elif isinstance(left, Decimal):
        with localcontext() as context:
            context.rounding = ROUND_UP
            # Keep enough significant digits even for close tolerance boundaries.
            context.prec = max(context.prec, len(Decimal(tolerance).as_tuple().digits) + 2,
                               len(left.as_tuple().digits) + len(right.as_tuple().digits) + 2)
            if abs(left-right) > tolerance:
                yield path, "numeric"
    elif left != right:
        yield path, "value"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--sorted", action="store_true", help="Stream strictly sorted IDs")
    parser.add_argument("--summary", action="store_true", help="Only print counts by reason")
    parser.add_argument("--tolerance", default="0")
    args = parser.parse_args()
    counts = Counter()
    try:
        tolerance = Decimal(args.tolerance)
        if not tolerance.is_finite() or tolerance < 0:
            parser.error("Tolerance must be finite and nonnegative")
        with open(args.before, encoding="utf8") as before, open(args.after, encoding="utf8") as after:
            changes = (merge(before, after, tolerance) if args.sorted
                       else diff(index(before), index(after), tolerance))
            for pointer, reason in changes:
                counts[reason] += 1
                if not args.summary:
                    print(json.dumps({"path": pointer, "change": reason}))
    except (ValueError, OSError, DecimalException, RecursionError) as error:
        print(f"Audit incomplete: {error}", file=sys.stderr)
        return 2
    if args.summary:
        print(json.dumps(counts, sort_keys=True))
    return int(bool(counts))


if __name__ == "__main__":
    raise SystemExit(main())
