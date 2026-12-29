# SPDX-License-Identifier: MIT
"""Test-only trace accounting, independent of the backing disk snapshot."""
from pathlib import Path
from collections import Counter
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'firststage'))
from volumes import check,layout,table

CMD = re.compile(r"pci_nvme_io_cmd cid (\d+) nsid 0x1 sqid (\d+) opc 0x2 opname 'NVME_NVM_CMD_READ'")
READ = re.compile(r"pci_nvme_read cid (\d+) nsid 1 nlb (\d+) count (\d+) lba (0x[0-9a-f]+)")

def account(lines):
    rows,last=layout(True)
    check(len(lines)%2==0 and len(lines)>600,"controller trace incomplete")
    total=0
    intervals=Counter()
    for i in range(0,len(lines),2):
        cmd=CMD.fullmatch(lines[i])
        event=READ.fullmatch(lines[i+1])
        check(cmd and event and cmd[1]==event[1],"non-read or unmatched command at row "+str(i+1))
        n,size,lba=int(event[2]),int(event[3]),int(event[4],16)
        check(size==4096*n and n>0 and lba+n<=last+1,'range')
        total+=size
        end=lba+n-1
        if lba<=5 and end<=5:
            k='primary'
        elif lba>=last-4:
            k='backup'
        else:
            labels=[name for name,p,q,_ in rows if p<=lba<=end<=q]
            check(len(labels)==1,'unattributed request')
            k=labels[0]
        intervals[k]+=1
    check(intervals.keys()>={'primary','backup','super','metadata','vbmeta_a','vbmeta_system_a','boot_a','recovery_a'},'coverage')
    check(not any(k.endswith('_b') for k in intervals),'B payload read')
    return len(lines)//2,total,dict(sorted(intervals.items()))

def main(path):
    data=path.read_text().splitlines()
    n,total,labels=account(data)
    print('PASS observed NVMe commands',n,'all paired reads',total,'bytes',labels)
    for faulty in [data[:-1],data[2:3]+data[1:],data+['pci_nvme_write','unexpected'],data[:2]+['pci_nvme_dsm']+data[2:]]:
        try:
            account(faulty)
        except ValueError:continue
        raise AssertionError('fault accepted')
    print('PASS truncated, unpaired, write and discard examples refused')

if __name__=='__main__':
    main(Path(sys.argv[1]))
