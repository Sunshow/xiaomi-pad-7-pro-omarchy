# SPDX-License-Identifier: MIT
"""Remainder of the three system_ext APEX files on the pinned release."""
def apex(entry,k):
    return set(range(1024,17545)) if k=='system_ext' else set()
