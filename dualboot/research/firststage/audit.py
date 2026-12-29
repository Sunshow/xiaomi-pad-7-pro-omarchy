# SPDX-License-Identifier: MIT
"""Validate the official local Android images with the AOSP verification library.

Only verifies data available in the seven captured stock partitions.
No generated boot parameters, no signing and no changes to any image.
"""
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).absolute().parent))
from volumes import check, read, isolated, originals, factory_images

def run():
    isolated()
    os.environ["PATH"]="/usr/bin:/bin"
    read("/usr/bin/openssl","6127844d663f34dfcee2c53b1172f54f047b230b8506351c790c583f957ab333")
    read("avbtool.py","78a50c8620985709f2e131cf948dcd66ecc43f09ed735e09d75751a7e21e4eb8")
    import avbtool as avb
    check(Path(avb.__file__).resolve()==Path.cwd()/"avbtool.py","tool location")
    for group in (originals(),factory_images()):
        for name,buf in group:
            print("input",name,len(buf))
    api=avb.Avb()
    keys={}
    hashes=set()
    missing=set()
    for name in ("vbmeta","boot","recovery","vbmeta_system"):
        image=avb.ImageHandler("verified/"+name+"_a.img",read_only=True)
        footer,header,descs,size=api._parse_image(image)
        check(header.flags==0 and header.algorithm_type!=0 and header.public_key_size>0 and
              header.signature_size>0, "signed input required")
        blob=api._load_vbmeta_blob(image)
        check(avb.verify_vbmeta_signature(header,blob),name)
        if name!="vbmeta":
            start=header.SIZE+header.authentication_data_block_size+header.public_key_offset
            check(blob[start:start+header.public_key_size]==keys[name],"chain "+name)
        print("signature OK",name,"image",size,"metadata",len(blob),"footer",footer is not None)
        for d in descs:
            if isinstance(d,avb.AvbChainPartitionDescriptor):
                check(name=="vbmeta" and d.partition_name in ("boot","recovery","vbmeta_system")
                      and d.partition_name not in keys and d.public_key,"unexpected chain")
                keys[d.partition_name]=d.public_key
            elif isinstance(d,avb.AvbHashDescriptor):
                part=d.partition_name
                check(part in ("dtbo","init_boot","vendor_boot","boot","recovery") and
                      part not in hashes and d.image_size>0 and d.digest,"hash descriptor")
                check(d.verify("verified","_a.img",{},image,False),part)
                hashes.add(part)
            elif isinstance(d,avb.AvbHashtreeDescriptor):
                missing.add(d.partition_name)
    check(len(keys)==3 and len(hashes)==5 and len(missing)==8,"coverage")
    print("PASS signatures=4 chained-keys=3 boot-content=5")
    print("NOT TESTED hardware root of trust, rollback state, installed A init_boot, full data:",*sorted(missing))

if __name__=="__main__":
    run()
