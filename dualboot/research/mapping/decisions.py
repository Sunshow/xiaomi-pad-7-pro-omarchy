# SPDX-License-Identifier: MIT
"""Exercise Android 15 snapshot and checkpoint decisions with memory-only stand-ins."""
from pathlib import Path
from replay import PINS, load, program, require

INPUTS = {
    "check_slot_consumers.py": PINS["check_slot_consumers.py"],
    "snapshot.cpp": "3508bc952103f7ab7b8bb38fb1b221330d7e03a9a519c2b9f50a6b58ac8c8186",
    "vold-15.cpp": "da04ba83a21e279d679baa5e39449aa2503731732ea3f26cc51eb74544dd030a",
}


def build():
    src = load(INPUTS)
    from check_slot_consumers import function, excerpt
    sn, cp = src["snapshot.cpp"], src["vold-15.cpp"]
    headers = "".join(excerpt(t, "/*", "*/") + "*/\n" for t in (sn, cp))
    fns = "".join(function(sn, f) for f in (
        "bool SnapshotManager::IsSnapshotManagerNeeded()",
        "std::string SnapshotManager::ReadUpdateSourceSlotSuffix()",
        "SnapshotManager::Slot SnapshotManager::GetCurrentSlot()",
        "bool SnapshotManager::NeedSnapshotsInFirstStageMount()"))
    fns += "".join(function(cp, f) for f in (
        "Status cp_markBootAttempt()", "bool cp_needsCheckpoint()", "bool cp_needsRollback()"))
    # Stop at the first HAL request. No code for real property or storage changes.
    fns += excerpt(cp, "Status cp_commitChanges()", "        auto cr = module->MarkBootSuccessful();")
    fns += "        module->MarkBootSuccessful();\n    }\n    return Status::ok();\n}\n"
    for old, new in (("stat(kMetadataCPFile.", "fakeStat(kMetadataCPFile."),
                     ("struct stat st;", "FileStat st;"),
                     ("access(kBootIndicatorPath, F_OK)", "fakeAccess(kBootIndicatorPath, 0)")):
        require(fns.count(old)==1, old)
        fns = fns.replace(old,new)
    require("/dev/" not in fns and "/metadata/" not in fns, "unexpected paths")
    return headers + Path("state.cc").read_text().replace("// REFERENCE", fns)


if __name__ == "__main__":
    log = program(build(), "")
    require(log.count("PASS snap ")==9 and log.count("PASS vold ")==9, "case count")
    print(log, end="")
