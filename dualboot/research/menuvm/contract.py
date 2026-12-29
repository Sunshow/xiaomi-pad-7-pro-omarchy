# SPDX-License-Identifier: MIT
"""QEMU-only joining test: RAM/43 EFI picker, GKI, factory init, signed A volumes.
No tablet target, block device access, host mounts or boot image output.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import os, re, struct, subprocess, sys, zlib

ROOT=Path(__file__).resolve().parent
COPY=ROOT/'bundle-m43.virtual'
LAB=COPY/'lab'
REF=COPY/'verified'
QEMU='/usr/bin/qemu-system-aarch64'
EFI='/usr/share/qemu-efi-aarch64/QEMU_EFI.fd'
GEN=2307770
VENDOR=20026575
PREFIX=359022
SOURCE=22337604

def check(ok,reason):
    if not ok:
        raise ValueError(reason)

def fixed(p,want):
    p=Path(p)
    check(p.is_file() and not p.is_symlink(),p)
    b=p.read_bytes()
    check(sha256(b).hexdigest()==want,p)
    return b

def safe():
    os.umask(0o077)
    check(ROOT==Path.cwd() and re.fullmatch(r'/tmp/m15-placement\.[A-Za-z0-9]+/bundle-m43\.[A-Za-z0-9]+/menuvm',str(ROOT))
          and Path('/.dockerenv').is_file() and len(Path('/proc/net/route').read_text().splitlines())==1
          and not any(int(f.read_text(),0)&1 for f in Path('/sys/class/net').glob('*/flags') if f.parent.name!='lo')
          and not any(Path('/dev').glob('sd*')) and not any(Path('/dev').glob('nvme*'))
          and COPY.resolve()==COPY and LAB.resolve()==LAB and REF.resolve()==REF,'isolated virtual lab required')
    fixed(QEMU,'819ec1020c52a5a951f22d3c9ef5bdddef7c0dd61c589dc0fc8edb2ba311bbb2')
    fixed(EFI,'d2d1228a664adbaed2148c2661e30c930af9bf09f03b6d5aa2a8bbc9cb5cab43')
    fixed(REF/'verify','7a641495b77761b5faf5bd63be70cff467af78bc5efc4a83ac671b96f63a5497')
    for line in fixed(ROOT/'python.sha256','a14035686f5fe910642a7d8042f892dc5ecf4114f1b2fca93d280de1ef253783').decode().splitlines():
        h,n=line.split()
        check(Path(n).name==n and n.endswith('.py'),'module')
        fixed(REF/n,h)
    sys.path[:0]=[str(ROOT),str(REF),str(LAB)]

def populate_disk(raw):
    import policy as p
    from post_pages import post_pages
    from empty import populate_empty
    from complete import add_volume
    check(raw.name=='guest.raw' and raw.parent.parent==REF and not raw.exists(),'new synthetic disk')
    table=p.manifest((REF/'coverage.json').read_bytes())
    base=p.disk(raw)
    p.add(raw,base,table)
    p.populate(raw,base)
    p.install(raw,base,p.get(table))
    for plan,pin in p.STEPS.values():
        p.install(raw,base,p.decode(table,fixed(REF/(plan.__name__+'.bin'),pin),plan))
    for name,pin in p.COMPLETE.values():
        add_volume(raw,base,name,pin)
    post=fixed(REF/'post_pages.bin','d365cff16df05eeeda47ee9fa9f362310777649d3eb40146d639c9685b0b485b')
    p.install(raw,base,p.decode(table,post,post_pages))
    populate_empty(raw)
    print('PASS test disk prepared with blank test metadata, no userdata')

def selected(raw,wd,live=False):
    from disk import run_avb
    from guest import inputs
    from ramdisk import with_heaps
    # AVB output is produced from the same virtual disk QEMU receives.
    avb=run_avb(raw)
    payload=with_heaps(raw,inputs(raw,avb,cliffs=True))
    rd=fixed(LAB/'model43/source.rd','9d80b60445106b28613e4368a917e93a980e6a36e5d16f12098d324a2cee583c')
    check(len(payload)==2669965 and len(rd)==SOURCE and payload[PREFIX:PREFIX+GEN]==rd[VENDOR:VENDOR+GEN]
          and payload[PREFIX+GEN:-799]==bytes(2374) and rd[VENDOR+GEN:-885]==bytes(2374),
          'same generic archive and exact padding')
    check(payload[-799:-20].count(b'androidboot.slot_suffix=_a\n')==1 and
          rd[-885:-20].count(b'androidboot.slot_suffix=_b\n')==1 and
          all(payload[-799:-20].splitlines().count(option)==1 for option in avb),
          'independent signed virtual boot parameters')
    codec='/project/Mu_Basecore/BaseTools/Source/C/bin/TianoCompress'
    fixed(codec,'a1f38cdba08e9de7f63b7907d676ddb3fa7855238b629635804e02b8388cfc3d')
    gki=fixed(LAB/'GKI.z','94fea6eba8152804c2ab93f7fbec44e0d81ea23198b8f1f95b679f0024f14130')
    subprocess.run([codec,'-d','--uefi','-o','kernel',LAB/'GKI.z'],cwd=wd,check=True,timeout=15)
    kernel=fixed(wd/'kernel','276924ebf7ce7594dadb2fea9bae554ec8ebd9447b67d091c99840c0da80ecd1')
    for name,file,start,count in [('boot_a',kernel,0,len(kernel)),('vendor_boot_a',rd,0,VENDOR),
                                  ('init_boot_a',rd,VENDOR,GEN)]:
        with (REF/'verified'/(name+'.img')).open('rb') as f:
            f.seek(4096)
            check(f.read(count)==file[start:start+count],name)
    print('PASS stock A bytes match GKI, vendor and generic in the input model',len(kernel),VENDOR,GEN)
    if live:
        from measure import package,test
        packet=package(raw,wd,payload,avb)
        test(wd,packet,payload,rd)
        return rd,payload,gki,packet
    return rd,payload,gki,None

def replace(s,a,b):
    check(s.count(a)==1,a)
    return s.replace(a,b)

def build(wd,rd,payload,gki,checked_pack,minimal=False,rehearsal=None):
    fixed(Path('/usr/bin/clang').resolve(strict=True),'6d99f6207153b8b2063ace5d2a6177debaf6a6b6f31649e03afac07b98ba0b4d')
    fixed(Path('/usr/bin/lld-link').resolve(strict=True),'f8835e48488195c65fb3dcb946053284ddf6b1369922893785209a9073c4e57b')
    fixed('pack.py','7b87efb05ab31fc90be369af495de9146710689f85ef8a852a4cf7e2d354e41e')
    fixed('compress32.py','6f268a9ce1cce7085ed16122285608ee255a020d1f178492238c12edaee8407a')
    fixed('compress36.py','4cdbd4ca120da038cb64a963a51829798c26f68b4d8014d996b8a119730a3598')
    from pack import make_disk,verify_disk,DISK_SIZE
    from pack_m21 import EMPTY
    from compress36 import kernel
    linux=kernel("el2")
    zipped=fixed("linux-el2.z","d99d28a4518ddae1cb5fef173134b55db8fc956dbfdf4b49c9c3d4fa8060637f")
    base=Path("/project/Mu_Basecore/MdePkg")
    f=base/"Library/BaseFdtLib/libfdt/libfdt"
    fixed(f/'fdt_rw.c','dd7c00cd8c23638a934b20f902ac94dbd75c752455549f55b6a7baf30d51daea')
    fixed('dt-lib/compile.sh','1cac2fab041a2b8c7f5f7ff7d3a1744b3e858e3a3b6c49352929c3d180dfab85')
    fixed('zero.c','165da87567223086788ebf5a4c8c0b61f65e9a18c98c013cd13827f5404b7101')
    fixed("base37.inc","e855e1e50b47c0177fc4d4552c242d62b3098003839f441227e811c215ba4f5d")
    subprocess.run(['bash','compile.sh'],cwd='dt-lib',check=True,timeout=25,stdout=subprocess.PIPE)
    app=fixed("app43.c","6b6009a61feb935f0cf2a361d49a719d194cd7948882094edaf0a173687f13f3")
    launch=fixed("launch43.h","6749e4cecb2c350c2fe7c09211b3304c6324ea134e8ae3f2ac8bc2549f82d971").decode()
    target=fixed("target43.c","41105ba6a2967195aca3e50e87b2fdc9f92034b5b5e1415701d92574befcfe2b").decode()
    pack=checked_pack if checked_pack is not None else payload[:PREFIX]+payload[-799:]
    target=replace(target,'#define INIT37 2594630U',f'#define INIT37 {len(pack)}U')
    target=replace(target,'muyu.storage=43 bootconfig init=/init panic=8 ',
                   'muyu.virtual=44 bootconfig init=/init panic=1 printk.devkmsg=on ignore_loglevel ')
    end='    // Replace BOTH vendor and generic archives, including their padding.'
    check(target.count(end)==1,'diagnostic boundary')
    if rehearsal:
        from rehearsal import seal
        tail,launch,witness=seal(launch,payload,rehearsal=="mismatch")
        (wd/"witness.c").write_text(witness)
    elif minimal:
        from minimal import source
        tail=source()
    else:
        tail=(ROOT/('measured.inc' if checked_pack is not None else 'finish.inc')).read_text()
    target=target.split(end)[0]+tail
    launch=replace(launch,'init37,2594630U,0x6f4a817fU',f'init37,{len(pack)}U,{zlib.crc32(pack)}U')
    launch=replace(launch,'(VOID *)VM31_END,2594630U,0x6f4a817fU',
                   f'(VOID *)VM31_END,{len(payload)}U,{zlib.crc32(payload)}U')
    for name,blob in [('GKI.z',gki),('linux.z',zipped),('storage.lz4',pack),
                      ('app43.c',app),('launch43.h',launch.encode()),('target43.c',target.encode())]:
        (wd/name).write_bytes(blob)
    common=['clang','--target=aarch64-windows-msvc','-Oz','-Wall','-Wextra','-Werror','-ffreestanding',
            '-fno-builtin','-fno-stack-protector','-ffunction-sections','-fdata-sections','-c','-DLAB43=1',
            '-I'+str(LAB/'dt-lib/minimal'),'-I'+str(f),'-I'+str(LAB),
            '-I'+str(base/'Include'),'-I'+str(base/'Include/AArch64')]
    subprocess.run(common+['target43.c',LAB/'zero.c',f/'fdt_rw.c'],cwd=wd,check=True,timeout=25)
    flags=[f'-DPACK_SIZE={len(zipped)}U',f'-DPACK_CRC={zlib.crc32(zipped)}U',f'-DRAW_CRC={zlib.crc32(linux)}U']
    subprocess.run(common+flags+['app43.c'],cwd=wd,check=True,timeout=25)
    objects=[LAB/'dt-lib'/(n+'.o') for n in ('detach','extra','fdt','fdt_check','fdt_ro','fdt_wip','retarget','runtime')]
    if checked_pack is not None:
        from measure import compiler
        objects.extend(compiler(wd,common))
    if rehearsal:
        from measure import FLAGS
        subprocess.run(common+["-std=c11",*FLAGS,"witness.c"],cwd=wd,check=True,timeout=25)
        objects.append("witness.o")
    subprocess.run(['lld-link','/machine:arm64','/subsystem:efi_application','/entry:Launch','/timestamp:0',
                    '/nodefaultlib','/out:model.efi',*objects,'target43.o','zero.o','fdt_rw.o','app43.o'],
                   cwd=wd,check=True,timeout=25)
    executable=(wd/'model.efi').read_bytes()
    check(all(executable.count(x)==1 for x in (gki,zipped,EMPTY,pack,b'muyu.virtual=44 ')),'virtual only')
    if checked_pack is not None:
        for item in (payload[-177:-21] if minimal or rehearsal else payload[-209:-53]).splitlines():
            check(item not in executable,'baked measurement')
        print('No three measurement values embedded in the EFI image')
    print('QEMU EFI model',len(executable),sha256(executable).hexdigest())
    dt=fixed('model43/source.dtb','b102e2fc2912d8bbd2eaa74db0848da7f19f01f9311e75781cf828247ae04c2e')
    report=bytearray(fixed('entry43.report','e156b6c9066b49892a038c44712378f70ae7f3ea6c19ec0805aad00c925bd712'))
    struct.pack_into('<II',report,112,zlib.crc32(dt),zlib.crc32(rd))
    fixed('model43/panel.efi','7d5c8362f0b2c64d2344c3cf89261229371e638cb8d8c639f3b8eb5a5c55e4da')
    fixed('ram43.toml','aaa84b54d2054a74b607c3551be11f21b9eb2e513616c0f4deb97049c7b9ab92')
    for name,size,files in [
        ('boot',24<<20,{'model43/panel.efi':'BOOT/BOOTAA64.EFI'}),
        ('data',DISK_SIZE,{'ram43.toml':'UniXNU/unixnu.toml',str(wd/'model.efi'):'muyu/Image',
                           'muyu.dtb':'muyu/muyu.dtb'})]:
        dest=wd/(name+'.fat')
        make_disk(dest,files,size)
        verify_disk(dest,files)
        if name=='data':
            data=dest.read_bytes()
            check(data.count(EMPTY)==1 and data.count(executable)==1,'FAT')
            dest.write_bytes(data.replace(EMPTY,report))
    (wd/'dt').write_bytes(dt)
    (wd/'rd').write_bytes(rd)
    return dt

def main(tag):
    safe()
    check(re.fullmatch(r'(build|select|default|bad|measure|broken|normal|compile|invalid|minimal|whole|mismatch)[0-9]{1,2}',tag),'profile')
    out=ROOT/tag
    out.mkdir()
    os.chdir(REF)
    with TemporaryDirectory(dir=REF) as tmp:
        wd=Path(tmp)
        raw=wd/'guest.raw'
        if tag.startswith(('build','compile')):
            from disk import disk
            disk(raw)
        else:
            populate_disk(raw)
        live=tag.startswith(('compile','measure','broken','normal','invalid','minimal','whole','mismatch'))
        rd,payload,gki,pack=selected(raw,wd,live)
        rehearsal=next((k for k in ('whole','mismatch') if tag.startswith(k)),None)
        if rehearsal:
            from rehearsal import inputs
            rd,payload,pack=inputs(rd,payload,pack)
        minimal=tag.startswith('minimal')
        if minimal:
            from minimal import inputs
            rd,payload,pack=inputs(rd,payload,pack)
        if tag.startswith('invalid'):
            # Corrupt only a metadata header before calculating the external
            # transport CRC. The verifier itself must stop this attempt.
            pack=pack[:-12928]+bytes([pack[-12928]^1])+pack[-12927:]
        os.chdir(LAB)
        dt=build(wd,rd,payload,gki,pack,minimal,rehearsal)
        if not tag.startswith(('build','compile')):
            from launch import run
            run(wd,out,rd,dt,payload,tag,pack)

if __name__=='__main__':
    main(sys.argv[1])
