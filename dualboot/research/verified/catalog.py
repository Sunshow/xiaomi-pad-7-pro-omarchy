# SPDX-License-Identifier: MIT
"""Bounded EROFS catalog for second-stage policy, init and service lookup."""
def catalog(entry,k):
    limits={'odm':(1024,1024),'vendor':(1024,1024),'system_ext':(1024,1024),
            'product':(1024,2048),'mi_ext':(256,768)}
    if k not in limits:
        return set()
    n=entry['length']//4096
    first,last=limits[k]
    if first+last>n:
        raise ValueError("index exceeds data")
    return set(range(first)) | set(range(n-last,n))
