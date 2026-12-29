# SPDX-License-Identifier: MIT
# Verified policy, properties, manifest and init extents, fixed release only.
RANGES = {
    'odm': [(8832, 8834), (12678, 12679), (345408, 345409), (345410, 345570)],
    'product': [(872462, 872468), (872470, 872471)],
    'system_ext': [(90132, 90135), (90224, 90337)],
    'vendor': [(10321, 10322), (10472, 10474), (227128, 227130), (227158, 227267), (294354, 294364)],
}

def rules(entry,k):
    return {i for start,end in RANGES.get(k,()) for i in range(start,end)}
