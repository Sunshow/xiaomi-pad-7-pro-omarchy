// SPDX-License-Identifier: MIT
// Model fstab row selection. No filesystem or device access.
#include <cassert>
#include <iostream>
#include <string>
#include <set>
#include <vector>
#include <utility>
#include <algorithm>
struct Entry {
    std::string blk_device, logical_partition_name, fs_type, mount_point;
    struct {
        bool slot_select, slot_select_other, first_stage_mount, late_mount;
        bool formattable, vold_managed, recovery_only;
    } fs_mgr_flags;
};
using Fstab = std::vector<Entry>;
std::string reported;
void fs_mgr_get_boot_config(const std::string& k, std::string* val) {
    assert(k=="slot_suffix"); *val=reported;
}
std::string fs_mgr_get_slot_suffix();
// SLOT_READER
enum Mode { MOUNT_MODE_EARLY, MOUNT_MODE_LATE };
static bool IsMountPointMounted(const std::string& path) {
    // The fixture contains only slotselect entries and /data. Neither should
    // need a formattable first-stage retry.
    (void)path;
    assert(false);
    return false;
}
static std::set<std::string> select(const Fstab& rows, Mode mount_mode) {
    std::set<std::string> paths;
    for (const auto& current_entry : rows) {
        // MOUNT_FILTER
        assert(current_entry.mount_point!="/" && current_entry.mount_point!="/system");
        paths.insert(current_entry.blk_device);
    }
    return paths;
}
static Fstab table() {
    unsigned count;
    assert(std::cin>>count && count<=32);
    Fstab out;
    while (count--) {
        Entry e;
        auto& f=e.fs_mgr_flags;
        assert(std::cin >> e.blk_device >> e.fs_type >> e.mount_point >>
               f.slot_select >> f.slot_select_other >> f.first_stage_mount >>
               f.late_mount >> f.formattable >> f.vold_managed >> f.recovery_only);
        if(e.blk_device[0]!='/') e.logical_partition_name=e.blk_device;
        out.push_back(e);
    }
    return out;
}
int main() {
    auto first=table(), vendor=table();
    assert(first.size()==21 && vendor.size()==19);
    std::string name, early, later, current;
    while(std::cin>>name>>early>>later>>current) {
        Fstab one=first, two=vendor;
        reported="_"+early;
        assert(fs_mgr_update_for_slotselect(&one));
        std::set<std::string> logical;
        unsigned raw=0;
        for(const auto& e:one) {
            if(!e.fs_mgr_flags.first_stage_mount) continue;
            assert(e.blk_device.ends_with(reported));
            if(e.fs_type=="emmc") { ++raw; continue; }
            assert(e.blk_device==e.logical_partition_name);
            logical.insert(e.blk_device);
        }
        assert(raw==5 && logical.size()==8);
        reported="_"+later;
        assert(fs_mgr_update_for_slotselect(&two));
        const auto physical=select(two,MOUNT_MODE_EARLY);
        const auto data=select(two,MOUNT_MODE_LATE);
        std::set<std::string> expected;
        for(const auto& part:{"modem","dsp","bluetooth"})
            expected.insert(std::string("/dev/block/bootdevice/by-name/")+part+reported);
        assert(physical==expected && data.size()==1 &&
               *data.begin()=="/dev/block/bootdevice/by-name/userdata");
        std::cout<<"MOUNT "<<name<<" logical="<<early<<" firmware="<<later
                 <<" current="<<current<<" mismatch="<<(early!=later || later!=current)<<"\n";
    }
}
