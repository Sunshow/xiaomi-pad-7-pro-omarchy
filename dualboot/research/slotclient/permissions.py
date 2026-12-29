# SPDX-License-Identifier: MIT
"""Verify the documented factory boot policy rules, without loading any policy.
Checks literal source, not all SELinux constraints, Linux DAC or live access.
"""
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from access import check, sources

MAPPING = "system/mapping/34.0"
VENDOR = "vendor/vendor_sepolicy"
PIN = "32ede1a73350784673baef8ff46dab9627840e5a0036f30fcec25f071e5a3008"
RIGHTS = "(blk_file (ioctl read write getattr lock append map open watch watch_reads))"
EXPECTED = {
    MAPPING: {
        1465: "(typeattributeset block_device_34_0 (block_device))",
        1477: "(typeattributeset boot_block_device_34_0 (boot_block_device))",
        2046: "(typeattributeset misc_block_device_34_0 (misc_block_device))",
    },
    VENDOR: {
        605: "(typeattributeset hal_bootctl (hal_bootctl_default))",
        606: "(typeattributeset hal_bootctl_server (hal_bootctl_default))",
        4221: "(allow hal_bootctl_default block_device_34_0 (dir (search)))",
        4222: f"(allow hal_bootctl_default misc_block_device_34_0 {RIGHTS})",
        6126: f"(allow hal_bootctl boot_block_device_34_0 {RIGHTS})",
        6135: f"(allow hal_bootctl_server misc_block_device_34_0 {RIGHTS})",
    },
}


def lines(data,rules):
    for n,rule in rules.items():
        check(len(data)>=n and data[n-1]==rule and data.count(rule)==1,("policy line",n))


def explicit(files):
    check(len(files)==11 and sha256(b"".join(files.values())).hexdigest()==PIN,"source version")
    rejected=0
    for path,rules in EXPECTED.items():
        data=files[path].decode("ascii").splitlines()
        lines(data,rules)
        for n,rule in rules.items():
            for changed in ([],[rule,rule],[rule+" "]):
                try:
                    lines(data[:n-1]+changed+data[n:],rules)
                except ValueError:
                    rejected+=1
                else:
                    raise ValueError("unrecognized change",path,n)
        print("PASS",path,"lines",*rules)
    print("PASS altered source controls",rejected)
    print("Vendor boot service source includes misc and boot read/write rules.")
    print("No live effective access or actual write inferred.")


def observations(root):
    labels=(root/"labels.log").read_bytes()
    serial=(root/"bus.serial").read_bytes()
    check(sha256(labels).hexdigest()=="bfd74b4247ced13e6bcb4d6354682762d5c2340cce37e8cc9f13d62019b6515c","labels")
    check(sha256(serial).hexdigest()=="adb40de63032e48d89e87a512417ddcf4e000e297ef50471da8cf18ad49889a0","serial")
    for partition,kind in (("misc","misc"),("boot_a","boot"),("boot_b","boot")):
        for prefix,label in (("virtual","block_device"),("physical-name",kind+"_block_device")):
            row=f"{prefix} {partition} u:object_r:{label}:s0".encode()
            check(labels.splitlines().count(row)==1,"label match")
    matching=[s for s in serial.splitlines() if b'avc:  denied  { getattr }' in s and
              b'path="/dev/block/nvme0n1p17"' in s and
              b'scontext=u:r:hal_bootctl_default:s0 tcontext=u:object_r:block_device:s0 tclass=blk_file permissive=0' in s]
    check(len(matching)==10 and len(set(matching))==10,"virtual controller observations")
    print("PASS simulated misc getattr denials",len(matching),"and six path labels")


if __name__=="__main__":
    if len(sys.argv)==2:
        observations(Path(sys.argv[1]))
    elif len(sys.argv)==1:
        explicit(sources())
    else:
        raise SystemExit("usage: permissions.py [saved-verified-directory]")
