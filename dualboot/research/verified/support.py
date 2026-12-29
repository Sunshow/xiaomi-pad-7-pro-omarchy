# SPDX-License-Identifier: MIT
# Additional release-specific policy mapping tables.
SUPPORT = {
    'system_ext': [(135396, 135404)],
}

def support(entry,k):
    return {i for start,end in SUPPORT.get(k,()) for i in range(start,end)}
