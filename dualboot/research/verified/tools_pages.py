# SPDX-License-Identifier: MIT
# Pages for the read-only vendor helper set.
TOOL_PAGES = [(6459, 6480), (7657, 7660), (9838, 9936)]

def tools_pages(entry,k):
    return {i for a,b in TOOL_PAGES for i in range(a,b)} if k=="vendor" else set()
