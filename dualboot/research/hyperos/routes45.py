# SPDX-License-Identifier: MIT
"""Only synthetic EFI inputs. Check cancellation, wrong options and cleanup."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from menu45 import safe, check, source, change, emit
from prepare45 import between

safe()
e=source('lab/entry45.py','dc74d993610a6fb6bcbf4eedb55ffb2e36a28d6cea6a4d9d03e617211ea05c0d')
e=change(e,'import time','import time, json')
e=change(e,'"-monitor", "stdio"','"-monitor", "none", "-qmp", "stdio"')
e=change(e,'"-serial", "none"','"-serial", "none", "-no-reboot"')
e=change(e,'            time.sleep(1.7)\n            log = vm.communicate("\\n".join(ops+["quit", ""]), timeout=20)[0]',r'''            def qmp(op,**args):
                vm.stdin.write(json.dumps({"execute":op,"arguments":args})+"\n")
                vm.stdin.flush()
                while True:
                    result=json.loads(vm.stdout.readline())
                    if "event" in result:continue
                    require("return" in result,str(result))
                    return result["return"]
            def info():
                return qmp("human-monitor-command",**{"command-line":"info registers"})
            require("QMP" in json.loads(vm.stdout.readline()),"QMP")
            qmp("qmp_capabilities")
            start=time.monotonic()
            while True:
                pc=int(re.search(r'PC=([0-9a-fA-F]+)',info()).group(1),16)
                if pc==FD:break
                require(time.monotonic()-start<15,("entry did not arrive",hex(pc)))
                time.sleep(.05)
            print("arrival",name,round(time.monotonic()-start,3),hex(pc))
            qmp("stop")
            log=info()
            for line in ops[2:]:
                op,addr,count,filename=line.split()
                require(op=="pmemsave",op)
                qmp(op,val=int(addr,0),size=int(count,0),filename=filename)
            qmp("quit")
            vm.wait(timeout=5)''')
emit("lab/poll45.py",e)

r=source("lab/route44.py","28f879428c269b872333525a1e77ff354fde57c00426db21794fdfc79c1d3108")
for a,b in [
    ('bundle-m44.','bundle-m45.'),('disk43','disk45'),('entry43.report','entry45.report'),
    ('tablet43.fat','tablet45.fat'),('machine43.fat','machine45.fat'),
    ('3c64b3daa80724a767aa55900dc1b50cf1f530de9883be994e432c81a50e3270',
     '66312f563b447e2049cf03d6b2f5c78135096472da581cdf739800ec146b7d13'),
    ('"no-orange"}','"no-orange","old-route","mismatch","bad-generic","forced"}'),
    ('cancel storage','cancel hyperos'),
    ('if case=="bad-option":\n    key=',"""if case=="old-route":
    old=b'id = "hyperos45"'
    require(disk.count(old)==1,"entry id")
    disk=disk.replace(old,b'id = "storage43"')
if case=="forced":
    old=b'default = "omarchy"'
    require(disk.count(old)==1,"entry default")
    disk=disk.replace(old,b'default="hyperos45"')
if case=="bad-option":
    key="""),
    ('            if case=="bad-option":','            if case in ("bad-option","old-route","forced"):'),
    ('if b"Kernel panic" in data or (case=="select" and b"muyu: StartImage:" in data):break',
     'if b"Kernel panic" in data:break'),
    ('==int(case!="select")','==1'),
    ('log.count(b"STORAGE43")==int(case=="select")','b"STORAGE43" not in log')]:
    r=change(r,a,b)
r=between(r,'pixels=fixed(','modes=')
r=between(r,'if case=="bad-archive":','if case=="bad-signature":','''if case in ("bad-archive","bad-generic"):
    pos=0 if case=="bad-archive" else 20026575
    rd=rd[:pos]+bytes([rd[pos]^1])+rd[pos+1:]
if case=="mismatch":
    witness=bytes.fromhex("48e30320681eb7179a1e8d4e2f6288906aebe611957bde48f06a019ae44948f1")
    require(disk.count(witness)==1,"witness")
    disk=disk.replace(witness,bytes([witness[0]^1])+witness[1:])
''')
r=between(r,'                    if case!="select":','            log=serial.read_bytes()\n            require(log.count', '''                    expected={"select":"4368","mismatch":"4369","tablet":"4304","damage":"4303",
                        "profile":"4323","bad-archive":"4303","bad-generic":"4303",
                        "bad-signature":"432E","duplicate":"4329","no-orange":"4329"}[case]
                    wait("muyu: StartImage:",20)
                    wait("("+expected+")")
                    wait("muyu: picker 3200x2136 timeout 0")
                    frame("refused")
                    unchanged()
                    require(snap(FB+0x1b00000,4)==bytes(4),"early exit")
                    if expected in ("4368","4369","4323","432E","4329"):
                        command("stop")
                        for start,size in [(0xb2000000,0x22d0000),(0xb8000000,0x154e000),(0xba000000,0x200000)]:
                            require(snap(start,size)==bytes(size),"scratch retained")
                        print("zeroed all three allocations")
                        command("cont")
                    if tablet:
                        print("PASS",case,"board rejects virtual EFI map")
                        return
                    key("ret","start 0")
            linux()
''')
check('storage.lz4' not in r and 'Linux version 6.1' not in r and 'pixels' not in r,'legacy')
emit("lab/route45.py",r)
