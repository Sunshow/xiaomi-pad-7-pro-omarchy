# SPDX-License-Identifier: MIT
"""Run Android 15 r1 cleanup decisions in isolation. All interfaces are in memory."""
from pathlib import Path
from replay import PINS, load, program, require

INPUTS = {
    "check_slot_consumers.py": PINS["check_slot_consumers.py"],
    "snapshot.cpp": "3508bc952103f7ab7b8bb38fb1b221330d7e03a9a519c2b9f50a6b58ac8c8186",
    "cleanup_previous_update_action.cc": "77a9db9841933fc8618a0f2190f711c8d51577bcbb3fbf62fb664167100e77a8",
    "update_attempter_android.cc": "cd57d78917fa164cd426e430d56cd4a542b12bd9e4ea34596f10c8ec7e8e3010",
    "boot_control_android.cc": "14728508214fc8a5bd8507c0936fdc2db29e6145ca05207f55938c092692dc24",
}


def build():
    src = load(INPUTS)
    from check_slot_consumers import function
    snapshot, action, engine, boot = [src[name] for name in list(INPUTS)[1:]]
    notices = ""
    for text in (snapshot, action):
        intro = text[:text.index("#include")]
        require("Apache License" in intro and "Android Open Source Project" in intro, "notice")
        notices += intro
    init = function(engine, "void UpdateAttempterAndroid::Init()")
    reset = function(engine, "bool UpdateAttempterAndroid::resetShouldSwitchSlotOnReboot(")
    require("ScheduleCleanupPreviousUpdate();" in init and
            "SetActiveBootSlot(" not in init and "MarkBootSuccessfulAsync(" not in init, "init")
    require("SetActiveBootSlot(GetCurrentSlot())" in reset and "MarkBootSuccessfulAsync(" in reset,
            "slot reset path")
    require("module_->MarkSlotUnbootable(slot)" in
            function(boot, "bool BootControlAndroid::MarkSlotUnbootable("), "boot interface")
    require("MarkSlotUnbootable(1 - boot_control_->GetCurrentSlot())" in action, "other slot")
    parts = "".join(function(snapshot, signature) for signature in (
        "static UpdateState UpdateStateFromString(",
        "SnapshotUpdateStatus SnapshotManager::ReadSnapshotUpdateStatus(",
        "UpdateState SnapshotManager::ReadUpdateState(",
        "bool SnapshotManager::CancelUpdate(",
        "bool SnapshotManager::TryCancelUpdate(",
        "void SnapshotManager::RemoveInvalidSnapshots("))
    parts += "".join(function(action, "void CleanupPreviousUpdateAction::" + name + "()")
                     for name in ("CheckSlotMarkedSuccessfulOrSchedule", "WaitForMergeOrSchedule"))
    require(all(s not in parts for s in ("/dev/", "/metadata/", "open(", "system(")), "paths")
    return notices + Path("cleanup.cc").read_text().replace("// PINNED FUNCTIONS", parts)


if __name__ == "__main__":
    result = program(build(), "")
    require(result.count("PASS cleanup ") == 24, "coverage")
    print(result, end="")
