# SPDX-License-Identifier: MIT
"""In-memory tests. No device access, data or private manifest needed."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content import BLOCK, check_image, manifest, window


class ReadTests(unittest.TestCase):
    def test_extents(self):
        array = b"".join(bytes([x]) * BLOCK for x in b"XABCDY")
        extents = [(3 * BLOCK, 2 * BLOCK), (BLOCK, 2 * BLOCK)]

        def reader(n, p):
            return array[p:p + n]

        self.assertEqual(window(reader, extents, BLOCK, 2 * BLOCK), b"D" * BLOCK + b"A" * BLOCK)
        for pos, n in [(0, 5 * BLOCK), (1, BLOCK), (-BLOCK, BLOCK), (0, 0), (0, 1)]:
            self.assertRaises(ValueError, window, reader, extents, pos, n)
        self.assertRaises(ValueError, window, lambda n, p: b"", extents, 0, BLOCK)
        self.assertRaises(ValueError, manifest, b"{}")

    def test_content(self):
        salt = b"test"

        def sums(data):
            out = b"".join(sha256(salt + data[i:i + BLOCK]).digest() for i in range(0, len(data), BLOCK))
            return out + bytes(-len(out) % BLOCK)

        data = b"".join(bytes([i]) * BLOCK for i in range(129))
        leaf = sums(data)
        root = sums(leaf)
        stored = data + root + leaf
        entry = dict(salt=salt.hex(), root=sha256(salt + root).hexdigest(),
                     tree=len(root + leaf), length=len(data), extents=[(0, len(stored))])
        self.assertEqual(check_image(lambda n, p: stored[p:p + n], entry), 132)
        for pos in (0, 128 * BLOCK, 129 * BLOCK, 130 * BLOCK, 131 * BLOCK, len(stored) - 1):
            bad = bytearray(stored)
            bad[pos] ^= 1
            self.assertRaises(ValueError, check_image, lambda n, p: bad[p:p + n], entry)


if __name__ == "__main__":
    unittest.main()
