# SPDX-License-Identifier: MIT
import unittest

from dualboot.research.slot_state import decision, Outcome


class SlotDecisions(unittest.TestCase):
    def test_observed_sequence(self):
        for flags, count in ((0x37, 5), (0x2F, 4), (0x27, 3)):
            self.assertEqual(decision(flags, 0x72, skip_decrement=False),
                             (Outcome.TRY, count))
            self.assertEqual(decision(flags, 0x72, skip_decrement=True),
                             (Outcome.EXEMPT, count + 1))

    def test_nonfirst_boot_boundaries(self):
        self.assertEqual(decision(0x0F, 0x72, skip_decrement=False), (Outcome.TRY, 0))
        for skip in (True, False):
            for other, result in ((0x72, Outcome.ALTERNATE), (0x32, Outcome.NO_ALTERNATE),
                                  (0xF2, Outcome.NO_ALTERNATE), (0xB2, Outcome.NO_ALTERNATE)):
                for current, count in ((0x07, 0), (0xA7, 4), (0xE7, 4)):
                    self.assertEqual(decision(current, other, skip_decrement=skip),
                                     (result, count))

    def test_confirmed_never_consumes_a_retry(self):
        for n in range(8):
            for priority in range(4):
                flags = 0x44 | (n << 3) | priority
                for skip in (True, False):
                    self.assertEqual(decision(flags, 0x72, skip_decrement=skip),
                                     (Outcome.CONFIRMED, n))

    def test_rejects_ambiguous_inputs(self):
        for a, b, skip in ((4, 4, True), (0, 0, True), (0, 4, False), (-1, 0, False),
                           (4, 256, False), (0x27, 0x72, None), (0x27, False, False)):
            with self.assertRaises(ValueError):
                decision(a, b, skip_decrement=skip)
