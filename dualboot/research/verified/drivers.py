# SPDX-License-Identifier: MIT
# Exact immutable release. Only the isolated guest can use these modules.
STARTUP = {
    'odm': [(8832, 8834), (12678, 12679), (345408, 345409)],
    'product': [(16062, 16102), (16103, 16224), (16225, 16237), (16248, 16328), (16525, 16541)],
    'system_ext': [(17839, 17853), (90132, 90135)],
    'vendor': [(7280, 7346), (8902, 8907), (9118, 9176), (9567, 9570), (9817, 9838), (10002, 10011), (10472, 10474), (20828, 20861), (167625, 167638), (167861, 167886), (167894, 168005), (174367, 174369), (175215, 175220), (196581, 196938), (200773, 200779), (201020, 201021), (205759, 205772), (219893, 219897), (219968, 220024), (227128, 227130)],
}

def drivers(entry,k):
    if k in ("vendor_dlkm","system_dlkm"):
        return set(range(entry["length"]//4096))
    return {i for start,end in STARTUP.get(k,()) for i in range(start,end)}
