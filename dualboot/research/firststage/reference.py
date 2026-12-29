# SPDX-License-Identifier: MIT
"""Compare only. Retain fingerprints of Android's digest text, never kernel arguments."""
from hashlib import sha256
import io
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
from volumes import check, isolated
from audit import run

def make():
    isolated()
    run()
    import avbtool
    api=avbtool.Avb()
    items=["vbmeta","boot","recovery","vbmeta_system"]
    pins=[]
    with TemporaryDirectory(dir=Path.cwd()) as scratch:
        folder=Path(scratch)
        for part in items:
            # Only the signed metadata is needed here. Use the unmodified
            # regular stock backups with avbtool's expected filenames.
            (folder/(part+".img")).hardlink_to(Path("verified")/(part+"_a.img"))
        total=sum(len(api._load_vbmeta_blob(avbtool.ImageHandler(str(folder/(part+".img")),read_only=True)))
                  for part in items)
        check(total==12928,"signed size")
        for alg,width in (("sha256",64),("sha512",128)):
            output=io.StringIO()
            api.calculate_vbmeta_digest(str(folder/"vbmeta.img"),alg,output)
            value=output.getvalue().strip()
            check(re.fullmatch("[0-9a-f]{%d}"%width,value),"reference")
            pins.append(sha256(value.encode()).hexdigest())
    with Path("match.inc").open("x") as out:
        out.write('constexpr Sizes stock={%d,"%s","%s"};\n'%(total,*pins))
    print("PASS signed byte count",total,"two comparison fingerprints")

if __name__=="__main__":
    make()
