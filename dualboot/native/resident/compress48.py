# SPDX-License-Identifier: MIT
from pathlib import Path
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
import compress32 as codec

codec.KSIZE = 61215232
codec.IMAGE = '7336586a5f447f6b083b375dff8432c2edddc9cbde179f58a0ffcbb7c4cd859a'
kernel = codec.kernel

if __name__ == "__main__":
    assert Path("/.dockerenv").exists() and Path.cwd().parent.name.startswith("menu48.")
    assert sha256(Path("System.map").read_bytes()).hexdigest()=='19cabf7d8f7034f6284d4d270ce44abd0c40e50a4febd09507d9ac3222d2ccda'
    assert Path("Image").read_bytes()[0x1d59880:0x1d59898]==bytes.fromhex("4d59554d55593447")+bytes(16)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(codec.compress,("board","el2")))
