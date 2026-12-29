# SPDX-License-Identifier: MIT
"""Select the factory runtime for an isolated, throwaway ARM64 component test."""
import ctypes as C
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from io import BytesIO
import os

ROOT=Path(__file__).resolve().parent
STOCK=ROOT.parent/'verified'
def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def pin(path,expected):
    p=Path(path).resolve(strict=True)
    require(p.is_file(),'regular file')
    h=sha256()
    with p.open('rb') as src:
        while block:=src.read(1<<20):
            h.update(block)
    require(h.hexdigest()==expected,path)
    return p

def isolated():
    os.umask(0o077)
    require(ROOT==Path.cwd() and ROOT.name=='client' and
            re.fullmatch(r'/tmp/m15-placement\.[a-zA-Z0-9]+/bundle-m43\.[a-zA-Z0-9]+/client',str(ROOT))
            and Path('/.dockerenv').is_file() and len(Path('/proc/net/route').read_text().splitlines())==1
            and Path('/sys/class/net/lo/flags').is_file()
            and not any(int((p/'flags').read_text(),0)&1 for p in Path('/sys/class/net').iterdir()
                        if p.is_dir() and p.name!='lo')
            and not any(Path('/dev').glob('sd*')) and not any(Path('/dev').glob('nvme*')),
            'private lab only')

def tool(path,argv):
    return subprocess.run([path,*argv],stdin=subprocess.DEVNULL,capture_output=True,
                          text=True,check=True,timeout=20).stdout

def unpack(fs,path):
    """Read data extents at known paths. No image mounts on the host."""
    meta=tool(dump,['-e','--path='+path,fs])
    m=re.search(r'Size: (\d+).*regular file',meta)
    require(m and 0<int(m[1])<80<<20,path)
    length=int(m[1])
    data=bytearray()
    rows=re.findall(r'^\s*(\d+):\s*(\d+)\.\.\s*(\d+)\s*\|\s*(\d+)\s*:\s*(\d+)\.\.\s*(\d+)\s*\|\s*(\d+)',meta,re.M)
    with fs.open('rb') as f:
        for j,row in enumerate(rows):
            i,a,b,n,x,y,size=map(int,row)
            require(i==j and len(data)==a and b-a==n and y-x==size and
                    0<size<=4<<20 and 0<n<=16<<20 and 0<=x<y<=fs.stat().st_size,'extent')
            f.seek(x)
            block=f.read(size)
            if size==n or (n<size and not any(block[n:])):
                data+=block[:n]
            else:
                comp=block.lstrip(b'\0')
                target=C.create_string_buffer(n)
                require(lz(comp,target,len(comp),n)==n,(path,j,n,size))
                data+=target.raw
    require(len(data)>=length and len(data)-length<4096 and not any(data[length:]),path)
    return bytes(data[:length])

def elf(data,name):
    require(data[:6]==b'\x7fELF\x02\x01' and data[18:20]==b'\xb7\x00',name)
    f=output/name
    with f.open('xb') as dst:dst.write(data)
    print(sha256(data).hexdigest(),name,len(data))
    return re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',tool(readelf,['-d',f]))

def ls(fs,d):
    return set(re.findall(r'^\s*\d+\s+1\s+(\S+)$',tool(dump,['--ls','--path='+d,fs]),re.M))

def choose(service=False):
    global dump,lz,readelf,output
    isolated()
    dump=pin(STOCK/'dump.erofs','d18484b7fa091df47b999e4ab0ba50169e4696f3bec3566c3621e80cb0e3f540')
    readelf=pin('/usr/bin/readelf','dc3017bf9b9e5714db73bae11490ad87925fec05fbc8372f832244b9cf813511')
    decoder=pin('/usr/lib/aarch64-linux-gnu/liblz4.so.1','d1482a2f74152881d8b83708fedae7bca039f5608024f1178dc21a17df9887a7')
    lz=C.CDLL(str(decoder)).LZ4_decompress_safe
    lz.argtypes=(C.c_char_p,C.c_void_p,C.c_int,C.c_int)
    lz.restype=C.c_int
    system=pin(STOCK/'signed-system.bin','2178b91fbae3d33ce0dce943ba710c95795d75b460fe674b78fe4af5bb711486')
    vendor=pin(STOCK/'vendor.signed','fd9640f1eb9c051405b9382c06b5d44cb00c3884db723ceeada748c21723d1a6')
    ext=pin(STOCK/'system_ext.signed','33ad819baa0108408b9b2b5fad9b2f021890f9716281ab13d507cb771efce74a')
    debug=pin('/usr/sbin/debugfs','cf07372be2ea692e6b137b7175600232102a8676854eca189db42c903ff9d9c1')
    output=Path('service' if service else 'runtime')
    output.mkdir()
    apex=unpack(ext,'/apex/com.android.vndk.v34.apex')
    print('VNDK34',len(apex),sha256(apex).hexdigest())
    with TemporaryDirectory(dir=ROOT) as tmp:
        payload=Path(tmp)/'vndk'
        with ZipFile(BytesIO(apex)) as z:
            info=z.getinfo('apex_payload.img')
            require(info.file_size<=96<<20,'APEX payload size')
            payload.write_bytes(z.read(info))
        parts=[(system,'/system/lib64/bootstrap'),(vendor,'/lib64'),(system,'/system/lib64')]
        dirs=[ls(f,d) for f,d in parts]
        with payload.open('rb') as f:
            f.seek(1024)
            erofs=f.read(4)==bytes.fromhex('e2e1f5e0')
        if erofs:
            vndk=ls(payload,'/lib64')
        else:
            vndk={s.split('/')[5] for s in tool(debug,['-R','ls -p /lib64',payload]).splitlines()
                  if s.startswith('/') and s.count('/')>=6}
        require('libbase.so' in vndk,'VNDK directory')
        queue=['libboot_control_qti.so','libc.so','libdl.so']
        queue+=elf(unpack(system,'/system/bin/bootstrap/linker64'),'linker64')
        if service:
            name='android.hardware.boot-service.qti'
            queue+=elf(unpack(vendor,'/bin/hw/'+name),name)
            pin(output/name,'f486dc1a38d01114f7c2ac3a3a607c0d496d10f0869f3095fd19f40ec898e49e')
        while queue:
            n=queue.pop(0)
            require(re.fullmatch(r'[\w.+@-]+\.so',n) and n[0]!='.','ELF soname')
            if (output/n).exists():continue
            if n in dirs[0] or n in dirs[1]:
                f,d=parts[0 if n in dirs[0] else 1]
                data=unpack(f,d+'/'+n)
            # This standalone component has one linker namespace. The stock
            # system liblog depends on the system libc++ verbose_abort ABI.
            elif n in vndk and n!='libc++.so' and not (service and n in dirs[2]):
                if erofs:
                    data=unpack(payload,'/lib64/'+n)
                else:
                    fn=Path(tmp)/n
                    tool(debug,['-R','dump /lib64/'+n+' '+str(fn),payload])
                    data=fn.read_bytes()
            else:
                require(n in dirs[2],n)
                data=unpack(system,'/system/lib64/'+n)
            queue+=elf(data,n)
    pin(output/'libboot_control_qti.so','4b3824f933f1525ef87b4819d121ea790f7466c1bdede5d7c96e5a413fa2b01d')
    pin(output/'librecovery_updater.so','fe99fab5bc71424c28f14304b8540d3b13ed1e40a50553a293b5002121e7fa6c')
    print('PASS runtime files',len(list(output.iterdir())))

if __name__=='__main__':choose()
