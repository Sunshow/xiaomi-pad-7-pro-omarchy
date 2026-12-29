# SPDX-License-Identifier: MIT
"""QEMU only: replay the diagnostic copy's bootconfig with the stock init.

Reuse the measured 29-line synthetic layout, the real field builder, and all
normal stock verification. Adapt just the synthetic controller to PCI. Do
not transfer the other command-line options from the full host libavb run.
"""
from pathlib import Path
import struct
from hashlib import sha256


def inputs(rd,payload,pack):
    from contract import fixed,check,replace,ROOT,PREFIX
    test=fixed(ROOT/'synthetic.rd','c22ff8e85c3fbefe5461a1507aea032697bb7c87406137d12993248fa114adfa')
    check(test[:-885]==rd[:-885] and test[-885:-21].count(b'androidboot.')==29,'synthetic layout')
    body=replace(test[-885:-21],b'androidboot.slot_suffix=_b\n',b'androidboot.slot_suffix=_a\n')
    body=replace(body,b'boot_devices=soc/1d84000.ufshc\n',b'boot_devices=4010000000.pcie\n\n\n')
    verified=payload[-209:-53]
    cfg=body+b'\n'+verified+b'\0'
    keys=[s.split(b'=',1)[0] for s in cfg.splitlines() if b'=' in s]
    check(len(cfg)==1022 and len(keys)==len(set(keys))==32 and b'androidboot.veritymode' not in keys
          and [s for s in keys if b'vbmeta' in s]==[b'androidboot.vbmeta.'+f for f in (b'hash_alg',b'size',b'digest')]
          and b'androidboot.verifiedbootstate=orange\n' in cfg,'unexpected keys')
    short=pack[:PREFIX]+pack[-12928:]
    check(sha256(short[-12928:]).hexdigest()=='a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3',
          'metadata')
    expected=payload[:-799]+cfg+struct.pack('<II',len(cfg),sum(cfg))+b'#BOOTCONFIG\n'
    print('QEMU only, expected 32 fields, stock generic, test modules, fixture PCI',len(expected),sha256(expected).hexdigest())
    return test,expected,short


def source():
    from contract import fixed,ROOT,replace
    real=fixed(ROOT/'diagnostic.inc','e01698b06814faa052c58bb8ead5b5be2fc457237215c60154b12e15c204145e').decode()
    vm=fixed(ROOT/'measured.inc','560b9829639dee37467b213de62d3eca0a0a0e5f119ad10da305ef0f9920c59e').decode()
    real=real.split('    // No Android init,')[0]
    real=replace(real,'signed44, sizeof(signed44)','init37+P, 12928')
    return vm.split('    enum { V=')[0]+r'''
    enum { V=20026575, G=2307770, P=359022, EXTRA=2374, TRAILER=1042 };
    _Static_assert(INIT37==P+12928,"metadata only");
    _Static_assert(P+G+EXTRA+TRAILER < NBYTES,"space");
    const uint64_t size=P+G+EXTRA+TRAILER;
'''+real+r'''
    // Port the already checked synthetic output to the lab PCI bridge.
    // Keep the body length unchanged. Only the virtual guest uses this.
    uint8_t tail[TRAILER];
    memcpy(tail,next,TRAILER);
    static const char path[]="androidboot.boot_devices=";
    unsigned changed=0;
    for (unsigned i=0;i+sizeof(path)+17<BODY;i++) {
        if (memcmp(tail+i,path,sizeof(path)-1)) continue;
        uint8_t *v=tail+i+sizeof(path)-1;
        if (memcmp(v,"soc/1d84000.ufshc\n",18)) return 15;
        memcpy(v,"4010000000.pcie\n\n",17);
        changed++;
    }
    if (changed!=1) return 15;
    unsigned s=0;
    for (unsigned i=0;i<BODY;i++) s+=tail[i];
    for (unsigned i=0;i<4;i++) tail[BODY+4+i]=(uint8_t)(s>>(8*i));
'''+vm[vm.index('    if (fdt_path_offset(dt,'):]
