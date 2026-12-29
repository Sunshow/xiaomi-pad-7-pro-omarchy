# SPDX-License-Identifier: MIT
"""Inventory reads, flushes, writes and discards on one virtual namespace.

Only the metadata partition may receive writes. Never infer that a request
was committed to physical storage. Unknown operations fail the assertion.
"""
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from requests import CMD, READ, layout, check, account

WRITE = re.compile(r"pci_nvme_io_cmd cid (\d+) nsid 0x1 sqid (\d+) opc 0x1 opname 'NVME_NVM_CMD_WRITE'")
DATA = re.compile(r"pci_nvme_write cid (\d+) opname 'NVME_NVM_CMD_WRITE' nsid 1 nlb (\d+) count (\d+) lba (0x[0-9a-f]+)")
FLUSH = re.compile(r"pci_nvme_io_cmd cid (\d+) nsid 0x1 sqid (\d+) opc 0x0 opname 'NVME_NVM_CMD_FLUSH'")
DSM = re.compile(r"pci_nvme_io_cmd cid (\d+) nsid 0x1 sqid (\d+) opc 0x9 opname 'NVME_NVM_CMD_DSM'")
RANGES = re.compile(r"pci_nvme_dsm nr ([1-9][0-9]{0,2}) attr 0x4")
DISCARD = re.compile(r"pci_nvme_dsm_deallocate slba (\d+) nlb (\d+)")

def inventory(lines, *, bus=False):
    (_,start,end,_),=[row for row in layout(True)[0] if row[0]=='metadata']
    misc=[]
    if bus:
        from virtual_bus import FIRST,LEN
    reads=[]
    writes=[]
    discards=[]
    flushes=pos=commands=0
    while pos<len(lines):
        check(pos+2<=len(lines),'incomplete controller trace')
        commands+=1
        cmd,event=lines[pos:pos+2]
        if command:=CMD.fullmatch(cmd):
            read=READ.fullmatch(event)
            check(read and command[1]==read[1],'read event')
            n,size,x=int(read[2]),int(read[3]),int(read[4],16)
            if bus and FIRST<=x<FIRST+LEN:
                check(n>0 and n*4096==size and x+n<=FIRST+LEN, 'misc read range')
                misc.append((x-FIRST,n))
            else:
                reads.extend((cmd,event))
        elif FLUSH.fullmatch(cmd):
            check(event=='pci_nvme_flush_ns nsid 0x1','flush event')
            flushes+=1
        elif DSM.fullmatch(cmd):
            header=RANGES.fullmatch(event)
            check(header and int(header[1])<=256,'unsupported DSM header')
            count=int(header[1])
            check(pos+2+count<=len(lines),'short DSM list')
            entries=[]
            for row in lines[pos+2:pos+2+count]:
                item=DISCARD.fullmatch(row)
                check(item,'missing deallocation record')
                x,n=map(int,item.groups())
                check(n>0 and start<=x<=x+n-1<=end,'discard outside temporary metadata')
                entries.append((x-start,n))
            discards.append((commands,tuple(entries)))
            pos+=count
        else:
            w=WRITE.fullmatch(cmd)
            e=DATA.fullmatch(event)
            check(w and e and w[1]==e[1],'unrecognized operation at line '+str(pos+1))
            n,size,x=int(e[2]),int(e[3]),int(e[4],16)
            check(n>0 and size==n*4096 and start<=x<=x+n-1<=end,
                  'unexpected write outside temporary metadata or wrong size at line '+str(pos+1))
            writes.append((commands,x-start,n))
        pos+=2
    n,size,types=account(reads)
    if misc:
        n+=len(misc)
        size+=sum(count*4096 for _,count in misc)
        types['misc']=len(misc)
    check(commands==n+len(writes)+flushes+len(discards) and
          len(lines)==2*commands+sum(len(seq) for _,seq in discards),'accounting')
    return n,size,types,writes,flushes,discards

def test(lines, *, bus=False):
    # Fabricated writes at the exact metadata boundaries exercise the monitor.
    _,start,end,_=next(x for x in layout(True)[0] if x[0]=='metadata')
    def request(x,n=1):
        return ["pci_nvme_io_cmd cid 77 nsid 0x1 sqid 1 opc 0x1 opname 'NVME_NVM_CMD_WRITE'",
                f"pci_nvme_write cid 77 opname 'NVME_NVM_CMD_WRITE' nsid 1 nlb {n} count {n*4096} lba {x:#x}"]
    def trim(x=start,y=end,length=1,nr=2,attr=4):
        return ["pci_nvme_io_cmd cid 99 nsid 0x1 sqid 2 opc 0x9 opname 'NVME_NVM_CMD_DSM'",
                f"pci_nvme_dsm nr {nr} attr {attr:#x}",
                f"pci_nvme_dsm_deallocate slba {x} nlb 1",
                f"pci_nvme_dsm_deallocate slba {y} nlb {length}"]
    def inspect(data):
        return inventory(data,bus=bus)
    n,size,types,writes,flushes,discards=inspect(lines)
    count=n+len(writes)+flushes+len(discards)
    _,_,_,changed,_,ds=inspect(lines+request(start)+trim()+request(end))
    check(changed==writes+[(count+1,0,1),(count+3,end-start,1)] and
          ds==discards+[(count+2,((0,1),(end-start,1)))],'boundary or command index')
    faults=(request(1),request(start-1,2),request(end,2),request(end+1),
                  request(start,0),request(start)[:1],list(reversed(request(start))),
                  ['pci_nvme_dsm','pci_nvme_dsm_deallocate'],trim(start-1),
                  trim(y=end+1),trim(length=2),trim(length=0),trim(nr=0),trim(nr=1),
                  trim(nr=3),trim(nr=257),trim(attr=1),trim()[:-1],trim()[1:],
                  trim()[:2]+request(start),trim()+trim()[2:],
                  [request(start)[0],request(start)[1].replace('WRITE','COPY')])
    if bus:
        from virtual_bus import FIRST,LEN
        faults+= (request(FIRST),trim(y=FIRST),[
            "pci_nvme_io_cmd cid 17 nsid 0x1 sqid 1 opc 0x2 opname 'NVME_NVM_CMD_READ'",
            f"pci_nvme_read cid 17 nsid 1 nlb 2 count 8192 lba {FIRST+LEN-1:#x}"])
    for fault in faults:
        try:inspect(lines+fault)
        except ValueError:continue
        raise AssertionError('unreported operation')
    print('PASS write / discard boundaries and numbering, invalid controls',len(faults))
    print('observed reads',n,'bytes',size,types)
    print('observed flushes',flushes,'metadata writes',len(writes),
          'bytes',sum(n*4096 for _,_,n in writes),'first (command, relative page, count)',writes[:1])
    print('observed commands',count,'metadata discard commands',len(discards),
          'first (command, ranges of relative pages)',discards[:1])

if __name__=='__main__':
    for filename in sys.argv[1:]:
        print(Path(filename).name)
        test(Path(filename).read_text().splitlines(),bus=Path(filename).name=='bus.trace')
