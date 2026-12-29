// SPDX-License-Identifier: MIT
// Exclusively linked to the diskless QEMU init. All calls below use fixtures.
// The first stage must agree with every name in the read-only mapping plan.
#include "vendor.inc"
#include "requests.inc"

static std::string first;
static std::set<std::string> selected;

bool prepare_stage(const char *const *names, unsigned count) {
    if (getpid()!=1 || mount("proc","/proc","proc",MS_NODEV|MS_NOEXEC|MS_NOSUID,nullptr) ||
        !get_file("/proc/bootconfig",cfg,sizeof(cfg)) || !get_file("/proc/cmdline",cmd,sizeof(cmd)))
        return false;
    std::string suffix;
    const auto mode=GetBootMode(cmd,cfg);
    const auto modules=GetModuleLoadList(mode,"/lib/modules");
    first=fs_mgr_get_slot_suffix();
    const bool valid=android::fs_mgr::GetBootconfigFromString(cfg,"androidboot.slot_suffix",&suffix)
        && suffix=="_a" && first==suffix && contains(cfg,"androidboot.slot_suffix = \"_a\"\n")
        && contains(cmd,"init=/init ") && contains(cmd,"protected bootconfig ioremap_guard ")
        && contains(cmd,"init=/init bootconfig panic=1 ")
        && mode==BootMode::NORMAL_MODE && !IsRecoveryMode() && !InRecovery()
        && !ForceNormalBoot(cmd,cfg) && modules=="modules.load"
        && !access(("/lib/modules/"+modules).c_str(),F_OK)
        && GetFstabPath()=="/first_stage_ramdisk/fstab.qcom";
    dprintf(1,"EARLY cfg=%s read=%s mode=%d valid=%d\n",suffix.c_str(),first.c_str(),int(mode),valid);
    if (!valid) return false;
    Fstab rows=base;
    if (count!=8 || rows.size()!=19 || !fs_mgr_update_for_slotselect(&rows)) return false;
    for (size_t i=0; i<rows.size(); i++) {
        if (rows[i].blk_device!=base[i].blk_device+first) return false;
        if (!base[i].logical_partition_name.empty()) {
            if (rows[i].logical_partition_name!=rows[i].blk_device) return false;
            selected.insert(rows[i].logical_partition_name);
        }
    }
    return selected.size()==8 && selected==std::set<std::string>(names,names+count);
}

// Return path *observation*, not an implementation of Boot Control. A call
// boundary can have effects even when its caller eventually reports failure.
// 'x' means fallback/target is unsafe to infer, not that A will boot.
static bool observe(const char *current, char active) {
    char name[64];
    if (!get_file("/profile",name,sizeof(name))) return false;
    for (const auto& trial:requests) {
        if (strcmp(name,trial.label) || strcmp(current,trial.current)) continue;
        std::string cuts(1,active);
        for (char request:std::string(trial.calls)) {
            switch (request) {
            case 'S': if (trial.selected) active=*current; break;
            case 'U': if (active!=*current) active='x'; break;
            case 'M': break;  // Only the success bit, already set in this sample.
            default: return false;
            }
            cuts+=active;
        }
        dprintf(1,"REQUEST profile=%s calls=%s cuts=%s reported=%d\n",name,
                *trial.calls?trial.calls:"-",cuts.c_str(),trial.report);
        // Exit the test on any request, including a redundant confirmation.
        return !*trial.calls;
    }
    return false;
}

bool check_second_stage() {
    assert(first=="_a" && selected.size()==8 && !prop && !attempts);
    flags[0]=0x72;
    flags[1]=0x67;
    if (!access("/lab-property",F_OK)) InitPropertySet("ro.boot.slot_suffix","_b");
    ProcessKernelDt();
    ProcessKernelCmdline();
    ProcessBootconfig();
    if (!prop || !attempts) return false;
    const auto later=fs_mgr_get_slot_suffix();
    if (later!="_a" && later!="_b") return false;
    const int current=get_current_slot(), active=get_active_boot_slot();
    if (current<0 || current>1 || active!=1 || is_slot_marked_successful(current)!=1 ||
        is_slot_marked_successful(active)!=1 || flags[0]!=0x72 || flags[1]!=0x67) return false;
    auto rows=vendor;
    if (rows.size()!=19 || !fs_mgr_update_for_slotselect(&rows)) return false;
    const auto files=select(rows,MOUNT_MODE_EARLY), data=select(rows,MOUNT_MODE_LATE);
    std::set<std::string> expected;
    for(const char *part:{"modem","dsp","bluetooth"})
        expected.insert(std::string("/dev/block/bootdevice/by-name/")+part+later);
    if (files!=expected || data!=std::set<std::string>{"/dev/block/bootdevice/by-name/userdata"})
        return false;
    dprintf(1,"LATE property=%s firmware=%s count=%zu current=%c active=%c sources=%u\n",
            prop,later.c_str(),files.size(),"ab"[current],"ab"[active],attempts);
    if (first!=later || later!=prop || later[1]!="ab"[current]) return false;
    return observe(current?"b":"a","ab"[active]);
}
