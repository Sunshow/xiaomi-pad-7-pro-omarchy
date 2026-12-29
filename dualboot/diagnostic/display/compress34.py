# SPDX-License-Identifier: MIT
"""Use the same reversible compressor and DT substitutions as #M32."""
import compress32
compress32.IMAGE = "a0448f2a4a10bd7035bbd6e90c5ee193098186911996a0b2cb95c0fa3d7a934c"
kernel = compress32.kernel
if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(compress32.compress, ("board", *compress32.DT)))
