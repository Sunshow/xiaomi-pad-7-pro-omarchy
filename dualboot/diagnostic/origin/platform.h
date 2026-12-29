// SPDX-License-Identifier: MIT
// Use verified inventory names only. Resolve the nearest platform ancestor
// as in AOSP android-15.0.0_r1 init/devices.cpp. Do not create symlinks.
namespace origin {
#include "match.inc"
static string controller(const string &node) {
    char dest[PATH_MAX];
    if (!realpath(node.c_str(),dest)) return {};
    string path=dest;
    constexpr string_view long_prefix="/sys/devices/platform/", short_prefix="/sys/devices/";
    if (!path.starts_with(short_prefix)) return {};
    while (path.size()>short_prefix.size()) {
        path.resize(path.rfind('/'));
        if (!realpath((path+"/subsystem").c_str(),dest)) continue;
        if (strcmp(dest,"/sys/bus/platform") && strcmp(dest,"/sys/bus/amba")) continue;
        if (!volumes::exists_same(path,test38::ctrl)) return {};
        return path.substr(path.starts_with(long_prefix)?long_prefix.size():short_prefix.size());
    }
    return {};
}

static void inspect() {
    char cfg[4096],cmd[4096];
    if (!read_input("/proc/bootconfig",cfg,sizeof(cfg)) || !read_input("/proc/cmdline",cmd,sizeof(cmd))) {
        report.conflict|=64;return;
    }
    string platform=controller(test38::part);
    unsigned matches=0;
    if (!platform.empty()) {
        for (auto name:{"boot_a","dtbo_a","init_boot_a","metadata","recovery_a","super",
                        "vbmeta_a","vbmeta_system_a","vendor_boot_a"}) {
            unsigned seen=0;
            for (auto &p:labels) {
                if (strcmp(name,p.name)) continue;
                string node="/sys/class/block/sd"+string(1,char('a'+p.lun))+std::to_string(p.index);
                if (controller(node)==platform) ++seen;
            }
            if (seen==1) ++matches;
        }
    }
    bool dt=access(DT34 "/firmware/android",F_OK)==0 || errno!=ENOENT;
    report=parse(cfg,cmd,dt,platform,matches,stock,[](string_view data,const char *pin) {
        return selection::hash(data.data(),data.size(),pin);
    });
}
} // namespace origin
