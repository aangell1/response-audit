"""Compare JSON Lines responses by request ID and JSON Pointer."""
import argparse
import json
from decimal import Decimal, DecimalException, localcontext, ROUND_UP
from collections import Counter
import sys
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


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


def disk_merge(before, after, tolerance):
    """Use SQLite's on-disk B-tree for unordered, larger-than-memory inputs.

    Store the original line so that reordering never coerces a decimal to float.
    A private temporary directory owns the DB and any SQLite sidecar files.
    """
    with tempfile.TemporaryDirectory(prefix="response-audit-") as tmp:
        with closing(sqlite3.connect(Path(tmp) / "sort.db")) as db:
            db.execute("PRAGMA cache_size = -4096")
            db.execute("CREATE TABLE records (side INTEGER, id TEXT, raw TEXT, "
                       "PRIMARY KEY(side,id)) WITHOUT ROWID")
            with db:
                for side, lines in enumerate((before, after)):
                    for number, raw in enumerate(lines, 1):
                        try:
                            key, _ = next(records([raw]))
                            db.execute("INSERT INTO records VALUES (?, ?, ?)", (side, key, raw))
                        except sqlite3.IntegrityError as error:
                            raise ValueError(f"Input {side+1} line {number}: duplicate ID") from error
                        except ValueError as error:
                            raise ValueError(f"Input {side+1} line {number}: invalid record") from error

            def sorted_lines(side):
                sql = "SELECT raw FROM records WHERE side = ? ORDER BY id"
                for (raw,) in db.execute(sql, (side,)):
                    yield raw

            yield from merge(sorted_lines(0), sorted_lines(1), tolerance)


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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--disk", action="store_true", help="Index unordered input on temporary disk")
    mode.add_argument("--sorted", action="store_true", help="Stream strictly sorted IDs")
    parser.add_argument("--summary", action="store_true", help="Only print counts by reason")
    parser.add_argument("--tolerance", default="0")
    args = parser.parse_args()
    counts = Counter()
    try:
        tolerance = Decimal(args.tolerance)
        if not tolerance.is_finite() or tolerance < 0:
            parser.error("Tolerance must be finite and nonnegative")
        with open(args.before, encoding="utf8") as before, open(args.after, encoding="utf8") as after:
            if args.disk:
                changes = disk_merge(before, after, tolerance)
            elif args.sorted:
                changes = merge(before, after, tolerance)
            else:
                changes = diff(index(before), index(after), tolerance)
            for pointer, reason in changes:
                counts[reason] += 1
                if not args.summary:
                    print(json.dumps({"path": pointer, "change": reason}))
    except (ValueError, OSError, sqlite3.Error, DecimalException, RecursionError) as error:
        print(f"Audit incomplete: {error}", file=sys.stderr)
        return 2
    if args.summary:
        print(json.dumps(counts, sort_keys=True))
    return int(bool(counts))


if __name__ == "__main__":
    raise SystemExit(main())
