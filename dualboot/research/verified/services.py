# SPDX-License-Identifier: MIT
"""Select early boot services, their configuration and standard libraries."""
from pathlib import Path
import sys
import stat
sys.path.insert(0,str(Path(__file__).resolve().parent))
from files import scan

def select(img,unused):
    outputs=[]
    for path in ('bin','bin/hw','etc','etc/selinux','etc/security','etc/vintf','etc/vintf/manifest',
                 'etc/ueventd','etc/modules','lib64','lib64/hw','lib64/vndk-sp','etc/init/hw'):
        nid=img.root
        for item in path.split('/'):
            nid=img.directory(nid).get(item)
            if nid is None or not stat.S_ISDIR(img.inode(nid)[1]):break
        if nid is None or not stat.S_ISDIR(img.inode(nid)[1]):continue
        for name,child in sorted(img.directory(nid).items()):
            if name in ('.','..'): continue
            if path.startswith('bin'):
                if not name.startswith(('init','vendor.qti.hardware.boot','android.hardware.boot',
                                'android.hardware.health','android.hardware.power','android.hardware.configstore',
                                'boringssl_self_test','vndservice','vndk','fsck','e2fsck','check','log','storaged',
                                'get','set','mount','health','mkdir','restorecon','qseecom','wait_for','hwservice',
                                'property','early','start','thermal','qti_init','hw_health','tombstone','ueventd',
                                'ssr','cnss','devmapper','modprobe','mksh','toybox','toolbox','service','debuggerd',
                                'make_ext4fs','ip','sh','install','vold','bootstrap')):
                    continue
            elif path.startswith('lib64'):
                if not name.startswith(('libbase','libboot','libqti_boot','libc++','libcrypto','libssl','libexpat',
                                'libfs','libavb','libhardware','libbinder','libutils','libion.','libprocessgroup',
                                'libprotobuf','libicu','libunwind','libsqlite','libxml','libsysutils','liblz','libcap.',
                                'libnl','libselinux','libnetd','liblog','libzip','libz.','libzstd','libgpt','liblp.',
                                'libhidl','libsel','libpcre','libvnd','libhealth','libdm.','libproc','libpackagelist',
                                'libcutils','libfmt','libtinyxml','libqti-utils','libbacktrace','libext2',
                                'android.hardware.boot','android.hardware.health','android.hardware.power',
                                'android.hardware.configstore','android.hidl','libjson','libmodprobe')):
                    continue
            elif not name.endswith(('.prop','.rc','.xml','.txt','.json','.conf','.policy','.cil','.sha256')):
                continue
            _,mode,size,_,_,kind=img.inode(child)
            if stat.S_ISREG(mode) and 0<size<=8<<20:
                outputs.append((path+'/'+name,size,child))
    return outputs

if __name__=='__main__':
    scan(selector=select,output='services.json')
