import json
import random
import unittest
from audit import merge, index, diff, Decimal


class StreamTests(unittest.TestCase):
    def test_equivalence(self):
        rng = random.Random(51)
        for _ in range(100):
            def sample():
                return [json.dumps({"id": f"a~/{i:03}", "x": [rng.randrange(3), None]})
                        for i in range(40) if rng.random() < .7]
            a, b = sample(), sample()
            self.assertEqual(list(merge(a, b, 0)), list(diff(index(a), index(b), 0)))

    def test_bad_order(self):
        for key in ["b", "a"]:
            with self.assertRaisesRegex(ValueError, "line 2"):
                list(merge(['{"id":"b"}', json.dumps({"id": key})], [], 0))

    def test_bad_json(self):
        for row in ['[]', '{"id":"x","id":"y"}', '{"id":"x","v":NaN}', '{}']:
            with self.assertRaises(ValueError):
                index([row])

    def test_lazy(self):
        def source():
            yield '{"id":"a"}'
            self.fail("Read beyond the first result")
        self.assertEqual(next(merge(source(), [], 0)), ("/a", "removed"))

    def test_precision(self):
        a = Decimal("1.00000000000000000000000000000001")
        self.assertTrue(list(diff(a, Decimal(0), Decimal(1))))
