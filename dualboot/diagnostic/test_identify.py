# SPDX-License-Identifier: MIT
"""Offline tests with synthetic sessions, banners and kernel notes."""
import itertools
import unittest
from unittest.mock import patch

from dualboot.diagnostic import identify as kernel


class IdentifyTests(unittest.TestCase):
    def setUp(self):
        self.previous = kernel.digest(b"before")
        self.current = kernel.digest(b"after")
        self.versions = {key: key + " synthetic" for key in kernel.VERSIONS}
        self.banners = {key: b"Linux version test " + v.encode()
                        for key, v in self.versions.items()}
        self.notes = {key: b"notes " + key.encode() for key in self.versions}
        pins = {key: (kernel.digest(self.banners[key]), kernel.digest(self.notes[key]))
                for key in self.versions}
        mock_pins = patch.object(kernel, "VERSIONS", pins)
        mock_pins.start()
        self.addCleanup(mock_pins.stop)

    def test_matching_build_only_in_a_new_session(self):
        for version, banner, notes in itertools.product(self.versions, repeat=3):
            for current in (self.previous, self.current):
                result = kernel.identify(self.previous, current, kernel.RELEASE,
                                         self.versions[version], [self.banners[banner]],
                                         self.notes[notes])
                ok = current != self.previous and version == banner == notes
                self.assertEqual(result, version if ok else None,
                                 (version, banner, notes, current == self.previous))

    def test_inconclusive_input(self):
        for key in ("#11", "#M15"):
            banner = self.banners[key]
            valid = dict(previous=self.previous, current=self.current,
                         release=kernel.RELEASE, version=self.versions[key],
                         banners=[banner], notes=self.notes[key])
            for change in (dict(previous=""), dict(current="x" * 64),
                           dict(release="other"), dict(version="#unknown"),
                           dict(banners=[]), dict(banners=[banner, banner]),
                           dict(banners=[b"changed " + banner]), dict(notes=b"")):
                with self.subTest(key=key, change=change):
                    self.assertIsNone(kernel.identify(**{**valid, **change}))
