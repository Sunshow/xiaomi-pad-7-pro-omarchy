# SPDX-License-Identifier: MIT
"""Map the startup files used after perform_apex_config in the test guest."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from files import scan

def early(img,slot):
    import stat
    wanted=[]
    for path in ('bin','bin/hw','lib64','etc','etc/init','etc/modules','etc/vintf','etc/selinux','etc/ld.config','etc/qspa'):
        nid=img.root
        for item in path.split('/'):
            nid=img.directory(nid).get(item)
            if nid is None or not stat.S_ISDIR(img.inode(nid)[1]):break
        if nid is None or not stat.S_ISDIR(img.inode(nid)[1]):continue
        for name,child in sorted(img.directory(nid).items()):
            if name in ('.','..'):continue
            if not (path.startswith('bin') and (
                    name.startswith(('init.','android.hardware.boot','android.hardware.health','vendor.qti.hardware.boot')) or
                    name in ('sh','modprobe','toolbox','ueventd','insmod','toybox','wait_for_keymaster','hwservicemanager',
                             'vndservicemanager','qseecomd','ssr_setup','ramdump','tombstoned_vendor')) or
                    path=='lib64' and name.startswith(('android.hardware.boot','libboot','libgpt','libmodprobe','libc++',
                    'libbase.','libcutils.','libutils.','libbinder','liblog.','libext2','libprocessgroup','libhardware.',
                    'libunwindstack','libuf','libfstab','libfs_mgr','libavb','libcap.','libselinux','libqti-utils',
                    'libxml2.','libsysutils','libvndksupport','libz.','libhidlbase','libicuuc','libcrypto.','liblzma',
                    'liblz4.','libziparchive','libpcre2','libpackagelistparser','libjsoncpp','libblkid','libtinyxml2',
                    'libprotobuf-cpp','libzstd.','libprocinfo.','libdm.','liblp.','libqservice','libsync.')) or
                    path.startswith('etc') and (name.endswith(('.prop','.rc')) or name.startswith(('public.libraries','ld.config','task_profiles','cgroups','llndk','vndksp','vndkcorevariant')))):
                continue
            off,mode,n,_,_,kind=img.inode(child)
            if not stat.S_ISREG(mode) or not n:continue
            if n>(8<<20) or kind not in (0,1,2,3): raise ValueError('startup file geometry')
            wanted.append((path+'/'+name,n,child))
    return wanted

if __name__=='__main__':
    scan(selector=early,output="early.json")
