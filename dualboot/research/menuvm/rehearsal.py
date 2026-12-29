# SPDX-License-Identifier: MIT
"""QEMU-only dry run. Remove the GKI jump, then check the full 22 MB copy.
Both outcomes must unwind and allow a manual return to Omarchy.
"""
from hashlib import sha256
import struct


def inputs(rd,payload,pack):
    from contract import fixed,check,replace,ROOT
    rd44=fixed(ROOT/'synthetic.rd','c22ff8e85c3fbefe5461a1507aea032697bb7c87406137d12993248fa114adfa')
    check(rd44[:-885]==rd[:-885] and rd44[-885:-21].count(b'androidboot.')==29,'synthetic B')
    cfg=replace(rd44[-885:-21],b'androidboot.slot_suffix=_b\n',b'androidboot.slot_suffix=_a\n')
    cfg+=b'\n'+payload[-209:-53]+b'\0'
    expected=rd44[:-1042]+cfg+struct.pack('<II',len(cfg),sum(cfg))+b'#BOOTCONFIG\n'
    check(len(cfg)==1022 and len(expected)==len(rd44)==22337604 and expected[:-1042]==rd[:-1042]
          and b'androidboot.boot_devices=soc/1d84000.ufshc\n' in cfg,'unchanged UFS and archives')
    check(sha256(pack[-12928:]).hexdigest()=='a0f295b7deb5189fd12e6257eef3552d7b8751c4dc3afb41b1615465348ab9b3','metadata')
    print('Dry run full copy',len(expected),sha256(expected).hexdigest())
    return rd44,expected,pack[-12928:]


def seal(launch,payload,negative):
    from contract import fixed,check,replace,ROOT
    # An Android jump is not linked in this variant. The diagnostic copy is
    # measured with its original static, lab-only UFS parameters. Do not
    # reconfigure the virtual PCI bus or pass this archive to a kernel.
    launch=replace(launch,'#include "jump37.inc"','''#ifndef LAB43
#error No hardware target
#endif
extern int check_full_copy(const UINT8 *,UINTN);''')
    entry=launch.index('static EFI_STATUS exit37(')
    dispatch=launch.index('static EFI_STATUS storage43(')
    launch=launch[:entry]+launch[dispatch:]
    launch=replace(launch,'    status=exit37(bs,self);','''    (void)self;
    (void)map31;
    status=REPORT_ERR(check_full_copy((const UINT8 *)VM31_END,VM31_RD) ? 0x68 : 0x69);''')
    check(all(s not in launch for s in ('enter37','exit37','ExitBootServices','jump37','StartImage')),
          'transfer code in lab guard')
    body=fixed(ROOT/'diagnostic.inc','e01698b06814faa052c58bb8ead5b5be2fc457237215c60154b12e15c204145e').decode()
    body=replace(body.split('    // No Android init,')[0],'signed44, sizeof(signed44)','init37, INIT37')
    body+=r'''    // Rehearsal has no jump path. The leading bytes are still the
    // private copy that combined33() checked before editing the trailer.
    return memcmp(dst,rd,NEW_START) || !sealed37(scratch) ? 8 : 0;
}
'''
    expected=bytearray(sha256(payload).digest())
    if negative:
        expected[0]^=1  # Only the lab comparison is altered.
    digest=",".join(str(x) for x in expected)
    witness=r'''
#ifndef LAB43
#error No hardware target
#endif
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "libavb/avb_sha.h"
int check_full_copy(const uint8_t *in, size_t n) {
    static const uint8_t expected[32]={DIGEST};
    if (n!=22337604) return 0;
    _Alignas(16) AvbSHA256Ctx ctx;
    avb_sha256_init(&ctx);
    avb_sha256_update(&ctx,in,n);
    return !memcmp(avb_sha256_final(&ctx),expected,32);
}
'''.replace('DIGEST',digest)
    return body,launch,witness
