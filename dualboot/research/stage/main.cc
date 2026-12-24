// SPDX-License-Identifier: MIT
// Test PID 1. Only targets the synthetic files in the isolated QEMU image.
#include <sys/stat.h>
#include <dirent.h>
#include <memory>
using namespace std::literals;
#define FSTAB_CHECK assert
namespace android::base {
bool ReadFileToString(const std::string &name, std::string *dest) {
    if (name == "/proc/bootconfig") *dest = cfg;
    else if (name == "/proc/cmdline") *dest = cmd;
    else if (name == "/fixture/slot_suffix" && !access("/lab-dt", F_OK))
        *dest = std::string("_b\0", 3);
    else return false;
    return true;
}
std::string GetProperty(const std::string &name, const std::string &fallback) {
    if (prop && name == "ro.boot.slot_suffix") return prop;
    return fallback;
}
}
bool is_dt_compatible() { return !access("/lab-dt", F_OK); }
namespace android::fs_mgr {
std::string GetAndroidDtDir() { return "/fixture/"; }
// READERS
}
// RESOLVER
// FIRST_STAGE

// Simulate precisely one read-only property. No property service and no storage.
static std::string boot_slot;
static unsigned int attempts;
static bool StartsWith(std::string_view s, std::string_view head) {
    return s.substr(0,head.size()) == head;
}
static bool is_android_dt_value_expected(const char *key, const char *want) {
    assert(!strcmp(key, "compatible") && !strcmp(want, "android,firmware"));
    return is_dt_compatible();
}
static void InitPropertySet(const std::string& name, const std::string& value) {
    if (name != "ro.boot.slot_suffix") return;
    ++attempts;
    if (prop) return;
    boot_slot = value.c_str();
    assert(boot_slot == "_a" || boot_slot == "_b");
    prop = boot_slot.c_str();
}
// PROPERTY_READERS


static void stage(void) {
    std::string suffix;
    assert(android::fs_mgr::GetBootconfigFromString(cfg, "androidboot.slot_suffix", &suffix));
    assert(suffix == "_a" || suffix == "_b");
    assert(strstr(cmd, "init=/init ") && strstr(cmd, "bootconfig "));
    const auto mode = GetBootMode(cmd, cfg);
    const auto modules = GetModuleLoadList(mode, "/lib/modules");
    assert(!access(("/lib/modules/" + modules).c_str(), F_OK));
    const auto path = GetFstabPath();
    const bool regular = path == "/first_stage_ramdisk/fstab.qcom";
    const bool recovery = path == "/etc/recovery.fstab";
    assert(regular || recovery || path.empty());
    flags[0] = 0x72;
    flags[1] = 0x67;
    // First stage has no properties. Import the synthetic sources after recording it.
    const auto early = fs_mgr_get_slot_suffix();
    Fstab rows = base;
    assert(fs_mgr_update_for_slotselect(&rows));
    std::set<std::string> logical;
    for (size_t i = 0; i < rows.size(); i++) {
        assert(rows[i].blk_device == base[i].blk_device + early);
        if (!base[i].logical_partition_name.empty()) {
            assert(rows[i].logical_partition_name == base[i].logical_partition_name + early);
            logical.insert(rows[i].logical_partition_name);
        }
    }
    assert(logical.size() == 8 && rows.size() == 19);
    if (!access("/lab-property", F_OK)) InitPropertySet("ro.boot.slot_suffix", "_b");
    ProcessKernelDt();
    ProcessKernelCmdline();
    ProcessBootconfig();
    assert(prop && attempts);
    const auto later = fs_mgr_get_slot_suffix();
    const int current = get_current_slot(), active = get_active_boot_slot();
    assert(active == 1 && (current == 0 || current == 1) && is_slot_marked_successful(current) == 1);
    assert(flags[0] == 0x72 && flags[1] == 0x67);
    dprintf(1, "MUYU-STAGE force=%d initRecovery=%d fsRecovery=%d mode=%d modules=%s fstab=%c "
               "cfg=%c early=%c later=%c current=%c active=b sources=%u\n",
            ForceNormalBoot(cmd, cfg), IsRecoveryMode(), InRecovery(), int(mode), modules.c_str(),
            regular ? 'Q' : (recovery ? 'R' : '-'), suffix[1], early.at(1), later.at(1), "ab"[current], attempts);
}
