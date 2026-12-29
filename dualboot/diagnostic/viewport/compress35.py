# SPDX-License-Identifier: MIT
"""Use the same reversible compressor and DT substitutions as #M32."""
import compress32
compress32.IMAGE = "e0f202d19cb10a89b3442440e7df362e0e13c7c81d84281bec363c45f2f5ed50"
kernel = compress32.kernel
if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(compress32.compress, ("board", *compress32.DT)))
