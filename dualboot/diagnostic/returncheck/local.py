# SPDX-License-Identifier: MIT
"""Generate private comparison data from the two previously verified GPT pairs."""
from pathlib import Path
from hashlib import sha256
import base64, json, re, struct, sys, zlib

def require(value, why):
    if not value:
        raise ValueError(why)

def source(filename, pin):
    p=Path(filename)
    require(p.is_file() and not p.is_symlink(),"file")
    data=p.read_bytes()
    require(sha256(data).hexdigest()==pin,"changed capture")
    return data

def main():
    labels=json.loads(source(sys.argv[1],"5e533c94d9b7ced8015ff7fb30da373a6414ec2c72b181d6d1cf5bb76b13633a"))
    record=source(sys.argv[2],"de910a1ad7b829e499226d4377265ca3e222703e7f07c9828008bdd398aff1ba")
    blobs={}
    rows=[]
    for row in record.splitlines()[1:5]:
        tag,lun,side,b=row.split()
        lun=int(lun)
        require(tag==b"table" and lun in (0,4) and side in (b"primary",b"backup"),"unexpected table")
        data=base64.b64decode(b,validate=True)
        expected={0:(61949951,61949947,64),4:(499711,499705,96)}
        last,backup,count=expected[lun]
        first=side==b"primary"
        h=bytearray(data[:92])
        c,=struct.unpack_from("<I",h,16)
        struct.pack_into("<I",h,16,0)
        require(h[:8]==b"EFI PART" and struct.unpack_from("<I",h,12)==(92,) and zlib.crc32(h)==c,"header")
        require(struct.unpack_from("<QQ",h,24)==((1,last) if first else (last,1)) and
                struct.unpack_from("<QIII",h,72)==(2 if first else backup,count,128,zlib.crc32(data[4096:]))
                and len(data)==4096+count*128,"entries")
        found=[]
        for idx in range(count):
            e=data[4096+idx*128:4096+(idx+1)*128]
            if not any(e[:16]):
                continue
            name=e[56:].decode("utf-16le").rstrip("\0")
            found.append([idx+1,name])
            if name in ("boot_a","boot_b"):
                require(lun==4 and e[54]=={"boot_a":0x72,"boot_b":0x67}[name],"boot flags")
        require(found==labels[str(lun)],"partition identity")
        blobs[lun,first]=data
    rows=["constexpr struct Label { unsigned lun, index; const char *name; } labels[]={"]
    require(len(labels)==6 and sum(map(len,labels.values()))==122,"counts")
    for lun in range(6):
        for i,name in labels[str(lun)]:
            require(0<i<128 and re.fullmatch("[A-Za-z0-9_]{1,36}",name),"label")
            rows.append('{%d,%d,"%s"},'%(lun,i,name))
    rows+=["};","constexpr struct Copy { unsigned lun, bytes; uint64_t length, header, entries; unsigned char digest[32]; } copies[]={"]
    combined=b""
    for lun in (0,4):
        require(blobs[lun,True][4096:]==blobs[lun,False][4096:],"pair")
        for first in (True,False):
            data=blobs[lun,first]
            offset=struct.unpack_from("<Q",data,24)[0]*4096
            start=struct.unpack_from("<Q",data,72)[0]*4096
            length=(61949952 if lun==0 else 499712)*4096
            rows.append("{%d,%d,%dULL,%dULL,%dULL,{%s}},"%(lun,len(data),length,offset,start,
                        ",".join(map(str,sha256(data).digest()))))
            combined+=data
    # Local simulator input stays outside both the boot archive and the repository.
    with Path(sys.argv[3]).open("x") as f:
        f.write("\n".join(rows+["};",""]))
    with Path(sys.argv[4]).open("xb") as f:
        f.write(combined)
    print("private layout",len(combined),sha256(combined).hexdigest())

if __name__=="__main__":
    main()
