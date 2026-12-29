# SPDX-License-Identifier: MIT
"""Compare stock libavb and avbtool reference through the original M43 parser."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,subprocess,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from disk import ROOT, read, check, disk, run_avb
from guest import inputs

def main():
    os.umask(0o077)
    read('../probe/origin.h','465656121e26e59ef3bacd8aa91756fcc04941d511a2868108c284582a118e77')
    read('../probe/match.inc','b03cb039b6e2d72db52d93bc979a30bee256f70e14b6cb4a7cb5e0e35f0a1ae6')
    read('verify','7a641495b77761b5faf5bd63be70cff467af78bc5efc4a83ac671b96f63a5497')
    with TemporaryDirectory(dir=ROOT) as tmp:
        p=Path(tmp)
        raw=p/'guest.raw'
        disk(raw)
        args=run_avb(raw)
        rd=inputs(raw,args)
        length=int.from_bytes(rd[-20:-16],'little')
        check(0<length<4096,'fixture length')
        lines=rd[-20-length:-20].splitlines()
        # Convert only into the parser's text representation. Never export it.
        output=b''
        for line in lines:
            k,sep,v=line.partition(b'=')
            check(k.startswith(b'androidboot.') and sep and v,'fixture key')
            output+=k+b' = "'+v+b'"\n'
        check(all(lines.count(x)==1 for x in args),'exact libavb set')
        for name,extra in [('check',[]),('san',['-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
            exe=p/name
            subprocess.run(['g++','-std=c++20','-O1','-Werror','-Wall','-Wextra','-I../probe',
                            *extra,'compare.cc','-lcrypto','-o',exe],check=True,timeout=45)
            subprocess.run([exe],input=output,check=True,timeout=10)

if __name__=='__main__':main()
