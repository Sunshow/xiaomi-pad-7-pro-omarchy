# SPDX-License-Identifier: MIT
"""Use the same reversible compressor and DT substitutions as #M32."""
import compress32
compress32.IMAGE = "87bff4634e6c2b6af99a0466e9b59a35cd3787d88f7a754e51de2356a37343e9"
kernel = compress32.kernel
if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(compress32.compress, ("board", *compress32.DT)))
