# SPDX-License-Identifier: MIT
"""Recheck virtual menu paths from saved serial logs and controller events."""
from hashlib import sha256
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'verified'))
from control import phase
from requests import layout, READ, CMD, check
from sequence import parse, manifest, order
from snapshot import inventory, test as boundaries
from storage_check import filesystem


def firmware(data):
    rows,last = layout(True)
    # EDK II scans two copies of the GPT and all sixteen headers twice.
    pattern = [(0,1),(1,1),(2,4),(last,1),(last-4,4),(2,4)]
    pattern += [(start,1) for name,start,end,attr in rows for _ in range(3)]
    lines = data.decode("ascii").splitlines()
    check(len(lines)==4*len(pattern), "EFI count")
    for i,(start,n) in enumerate(pattern*2):
        cmd = CMD.fullmatch(lines[2*i])
        read = READ.fullmatch(lines[2*i+1])
        check(cmd and read and cmd[1]==read[1]==str(i) and cmd[2]=="1" and
              (int(read[4],16),int(read[2]),int(read[3]))==(start,n,4096*n), "EFI read")
    check(sha256(data).hexdigest()=="8a4d49b8bf87b9eddb0c36c168c868999a6dabd76bd4f5359b00d24731e35703",
          "changed EFI reads")
    return len(lines)//2, sum(n*8192 for _,n in pattern)


def route(text,mode,body=779):
    steps = ["picker 3200x2136 timeout 15"]
    if mode!="default":
        steps += ["selected 4","confirm 4","start 4"]
    if mode in ("whole","mismatch"):
        rc=4368 if mode=="whole" else 4369
        steps += [f"StartImage: 0000{rc} ({rc}) Read: Success / 55104512",
                  "picker 3200x2136 timeout 0"]
    if mode=="invalid":
        steps += ["StartImage: 0000432E (432E) Read: Success / 55463936",
                  "picker 3200x2136 timeout 0"]
    if mode=="bad":
        steps += ["StartImage: 00004305 (4305) Read: Success / 55438336",
                  "picker 3200x2136 timeout 0"]
    if mode!="select":
        steps += ["start 0"]
    actual = re.findall(r"^UNIXNU: muyu: (.*)$",text,re.M)
    check(actual==steps, "order of picker events")
    check("Kernel panic" not in text and "Initramfs unpacking failed" not in text, "boot failure")
    if mode=="select":
        order(text,("muyu: start 4","boot: entry 'storage43'", "Linux version 6.1.75-android14-11-",
                    f"Load bootconfig: {body} bytes", "muyu.virtual=44 ", "Run /init as init process",
                    "init: init first stage started!", "Returning avb_handle with status: Success",
                    "init: init first stage completed!", "init: Loading SELinux policy",
                    "init: init second stage started!", "apexd-bootstrap: Activated 4 packages."))
    else:
        check("Linux version 6.1.75" not in text and "init first stage" not in text, "GKI dispatched")
        order(text, ("muyu: start 0", "boot: entry 'omarchy'"))


def test(d,extended=False,measured=False,minimal=False,rehearsal=False):
    fw = (d/"bad2/firmware").read_bytes()
    print("PASS EFI reads, bytes",*firmware(fw))
    for sample in (fw[:-1],fw+fw,fw.replace(b"cid 0 ",b"cid 8 ",1),
                   fw.replace(b"0x100\n",b"0x101\n",1),fw.replace(b"READ",b"WRITE",1)):
        try:
            firmware(sample)
        except ValueError:
            continue
        raise ValueError("EFI trace control accepted")
    t = manifest((d/"../../m42/stock/coverage.json").read_bytes())
    samples = ["default2","bad2","select1"]
    if extended:
        samples.append("select2")
    new = {"measure4":"select", "invalid4":"invalid", "normal4":"default"}
    if measured:
        samples.extend(new)
    if minimal:
        samples.append("minimal5")
        new["minimal5"]="select"
    if rehearsal:
        samples.extend(["whole6","mismatch6"])
    for name in samples:
        root = d/name
        text = (root/"serial").read_text()
        trace = (root/"trace").read_bytes()
        if name!="select1":
            check(fw==(root/"firmware").read_bytes(), "EFI profile")
        check(trace.startswith(fw), "firmware I/O prefix")
        mode = new.get(name,name[:-1])
        body = 1022 if name=="minimal5" else 779
        route(text,mode,body)
        for item in re.findall(r'^UNIXNU: muyu: .*$',text,re.M):
            for count in (0,2):
                try:
                    route(text.replace(item,(item+"\n")*count),mode,body)
                except ValueError:
                    continue
                raise ValueError("unexpected picker acceptance")
        if mode!="select":
            check(trace==fw, "unexpected access after firmware scan")
            print("PASS",name,"serial sequence and controller; Linux memory checks logged by launcher")
            continue
        # The firmware probes the synthetic B headers. Require that the
        # following Android requests never access them, including on failure.
        lines = trace[len(fw):].decode("ascii").splitlines()
        n,size,types,writes,flush,discard = inventory(lines)
        print(name, "kernel reads", n, size, types, "writes",writes,"flush",flush,"discard",discard)
        if name in ("select1","measure4","minimal5"):
            from proof import evidence
            evidence(text,t)
            check(not writes and not flush and not discard, "unexpected early disk activity")
            print("PASS early sample only; observation ended before late-init")
        else:
            parse(text,t,"cliffs")
            filesystem(text,"cliffs")
            phase(text,"cliffs")
            # Unlike the longer direct-kernel runs, this capture ended at
            # the first failed service initialization. Pin what was recorded.
            check((n,size,flush,discard)==(3097,84750336,1,[]) and
                  writes==[(2203,5633,1),(2211,4097,21),(2213,1024,2),(2217,1026,1)],
                  "select2 metadata request mismatch")
            boundaries(lines)
            print("PASS observed vendor service initialization failure, no functional HAL claim")


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dir", type=Path)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--measured", action="store_true")
    parser.add_argument("--minimal", action="store_true")
    parser.add_argument("--rehearsal", action="store_true")
    args = parser.parse_args()
    test(args.dir,args.extended,args.measured,args.minimal,args.rehearsal)
