# SPDX-License-Identifier: MIT
"""Metadata-only FAT16 range check for the two known muyu firmware volumes.

The caller supplies a bounded read function. No name or payload is returned.
Do not infer a safe writable volume from the locations of existing entries.
"""
import struct

def check(ok,why):
    if not ok:
        raise ValueError(why)

def inspect_fat(read,limit):
    check(limit in (4194304,211812352),"unexpected system partition")
    def get(off,n):
        check(0<=off<off+n<=limit and n<=1<<20,"read bounds")
        data=read(off,n)
        check(len(data)==n,"short read")
        return data
    def u16(b,k):return struct.unpack_from("<H",b,k)[0]
    def u32(b,k):return struct.unpack_from("<I",b,k)[0]
    h=get(0,512)
    bps,unit,reserved,count,root,short=struct.unpack_from("<HBHBHH",h,11)
    size=short or u32(h,32)
    per=u16(h,22)
    check(h[510:512]==b"\x55\xaa" and bps in (512,1024,2048,4096) and
          0<unit<=128 and unit&(unit-1)==0 and count==2 and reserved and root and per,"BPB")
    start=(reserved+count*per)*bps
    payload=start+((root*32+bps-1)//bps)*bps
    stride=unit*bps
    clusters=(size*bps-payload)//stride
    check(4085<=clusters<65525 and 2*(clusters+2)<=per*bps,"FAT16")
    if size*bps>limit:
        check((limit,bps,unit,reserved,per,root,size)==(4194304,4096,4,1,3,512,16384),"unexpected declaration")
    fat=get(reserved*bps,per*bps)
    check(fat==get((reserved+per)*bps,per*bps),"table mismatch")
    check(u16(fat,0)==0xff00+h[21] and u16(fat,2)==0xffff and not h[37]&1,"volume flags")
    entries=struct.unpack_from("<"+"H"*(clusters+2),fat)
    active={i for i in range(2,clusters+2) if entries[i]}
    cap=(limit-payload)//stride
    check(active and max(active)<cap+2,"allocated beyond partition")
    check(all(entries[i]>=0xfff8 or entries[i] in active for i in active),"unallocated target")
    visited=set()
    def chain(k):
        result=[]
        while k<0xfff8:
            check(k in active and k not in visited,"bad, duplicate or cyclic chain")
            visited.add(k)
            result.append(k)
            k=entries[k]
        return result
    def page(k):return payload+(k-2)*stride
    todo=[(0,0,[get(start,root*32)])]
    files=directories=parent_mismatch=0
    while todo:
        here,up,blocks=todo.pop()
        done=False
        for data in blocks:
            for pos in range(0,len(data),32):
                rec=data[pos:pos+32]
                if rec[0]==0:
                    done=True
                    break
                if rec[0]==0xe5 or rec[11]==0x0f or rec[11]&8:continue
                key=u16(rec,26)
                n=u32(rec,28)
                isdir=bool(rec[11]&16)
                if rec[:11] in (b".          ",b"..         "):
                    check(isdir and here and not n,"directory link")
                    if rec[1]==32:
                        check(key==here,"invalid self")
                    elif key!=up:
                        # Never follow dot-dot. Report a zero link to root separately.
                        check(key==0 and up!=0,"unexpected parent target")
                        parent_mismatch+=1
                    continue
                if not isdir and not n:
                    check(key==0,"nonempty zero-length file")
                    files+=1
                    continue
                check(2<=key<0xfff8,"invalid cluster")
                parts=chain(key)
                if isdir:
                    check(n==0 and 0<len(parts)<=32,"directory bound")
                    todo.append((key,here,[get(page(k),stride) for k in parts]))
                    directories+=1
                else:
                    check((len(parts)-1)*stride<n<=len(parts)*stride,"file length")
                    files+=1
            if done:break
    check(visited==active,"unreferenced allocated clusters")
    return dict(declared=size*bps,physical=limit,allocated=len(active),end=page(max(visited))+stride,
                directories=directories,files=files,parent_mismatch=parent_mismatch,
                geometry_matches=size*bps==limit)
