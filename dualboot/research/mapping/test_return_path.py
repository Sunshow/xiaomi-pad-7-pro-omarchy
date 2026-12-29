# SPDX-License-Identifier: MIT
"""These are memory-only, anonymous flag samples. No GPT or device interface."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from return_path import Outcome, summarize


class Requests(unittest.TestCase):
    def setUp(self):
        self.samples = {"a": [0x72]+[0x7b]*26+[0xc0]*4,
                        "b": [0x67]+[0xff]*26+[0xc4]*4}

    def test_confirm(self):
        for target in "ab":
            self.assertEqual(summarize(self.samples, target, "confirm"), (0, Outcome.CONFIRMED, 4))

    def test_after_merge(self):
        for target, count, state in [("b", 1, Outcome.ALTERNATE), ("a", 27, Outcome.CONFIRMED)]:
            self.assertEqual(summarize(self.samples, target, "unbootable"), (count, state, 4))
        self.assertEqual([self.samples[s][0] for s in "ab"], [0x72, 0x67])

    def test_alternate_also_unavailable(self):
        self.samples["a"][0] |= 128
        self.assertEqual(summarize(self.samples, "b", "unbootable"), (1, Outcome.NO_ALTERNATE, 4))

    def test_nonboot_pair(self):
        for name in "ab":
            for n in range(1, 31):
                with self.subTest(slot=name, row=n):
                    sample = dict(self.samples)
                    sample[name] = sample[name].copy()
                    sample[name][n] &= ~64
                    self.assertEqual(summarize(sample, name, "confirm"), (1, Outcome.CONFIRMED, 4))

    def test_malformed(self):
        for value in (-1, 256, True, "67", 0x63):
            bad = dict(self.samples, b=[value]+self.samples["b"][1:])
            with self.assertRaises(ValueError):
                summarize(bad, "a", "confirm")
        for target, operation in [("x", "confirm"), ("a", "other")]:
            with self.assertRaises(ValueError):
                summarize(self.samples, target, operation)
        self.samples["b"].pop()
        with self.assertRaises(ValueError):
            summarize(self.samples, "b", "confirm")


if __name__ == "__main__":
    unittest.main()
