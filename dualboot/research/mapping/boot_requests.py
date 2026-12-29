# SPDX-License-Identifier: MIT
"""Compare startup with explicit reset in a disposable Android 15 r1 model."""
from hashlib import sha256
from pathlib import Path
import sys

def main():
    cwd=Path.cwd()
    if not (cwd.name=="mapping26" and Path("/tmp") in cwd.parents and
            cwd.parent.name.startswith("bundle-m40.") and Path("/.dockerenv").is_file()
            and sha256(Path("replay.py").read_bytes()).hexdigest()==
            "9408a090ecff22bcd5e395aa7c61430ec532388a016c4f5241666bd2c1fa5dc2"):
        raise SystemExit("isolated lab required")
    sys.path.insert(0,str(cwd))
    from replay import PINS, load, require, program
    data=load({
        "check_slot_consumers.py":PINS["check_slot_consumers.py"],
        "update_attempter_android.cc":"cd57d78917fa164cd426e430d56cd4a542b12bd9e4ea34596f10c8ec7e8e3010",
        "boot_control_android.cc":"14728508214fc8a5bd8507c0936fdc2db29e6145ca05207f55938c092692dc24",
        "update_boot_flags_action.cc":"46455bb329d176c560118af012189874841e5cf207175a238cc0a7d377abbcbc",
        "update_verifier.cpp":"aaefd463cb7d4a590ca21064832ede5bde22402c9efa75810a0e008bb3770793",
        "system__etc__init__hw__init.rc":"07ce1170b1e72db4944e01fafa331bb52d4cd30a9d39412e9ae1309b507febed",
        "system__etc__init__update_engine.rc":"ddd600b1c1a5bc8b683d959bbe38b1978ab327929b95241641ff44e98f06e098",
        "system__etc__init__update_verifier.rc":"6e638383186dcf2f481764618d602ddc9cea588c34ee060872bff399fa75bc35",
    })
    from check_slot_consumers import function
    engine=data["update_attempter_android.cc"]
    boot=data["boot_control_android.cc"]
    # Check the call sites separately. None of the Android programs is executed.
    require("exec_start update_verifier" in data["system__etc__init__hw__init.rc"] and
            "service update_verifier /system/bin/update_verifier" in data["system__etc__init__update_verifier.rc"] and
            "on property:ro.boot.slot_suffix=*\n    enable update_engine" in
            data["system__etc__init__update_engine.rc"],"device rc")
    verify=function(data["update_verifier.cpp"],"int update_verifier(")
    require(verify.index("if (is_successful.has_value() && !is_successful.value()) {") <
            verify.index("if (!supports_checkpoint)") < verify.index("module->MarkBootSuccessful()")
            and verify.count("MarkBootSuccessful()")==1,"verifier")
    actions=function(engine,"void UpdateAttempterAndroid::BuildUpdateActions(")
    require("BuildUpdateActions(fetcher);" in function(engine,"bool UpdateAttempterAndroid::ApplyPayload(")
            and actions.index("std::move(update_boot_flags_action)") < actions.index("std::move(download_action)")
            and "MarkBootSuccessfulAsync(" in function(data["update_boot_flags_action.cc"],
                "void UpdateBootFlagsAction::PerformAction()"),"payload path")
    after=function(engine,"void UpdateAttempterAndroid::UpdateStateAfterReboot(")
    require(all(s not in after for s in ["SetActiveBootSlot(","MarkBootSuccessful","MarkSlotUnbootable",
            "resetShouldSwitchSlotOnReboot(","BuildUpdateActions("]),"reboot state")
    print("PASS static rc, verifier and update action sites")
    fragments=function(engine,"[[nodiscard]] static bool DidSystemReboot(")
    for sig in ("void Init()", "bool ResetStatus(", "bool ClearUpdateCompletedMarker()",
                "bool UpdateCompletedOnThisBoot() const","bool OTARebootSucceeded() const",
                "OTAResult GetOTAUpdateResult() const","void ScheduleCleanupPreviousUpdate()",
                "BootControlInterface::Slot GetCurrentSlot() const","bool resetShouldSwitchSlotOnReboot("):
        typ, name=sig.split(" ",1)
        fragments+=function(engine,typ+" UpdateAttempterAndroid::"+name)
    for name in ("SetActiveBootSlot","MarkBootSuccessfulAsync"):
        fragments+=function(boot,"bool BootControlAndroid::"+name+"(")
    require(all(x not in fragments for x in ("open(","system(","/dev/","/metadata/","/data/")),"paths")
    # The upstream no-op callback intentionally ignores the result. Omit its
    # unused parameter name for -Werror without changing the callback body.
    require(fragments.count("[](bool successful) {}")==1, "callback")
    fragments=fragments.replace("[](bool successful) {}", "[](bool) {}")
    notices="".join(s[:s.index("#include")] for s in [engine,boot])
    require(notices.count("Apache License")==2,"notices")
    code=Path("boot_requests.cc").read_text()
    require(code.count("// INSERT AOSP FUNCTIONS")==1,"fixture")
    report=program(notices+code.replace("// INSERT AOSP FUNCTIONS",fragments),"")
    require(report.count("PASS startup ")==10 and report.count("PASS reset ")==20,"coverage")
    print(report,end="")

if __name__=="__main__":
    main()
