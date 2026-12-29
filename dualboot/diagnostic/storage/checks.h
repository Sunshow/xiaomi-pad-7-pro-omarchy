// SPDX-License-Identifier: MIT
// Shared comparisons. No path or I/O from user input or boot parameters.
#include <array>
#include <charconv>
#include <string>
#include <string_view>
#include <zlib.h>

using std::string;
using std::string_view;
namespace test38 {
constexpr unsigned long long length=11274289152ULL;
constexpr char ctrl[]="/sys/bus/platform/devices/1d84000.ufshc";
constexpr char disk[]="/sys/class/block/sda";
constexpr char part[]="/sys/class/block/sda31";

inline bool decimal(string_view s,unsigned &value) {
    if (s.empty() || (s.size()>1 && s.front()=='0')) return false;
    auto last=s.data()+s.size();
    auto r=std::from_chars(s.data(),last,value);
    return r.ec==std::errc{} && r.ptr==last;
}
inline bool device(string_view id,unsigned &major_id,unsigned &minor_id) {
    if (!id.ends_with('\n')) return false;
    id.remove_suffix(1);
    auto n=id.find(':');
    return n!=string_view::npos && decimal(id.substr(0,n),major_id) &&
           decimal(id.substr(n+1),minor_id) && major_id==259 && minor_id>0 && minor_id<1048576;
}
inline bool quiet(string_view stats) {
    unsigned long long fields[17]{};
    for (auto &v:fields) {
        auto pos=stats.find_first_not_of(" \t");
        if (pos==string_view::npos) return false;
        stats.remove_prefix(pos);
        auto r=std::from_chars(stats.data(),stats.data()+stats.size(),v);
        if (r.ec!=std::errc{}) return false;
        stats.remove_prefix(r.ptr-stats.data());
        if (stats.empty() || (stats.front()!=' ' && stats.front()!='\t' && stats.front()!='\n')) return false;
    }
    // Writes and discards only. Read requests may still be finishing.
    return stats=="\n" && !fields[4] && !fields[5] && !fields[6] && !fields[7] &&
           !fields[11] && !fields[12] && !fields[13] && !fields[14];
}
struct Layout { const char *name, *num, *start, *size; };
constexpr Layout required[]={
    {"super","31","1671168\n","22020096\n"},
    {"userdata","32","23691264\n","203470848\n"},
    {"linux","33","227162112\n","268437464\n"}
};
inline bool only_field(const string &event,const string &key,const string &value) {
    string data="\n"+event, marker="\n"+key+"=";
    auto n=data.find(marker);
    return n!=string::npos && data.find(marker,n+1)==string::npos &&
           data.compare(n,marker.size()+value.size()+1,marker+value+"\n")==0;
}
template<class Reader> unsigned layout(Reader &r,unsigned &maj,unsigned &min) {
    if (!r.same(string(ctrl)+"/of_node","/sys/firmware/devicetree/base/soc/ufshc@1d84000") ||
        !r.same(string(ctrl)+"/host0/target0:0:0/0:0:0:0/block/sda",disk)) return 421;
    if (r.get(string(ctrl)+"/attributes/boot_lun_enabled")!="0x00000002\n") return 422;
    if (r.get(string(disk)+"/size")!="495599616\n" || r.get(string(disk)+"/dev")!="8:0\n" ||
        r.get(string(disk)+"/queue/logical_block_size")!="4096\n") return 423;
    if (!r.unique()) return 424;
    unsigned code=425;
    for (const auto &item:required) {
        string base=string(disk)+item.num;
        auto ev=r.get(base+"/uevent");
        if (!r.same(base,string(disk)+"/sda"+item.num) ||
            !only_field(ev,"DEVTYPE","partition") || !only_field(ev,"PARTNAME",item.name) ||
            !only_field(ev,"PARTN",item.num) || r.get(base+"/partition")!=string(item.num)+"\n" ||
            r.get(base+"/start")!=item.start || r.get(base+"/size")!=item.size) return code;
        ++code;
    }
    string id=r.get(string(part)+"/dev");
    if (!device(id,maj,min) || !r.same(part,"/sys/dev/block/"+id.substr(0,id.size()-1))) return 428;
    if (!r.clean()) return 429;
    return 0;
}
template<class Reader> unsigned compare(Reader &r,unsigned &count) {
    alignas(4096) unsigned char b[4096];
    static_assert(sizeof(samples)/sizeof(*samples)==30);
    off_t previous=0;
    for (const auto &s:samples) {
        if (s.offset<1048576 || s.offset%4096 || s.offset>off_t(length-4096) ||
            s.offset<=previous) return 441;
        if (!r.page(b,s.offset)) return 442;
        if (crc32(0,b,sizeof(b))!=s.sum) return 443;
        previous=s.offset;
        ++count;
    }
    return count==30?0:444;
}
}
