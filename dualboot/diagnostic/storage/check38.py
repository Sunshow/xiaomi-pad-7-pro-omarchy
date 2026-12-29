# SPDX-License-Identifier: MIT
"""Generate the exact EFI flow and physical-profile fixture tests."""
from efi38 import original,update,change,emit,sha256,target
pair=update(original("pair37.py","4467e9e90db4bb2c84e620d9d2162c5071c2b52c758e1ce7973eb8dc408c2fd8"))
code=target()
pair=change(pair,"980b6850f11f359fe495154ea13f6721566b82733950d7f7d005815700b3cdbc",sha256(code.encode()).hexdigest())
elf=code.replace(r'.section .rdata,\"dr\"',r'.section .rodata,\"a\"').replace(
    r'\nend_init37:',r'\n.globl end_init37\nend_init37:')
pair=change(pair,"34f2b70a9deb7fcb3ee2a669583ea1ef619ad4288c88b01e518a237fd2975820",sha256(elf.encode()).hexdigest())
pair=change(pair,'get("/soc/"+path,"status")=="disabled"','get("/soc/"+path,"status")==("okay" if path.startswith("ufshc") else "ok")')
emit("pair38.py",pair.replace("model37/","model38/"))
route=update(original("route37.py","2cfbf8d475564c711df4b1857d147d8a1f6661ea9198f62aba69e9d6e9e8945b"))
for k,v in [
    ('Path("model37")','Path("model38")'),("entry37.report","entry38.report"),
    ("f87ba6c0de1ed0cc2e6f28efdac9e4def3371f638a3a73ddf0013f9c303647f9","4bb8df7074094a6b238a074bc1a47631c72d1294f2880dfba77ce35488cacbe6"),
    ("../diskless/strip.bin","../probe/missing.bin"),
    ("6bad2c4562093eda94f18874c9a369061c938e8843afa0ce01531ae5396124ad","fb48f712b64fdef8adaf1ae4c505c3db040a4f624d521a411bc3fa548be05309"),
    ("tablet37.fat","tablet38.fat"),("machine37.fat","machine38.fat"),("cancel diskless","cancel storage"),
    ("3704","3804"),("3703","3803"),("3723","3823"),("3705","3805"),
    ("DISKLESS37 input=1 display=0","STORAGE38 input=1 display=0 code=410 index=46 providers=0 ufs=0 pages=0 errno=0"),
    ('log.count(b"DISKLESS37")','log.count(b"STORAGE38")'),('frame("success")','frame("missing")')]:
    route=change(route,k,v)
emit("route38.py",route)
