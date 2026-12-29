// SPDX-License-Identifier: MIT
// Only normal partition nodes on the inventoried UFS target. No controller
// commands, no full-disk loop, no writes and no data or metadata partition.
#include "mounts.h"
namespace selection {
static unsigned mounted(System &sys,dev_t system,dev_t vendor) {
    if (unsigned code=after(system,vendor)) return code;
    auto acquire=[&](unsigned i,int &fd,dev_t &original) {
        if (i>=3 || !sys.clean() || !returncheck::disk_ok(sys,4)) return false;
        const auto &p=parts[i];
        if (p.num!=(i==0?9U:i==1?6U:7U)) return false;
        std::string n=std::to_string(p.num), node="sde"+n;
        std::string base="/sys/class/block/"+node;
        std::string dev="8:"+std::to_string(64+p.num);
        auto ev=sys.get(base+"/uevent");
        if (!sys.same(base,returncheck::path(4)+"/"+node) ||
            !sys.same(base,"/sys/dev/block/"+dev) || sys.get(base+"/dev")!=dev+"\n" ||
            sys.get(base+"/start")!=std::to_string(p.start)+"\n" ||
            sys.get(base+"/size")!=std::to_string(p.sectors)+"\n" ||
            sys.get(base+"/partition")!=n+"\n" || !volumes::items(base+"/holders") ||
            !only_field(ev,"DEVTYPE","partition") || !only_field(ev,"PARTNAME",p.name) ||
            !only_field(ev,"DEVNAME",node) || !only_field(ev,"PARTN",n) ||
            !quiet(sys.get(base+"/stat"))) return false;
        std::string loop="/sys/block/loop"+std::to_string(8+i);
        if (sys.get(loop+"/size")!="0\n" || sys.get(loop+"/dev")!="7:"+std::to_string(8+i)+"\n" ||
            !volumes::items(loop+"/holders")) return false;
        original=makedev(8,64+p.num);
        const char *tmp="/dev/physical-check";
        if (mknod(tmp,S_IFBLK|0400,original)) return false;
        fd=open(tmp,O_RDONLY|O_NOFOLLOW|O_DIRECT|O_EXCL|O_CLOEXEC);
        int error=errno;
        if (unlink(tmp)) return false;
        if (fd<0) {errno=error;return false;}
        return true;
    };
    unsigned result=firmware(vendor,acquire);
    if (!result && !sys.clean()) return 685;
    if (!result) progress.checks|=4;
    return result;
}
}
