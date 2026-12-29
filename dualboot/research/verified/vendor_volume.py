# SPDX-License-Identifier: MIT
"""Offline checks on previously supplied input. Device collection is excluded."""
import sys
import os
import stat
import hashlib

if globals().get('__file__') != '<stdin>':
    from pathlib import Path
    if __name__ == '__main__':
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'firststage'))
    from content import manifest, verify, BLOCK, check_image, LAYOUT

START = 8026849280
LENGTH = 1355988992
TREE = 10686464
SIGNED = LENGTH + TREE
BATCH = 12 << 20
COUNT = (SIGNED+BATCH-1)//BATCH

def descriptor(raw):
    d = manifest(raw)['vendor']
    verify(d['extents'] == [[START, 1381949440]] and
           (d['length'], d['tree']) == (LENGTH, TREE), 'vendor version')
    return d


def validate(path, raw):
    d = descriptor(raw)
    verify(path.is_file() and not path.is_symlink() and path.stat().st_size == SIGNED, 'fixture length')
    with path.open('rb') as stream:
        verify(check_image(lambda n, at: os.pread(stream.fileno(), n, at-START), d)*BLOCK == SIGNED, 'tree')
    print('PASS vendor data and tree', SIGNED, 'bytes', COUNT, 'chunks')

if __name__ == '__main__' and globals().get('__file__') != '<stdin>':
    validate(Path(sys.argv[2]), Path(sys.argv[1]).read_bytes())
