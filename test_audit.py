import unittest
from audit import diff, index, Decimal


class AuditTests(unittest.TestCase):
    def test_exact_boundary(self):
        self.assertEqual(list(diff(Decimal(".822"), Decimal(".821"), Decimal(".001"))), [])

    def test_null_and_escaping(self):
        self.assertEqual(list(diff({"a/b~": None}, {}, 0)), [("/a~1b~0", "removed")])

    def test_boolean(self):
        self.assertEqual(list(diff([True], [1], 0)), [("/0", "type")])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            index(['{"id":"x"}']*2)

    def test_reordering(self):
        rows = ['{"id":"a"}', '{"id":"b"}']
        self.assertEqual(list(diff(index(rows), index(rows[::-1]), 0)), [])
