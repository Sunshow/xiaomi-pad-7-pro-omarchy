# SPDX-License-Identifier: MIT
"""Regenerate the isolated GKI display trial from the diskless test.
The virtual platform has no UFS device, so even a good input must refuse I/O.
"""
from menu38 import original,change
from pathlib import Path
src=original("guest37.py","ecf04ba6807b3c298faff8972d0842d6860ef487493c1198b44e6ef68ea4e1d3")
for old,new in [
    ("bundle-m37.","bundle-m38."),('root.name.startswith("diskless")','root.name=="probe"'),
    ("view37.lz4","storage.lz4"),("7c2a57ca370f3c9883cab0446d11ae62b4fb638dd53a419306f7a1366632dc69","ccd7a4ec1e943ed8ec6d76ffa98186e311f041ff1ca71a5a9b7240b904ce202b"),
    ("384163da8d7e7089564a53eec75b410e8df99bd899592ae3dc5b13006f15f3a8","ea7cd8b95216f8e1e8dd505aa71c8e8abae4d27d6b9396e85c18d6b5d7c0ea31"),
    ("6bad2c4562093eda94f18874c9a369061c938e8843afa0ce01531ae5396124ad","23eab2336f6dd9d90310f7c817b5c880f9e6166e11786d1198c1c3413fcc45e1"),
    ('"muyu.diskless=37 "', '"muyu.storage=38 "'),
    ('"okay" if label=="ufs" else "disabled"','"disabled" if label=="ufs" else "okay"'),
    ('"/soc/ufsphy_mem@1d80000","status","s","disabled"', '"/soc/ufsphy_mem@1d80000","status","s","ok"'),
    ('"DISKLESS37 input="','"STORAGE38 input="'),
    ('if ok: image[sim.START:sim.START+sim.PIXELS]=strip','''if ok:
        sim.require(b"code=410 index=46 providers=0 ufs=0 pages=0 errno=0" in log,"absent UFS")
        image[sim.START:sim.START+sim.PIXELS]=pinned("missing.bin","fb48f712b64fdef8adaf1ae4c505c3db040a4f624d521a411bc3fa548be05309")
    else:
        sim.require(b"index=0 providers=0 ufs=0 pages=0 errno=0" in log,"early reject")'''),
    ('folder=root/label','''if len(sys.argv)>1 and label not in sys.argv[1:]: continue
    folder=root/label'''),
    ('sim.require(n==len(archive) and data[20026575:20026575+n]==archive,"pinned generic")',
     'sim.require(len(data)==22337604 and len(archive)<=22336719,"initrd")\n    n=len(archive)')]:
    src=change(src,old,new)
with Path("guest.py").open("x") as f: f.write(src)
