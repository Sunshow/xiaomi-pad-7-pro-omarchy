# SPDX-License-Identifier: MIT
"""Verify three local file samples against the GKI's EROFS reader; never execute them."""
from pathlib import Path
import sys
from hashlib import sha256
import json
import base64
import struct

root = Path.cwd()
if not (root.name=="probe" and root.parent.name.startswith("bundle-m40.") and
        Path("/tmp") in root.parents and Path("/.dockerenv").is_file() and __debug__):
    raise SystemExit("private virtual lab only")

def fixed(name, digest):
    path = Path(name)
    data = path.read_bytes()
    if path.is_symlink() or sha256(data).hexdigest()!=digest:
        raise ValueError(name)
    return data

def once(s, old, replacement):
    if s.count(old)!=1:
        raise ValueError(old)
    return s.replace(old, replacement)

meta = json.loads(fixed("../system/paths.json", "75342eef530cf7fe26c94d051903042f9681cce45b663066b734f99708fef496"))
ranges = json.loads(fixed("../system/ranges.json", "21994aa8a633bd77c334fb77baba773afe420587fcbed310b2306e4288abfa22"))
payload = json.loads(fixed("../system/selected.json", "61d76e26976e674119f8ae2c432784fca71a0fe61977bfaa22527349fa7dd796"))
pins = {
    "update_engine": "996857d24de609d96fdb070246ac3fbc7835bcde383503ff669879d29e4e6832",
    "update_verifier": "4d28a2a11f756b9ec32db183d3a4b43a80b08b6e0b67c55c414d028965104ad9",
    "vold": "5aa1a2e529f53bdc5a2e23f34903f6ca672ccb0fc8aed119dde6b4b3063d17ff",
}
assert meta["files"].keys()==ranges.keys()==payload.keys()=={"system/bin/"+n for n in pins}
assert meta["size"]==847466496
blocks = {int(i)*4096:base64.b64decode(v, validate=True) for i,v in meta["pages"].items()}
assert len(blocks)==7
samples = []
for name, digest in pins.items():
    path = "system/bin/"+name
    image = fixed("../system/elf/system__bin__"+name, digest)
    assert len(image)==meta["files"][path][1] and len(payload[path])==len(ranges[path])
    samples.append((name,0o100400,image,0,0))
    for (off,n,_),b in zip(ranges[path],payload[path]):
        assert off not in blocks and n==4096
        blocks[off] = base64.b64decode(b, validate=True)
assert len(blocks)==730
assert all(0<=off<=meta["size"]-4096 and not off%4096 and len(v)==4096 for off,v in blocks.items())
assert blocks[206324*4096]==Path("tree/inodes.bin").read_bytes()
records = b"".join(struct.pack("<Q",off)+data for off,data in sorted(blocks.items()) if off not in {0,206324*4096})
samples.append(("records",0o100400,records,0,0))

source = fixed("tree/tree.py", "0d49b1418c047782a26bf95254fb6d871c7fe8076ff91446f388507ad826e90c").decode()
# Re-use the pinned guard, normal path, flags, teardown and host assertions.
source = once(source, "for case, bad in ((\"normal\",set()), (\"swap\",{1,2}), (\"alias\",{3}), (\"missing\",{8})):",
              "content.extend(samples)\nfor case, bad in [(\"normal\",set())]:")
source = once(source, '(out/"vm.cc").write_text(code)', r'''code = once(code,"    int extra=open",add_pages+"\n    int extra=open")
fragment = (out/"tree.cc").read_text()
(out/"tree.cc").write_text(once(fragment, "    if(bound) CHECK(!umount", compare+"\n    if(bound) CHECK(!umount"))
(out/"vm.cc").write_text(code)''')
source = once(source, '    print("PASS", case, result)', '''    assert blocks[0]==images["system_a"][:4096]
    lines = [line for line in log.splitlines() if line.startswith("FILE ")]
    assert lines==["FILE "+n+" "+str(meta["files"]["system/bin/"+n][1])+" match" for n in pins]
    assert "I/O error" not in log
    print(*lines,sep="\\n")
    print("PASS",case,result)''')

add_pages = r'''
    int records=open("/records",O_RDONLY|O_NOFOLLOW);
    CHECK(records>=0);
    U last=0;
    for(int i=0;i<728;++i) {
        U off=0;
        CHECK(read(records,&off,8)==8 && off>last && off<=847466496-4096 && !(off%4096));
        CHECK(read(records,page,4096)==4096);
        CHECK(pwrite(f,page,4096,6527385600ULL+off)==4096);
        last=off;
    }
    CHECK(!read(records,page,1) && !close(records));
'''
compare = r'''
    CHECK(!mismatch && identities==103 && directory_device("/tree/system/bin")==system);
    const char *files[]={"update_engine","update_verifier","vold"};
    for(auto name:files) {
        char path[128], actual[4096], reference[4096];
        snprintf(path,sizeof(path),"/tree/system/bin/%s",name);
        int a=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        snprintf(path,sizeof(path),"/%s",name);
        int b=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        struct stat sa,sb;
        CHECK(a>=0 && b>=0 && !fstat(a,&sa) && !fstat(b,&sb) && sa.st_dev==system);
        CHECK(S_ISREG(sa.st_mode) && S_ISREG(sb.st_mode) && !(sb.st_mode&0111));
        CHECK(sa.st_size==sb.st_size && sa.st_size>0 && sa.st_size<=8388608);
        for(off_t pos=0;pos<sa.st_size;pos+=4096) {
            ssize_t len=sa.st_size-pos<4096?sa.st_size-pos:4096;
            CHECK(read(a,actual,len)==len && read(b,reference,len)==len && !memcmp(actual,reference,len));
        }
        CHECK(!read(a,actual,1) && !read(b,reference,1) && !close(a) && !close(b));
        dprintf(1,"FILE %s %lld match\n",name,(long long)sa.st_size);
    }
'''
exec(compile(source,"tree-check","exec"))
