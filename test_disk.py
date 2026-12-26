import json
import random
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from audit import disk_merge, diff, index


class DiskTests(unittest.TestCase):
    def test_shuffled_exports(self):
        rng = random.Random(2026)
        for _ in range(30):
            def sample():
                result = [json.dumps({"id": f"ø/🪐~{i}", "data": [None, rng.randint(0, 4)]})
                          for i in range(50) if rng.random() < .85]
                rng.shuffle(result)
                return result
            a, b = sample(), sample()
            self.assertEqual(list(disk_merge(a, b, 0)), list(diff(index(a), index(b), 0)))

    def test_decimal_survives_storage(self):
        a = ['{"id":"a","x":9007199254740993.00001}']
        b = ['{"id":"a","x":9007199254740993}']
        self.assertEqual(list(disk_merge(a, b, Decimal("0.00001"))), [])
        self.assertEqual(list(disk_merge(a, b, 0)), [("/a/x", "numeric")])

    def test_cleanup_after_error_and_cancel(self):
        a = ['{"id":"x"}', '{"id":"y"}', '{"id":"x"}']
        with tempfile.TemporaryDirectory() as tmp, patch.object(tempfile, 'tempdir', tmp):
            with self.assertRaisesRegex(ValueError, "duplicate ID"):
                list(disk_merge([], a, 0))
            self.assertEqual(list(Path(tmp).iterdir()), [])
            it = disk_merge(a[:2], [], 0)
            next(it)
            it.close()
            self.assertEqual(list(Path(tmp).iterdir()), [])
