# SPDX-License-Identifier: MIT
"""Match candidate names against factory file contexts as strings only.

No device creation, policy loading or permission changes. The general
libselinux file backend is an offline comparison, not an Android AVC result.
"""
import ctypes as c
import hashlib
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import ROOT, BLOCK, check, manifest, read
from files import get, location, Index

def pin(data,digest):
    check(hashlib.sha256(data).hexdigest()==digest,'file context digest')
    return data

def library(name,digest):
    path=Path('/usr/lib/aarch64-linux-gnu')/name
    pin(path.read_bytes(),digest)
    return c.CDLL(str(path),use_errno=True)

def rules():
    lz=library('liblz4.so.1','d1482a2f74152881d8b83708fedae7bca039f5608024f1178dc21a17df9887a7')
    decode=lz.LZ4_decompress_safe
    decode.argtypes=(c.c_char_p,c.c_void_p,c.c_int,c.c_int)
    decode.restype=c.c_int
    def compressed(path,offset,widths,digest):
        data=b''
        with Path(path).open('rb') as f:
            f.seek(offset)
            for width in widths:
                src=f.read(BLOCK).lstrip(b'\0')
                buf=c.create_string_buffer(width)
                check(decode(src,buf,len(src),width)==width,'compressed block')
                data+=buf.raw
        return pin(data,digest)
    plat=compressed('signed-system.bin',714215424,(14381,17358,14670),
                    '6987869931ce8b6d748b6cce223266d384094c860a5eae4852dc5ea8c1050968')
    ext=compressed('system_ext.signed',369557504,(13512,),
                   'cd289fc03f354bd51729ef17af277ac6d01bc15b25a9b4fee63a3b9233d1c803')
    vendor=compressed('vendor.signed',930586624,(22818,25636,19620,30618,17755,16664),
                      '9db60eff97120c4d1bc1afd9496e817f466bb1ba1c8485999c377e4d89d1fa8c')
    t=manifest(Path('coverage.json').read_bytes())
    pages=get(t)
    for k,size in [('product',828),('odm',0)]:
        e=t[k]
        img=Index(lambda a,n:pages[location(e,a//BLOCK)],e['length'])
        node=img.root
        for item in ('etc','selinux',k+'_file_contexts'):
            node=img.directory(node)[item]
        inode=img.inode(node)
        check(stat.S_ISREG(inode[1]) and inode[2]==size,'catalog identity')
    page,skip=divmod(4921255736,BLOCK)
    product=pin(pages[location(t['product'],page)][skip:skip+828],
                '82e3bf19e9e9a1d94306ea9c9faaca07fc2654922d21822f77dff56f4032bee3')
    return b'\n'.join((plat,ext,product,vendor,b''))

class Option(c.Structure):
    _fields_=[('type',c.c_int),('value',c.c_char_p)]

def compare():
    lib=library('libselinux.so.1','bc36fbbc9f066f882948ba3429f272cc75840a096e0a3e3461c3badaed18c5ba')
    chars=c.POINTER(c.c_char_p)
    lib.selabel_open.argtypes=(c.c_uint,c.POINTER(Option),c.c_uint)
    lib.selabel_open.restype=c.c_void_p
    lib.selabel_close.argtypes=(c.c_void_p,)
    lib.selabel_close.restype=None
    lib.selabel_lookup_best_match_raw.argtypes=(c.c_void_p,chars,c.c_char_p,chars,c.c_int)
    lib.selabel_lookup_best_match_raw.restype=c.c_int
    lib.freecon.argtypes=(c.c_char_p,)
    lib.freecon.restype=None
    layout=read('../probe/layout.h','89b94203ee67a67e5683b4fba134b8f62d37ae3337967a0405bd912a6fd80c78')
    with TemporaryDirectory(dir=ROOT) as d:
        p=Path(d)/'file_contexts'
        p.write_bytes(rules())
        # SELABEL_CTX_FILE, SELABEL_OPT_PATH, libselinux 3.5
        h=lib.selabel_open(0,c.byref(Option(3,bytes(p))),1)
        check(h,'open rule set')
        def label(node,links):
            names=(c.c_char_p*(len(links)+1))(*(x.encode() for x in links),None)
            result=c.c_char_p()
            rc=lib.selabel_lookup_best_match_raw(h,c.byref(result),node.encode(),names,stat.S_IFBLK|0o600)
            check(rc==0 and result.value,'lookup '+node)
            try:
                return result.value.decode()
            finally:
                lib.freecon(result)
        try:
            for key,lun,index,virt in [('misc',0,12,17),('metadata',0,21,15),
                                       ('boot_a',4,11,1),('boot_b',4,39,8)]:
                check(('{' + str(lun)+','+str(index)+',"'+key+'"}').encode() in layout,'layout')
                for model,host,device in [('virtual','4010000000.pcie','nvme0n1p'+str(virt)),
                        ('physical-name','1d84000.ufshc','sd'+'abcde'[lun]+str(index))]:
                    platform='/dev/block/platform/soc/'+host
                    links=[platform+'/by-name/'+key,'/dev/block/by-name/'+key,platform+'/'+device]
                    value=label('/dev/block/'+device,links)
                    prefix='' if model=='virtual' else key.split('_')[0]+'_'
                    check(value=='u:object_r:'+prefix+'block_device:s0','unexpected type')
                    print(model,key,value)
        finally:
            lib.selabel_close(h)

if __name__=='__main__':
    compare()
