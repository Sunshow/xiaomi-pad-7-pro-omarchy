# SPDX-License-Identifier: MIT
"""Replay first and second-stage fstab decisions without mounting anything."""
from pathlib import Path
from replay import PINS, load, program, require, scenario_rows

INPUTS = {
    **PINS,
    "etc__fstab.qcom": "8c1fc64f768e83ae3aa9a9638e71449e9c84912bc74ff56ad7a55c2e8a082ba7",
    "etc__init__hw__init.target.rc": "570585efc8e8ced0a5142894f8bc1a8122a21a62a1a2312ec15bacf7abdc3b7d",
    "system__etc__init__hw__init.rc": "07ce1170b1e72db4944e01fafa331bb52d4cd30a9d39412e9ae1309b507febed",
    "system__etc__init__update_engine.rc": "ddd600b1c1a5bc8b683d959bbe38b1978ab327929b95241641ff44e98f06e098",
    "slotselect.cpp": "6152474ad085e683b143cc956da7e0e1706c77dc917180be416ec998e8006465",
    "fs_mgr.cpp": "54b38889d9fa49caace0df3cb468aa4b3d28efb9cad5e13081d83c39ca53906b",
}


def rules(text):
    result = []
    for line in text.splitlines():
        raw = line.partition("#")[0].split()
        if not raw:
            continue
        path, dest, kind, _, opts = raw
        flags = set(opts.split(","))
        require("slotselect_other" not in flags, "unexpected suffix")
        if "slotselect" not in flags and dest!="/data":
            continue
        require(not any(t.startswith("voldmanaged") for t in flags), "managed row")
        bits = [str(int(s in flags)) for s in
                ("slotselect", "slotselect_other", "first_stage_mount", "latemount",
                 "formattable", "voldmanaged", "recoveryonly")]
        result.append(" ".join([path,kind,dest]+bits))
    return [str(len(result))]+result


def actions(text):
    block = ""
    for line in text.splitlines():
        line = line.partition("#")[0].rstrip()
        if line and not line[0].isspace():
            block = line
        elif line:
            yield block, " ".join(line.split())


def run():
    src = load(INPUTS)
    from check_slot_consumers import excerpt
    hw = set(actions(src["etc__init__hw__init.target.rc"]))
    init = set(actions(src["system__etc__init__hw__init.rc"]))
    engine = set(actions(src["system__etc__init__update_engine.rc"]))
    require({("on fs", "mount_all /vendor/etc/fstab.qcom --early"),
             ("on late-fs", "mount_all /vendor/etc/fstab.qcom --late")} <= hw, "mount order")
    require({("on post-fs", "exec - system system -- /system/bin/vdc checkpoint markBootAttempt"),
             ("on post-fs-data", "exec - system system -- /system/bin/vdc checkpoint prepareCheckpoint"),
             ("on zygote-start", "exec_start update_verifier")} <= init, "init actions")
    require(("on property:ro.boot.slot_suffix=*", "enable update_engine") in engine, "engine")
    slots, fs = src["slotselect.cpp"], src["fs_mgr.cpp"]
    source = "".join(excerpt(t,"/*","*/")+"*/\n" for t in (slots,fs))
    source += Path("mount.cc").read_text().replace(
        "// SLOT_READER", excerpt(slots,"static std::string other_suffix(", "namespace android {")
    ).replace("// MOUNT_FILTER", excerpt(fs, "if (current_entry.fs_mgr_flags.first_stage_mount &&",
                                        "// Skip mounting the root partition"))
    feed = rules(src["first-stage.fstab"])+rules(src["etc__fstab.qcom"])
    scenarios = scenario_rows(src)
    expected = []
    for name, r in scenarios.items():
        if r["mode"]!="0" or r["fstab"]!="Q":
            continue
        e, l, c = r["early"], r["later"], r["current"]
        feed.append(f"{name} {e} {l} {c}")
        mismatch = int(name in {"a-cmd","b-cmd","a-property"})
        expected.append(f"MOUNT {name} logical={e} firmware={l} current={c} mismatch={mismatch}")
    got = program(source, "\n".join(feed)+"\n").splitlines()
    require(got==expected and len(got)==9, got)
    print("\n".join(got))
    print("PASS 9 cases, 8 logical systems, 3 firmware mounts, 1 shared userdata path")


if __name__ == "__main__":
    run()
