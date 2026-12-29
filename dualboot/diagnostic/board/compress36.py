# SPDX-License-Identifier: MIT
"""Use the same reversible compressor and DT substitutions as #M32."""
import compress32
compress32.IMAGE = "b0a1745b1b1dc837b8bae8a36ec915f5a94c9a46e8d849dc4f37c0b3bb8558f0"
kernel = compress32.kernel
if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(compress32.compress, ("board", *compress32.DT)))
