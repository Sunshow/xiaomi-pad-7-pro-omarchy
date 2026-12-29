# SPDX-License-Identifier: MIT
"""Exercise the same mapping implementation in a diskless VM only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from derive import get,replace,emit
s=get("old/guest.cc","773b0aa0a756c41922d7fb3777e7ffbfb7c2e8c80c33b5a3130e9dd1f9287b07")
s=replace(s,"i<128","i<129")
s=replace(s,"i<98?4096LL*(i+1):samples[i-98].offset","i==128?6527385600ULL+206324ULL*4096:i<98?4096LL*(i+1):samples[i-98].offset")
s=replace(s,'Audit audit;','Group audit;')
s=replace(s,'access(dst,F_OK)<0 && access(dm_node,F_OK)<0 && access(mountpoint,F_OK)<0);','''access(dm_node,F_OK)<0 && access("/tree",F_OK)<0);
    for (unsigned i=0;i<8;i++)
        CHECK(access(("/dev/readcheck"+std::to_string(i)).c_str(),F_OK)<0 &&
              access(("/sys/class/block/dm-"+std::to_string(i)).c_str(),F_OK)<0);
    dprintf(1,"TOGETHER position=%u alias=%u\\n",result.position,result.alias);''')
s=replace(s,'test("interrupt") && i==5','(test("interrupt") && i==5) || (test("after") && i==8)')
emit("guest.cc",s)
s=get("old/virtual.py","c426b09492e3a89b7ceb1b87528903aad4ed3da74f92d6e2731f520cd7770d65")
s=s.replace("bundle-m40.","bundle-m41.")
s=replace(s,'assert len(data)==128*4096', '''data+=pin("inodes.bin","1670c6d840cea21965c9cff19e8326e319c01d1c3f10ed59a1b0bb37471726e1")
assert len(data)==129*4096''')
s=replace(s,'if (index==6 ||','if (index==4 ||')
s=replace(s,'"cross":534}', '"cross":534,"after":570,"holder":562,"alias":568}')
s=replace(s,'    (folder/"volumes.h").write_text(source)', '''    grp=Path("coexist.inc").read_text()
    if mode=="holder":
        grp=grp.replace("if (!holders(base,i+1))","if (i==4 || !holders(base,i+1))")
    if mode=="alias":
        grp=grp.replace("if (!exists_same(paths[3],","if (!exists_same(paths[4],")
    (folder/"coexist.inc").write_text(grp)
    (folder/"volumes.h").write_text(source)''')
s=replace(s,'    print("PASS",mode)', '''    if mode in {"normal","after"}: assert "TOGETHER position=8 alias=1" in log
    if mode=="holder": assert fields["removed"]=="5"
    if mode in {"alias","after"}: assert fields["removed"]=="8"
    print("PASS",mode)''')
emit("virtual.py",s)
