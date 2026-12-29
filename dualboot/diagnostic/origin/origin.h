// SPDX-License-Identifier: MIT
// Observe the bootloader's inputs. The only output is a numeric classification.
// No interface can write an argument or pass a result to Android.
#pragma once
#include <charconv>
#include <string_view>
#include <string>
#include <array>
namespace origin {
using std::string_view;
struct Sizes { unsigned bytes; const char *short_pin, *long_pin; };
struct Report {
    unsigned path=0, labels=0, present=0, size=0, alg=0, digest=0, mode=0, conflict=0;
    unsigned refusal() const {
        if (conflict) return 731;
        if (labels!=9 || !(path&4)) return 732;
        if ((present&7)!=7) return 733;
        if (size!=1 || (alg!=1 && alg!=2) || digest!=1) return 734;
        return 0; // Diagnostic comparisons only. Never a boot permission.
    }
};
inline Report report;
inline unsigned kind=0, phase=0;

// This probe accepts only the bounded /proc/bootconfig syntax of this board.
// Refuse ambiguous sources, repeated names, lists and nested look-alikes.
template<class Hash> Report parse(string_view cfg,string_view cmd,bool android_dt,
                                  string_view platform,unsigned labels,const Sizes &ref,Hash hash) {
    Report out;
    out.labels=labels;
    if (cfg.empty() || cfg.size()>4094 || !cfg.ends_with('\n') || cfg.find('\0')!=cfg.npos ||
        cmd.empty() || cmd.size()>4094 || cmd.find('\0')!=cmd.npos) out.conflict|=1;
    if (cmd.find("androidboot.")!=cmd.npos || cmd.find("ro.boot.")!=cmd.npos) out.conflict|=2;
    if (android_dt) out.conflict|=4;
    constexpr string_view keys[]={"vbmeta.size","vbmeta.hash_alg","vbmeta.digest",
        "boot_devices","bootdevice","veritymode","verifiedbootstate","vbmeta.device_state",
        "vbmeta.avb_version","vbmeta.invalidate_on_error","vbmeta.device"};
    constexpr unsigned count=sizeof(keys)/sizeof(*keys);
    std::array<string_view,count> value{};
    unsigned seen=0;
    while (!cfg.empty()) {
        auto pos=cfg.find('\n');
        if (pos==cfg.npos) break;
        auto line=cfg.substr(0,pos);
        cfg.remove_prefix(pos+1);
        if (!line.starts_with("androidboot.")) { out.conflict|=8; continue; }
        line.remove_prefix(12);
        auto eq=line.find(" = \"");
        if (eq==line.npos || !line.ends_with('"') || line.size()<eq+6) {
            out.conflict|=8; continue;
        }
        auto key=line.substr(0,eq), v=line.substr(eq+4,line.size()-eq-5);
        if (key.empty() || key.find_first_of("\r\t =\"")!=key.npos ||
            v.empty() || v.find_first_of("\r\t\\\",")!=v.npos) {out.conflict|=8;continue;}
        if (key=="boot_device" || key=="android_dt_dir" || key=="super_partition" ||
            key=="vbmeta" || key.starts_with("boot_device.")) out.conflict|=16;
        for (unsigned i=0;i<count;i++) {
            if (key.starts_with(keys[i]) && key.size()>keys[i].size() && key[keys[i].size()]=='.')
                out.conflict|=16;
            if (key!=keys[i]) continue;
            if (seen&(1U<<i)) out.conflict|=32;
            else {value[i]=v;seen|=1U<<i;}
        }
    }
    out.present=seen&511;
    if (value[4]=="1d84000.ufshc") out.path|=1;
    if (value[3]=="soc/1d84000.ufshc") out.path|=2;
    if (!platform.empty() && platform==value[3]) out.path|=4;
    if (!platform.empty() && platform==value[4]) out.path|=8;
    if (platform=="soc/1d84000.ufshc") out.path|=16;
    if (platform=="soc@0/1d84000.ufshc") out.path|=32;
    if (value[3]=="soc@0/1d84000.ufshc") out.path|=64;
    if (value[4]=="soc/1d84000.ufshc") out.path|=128;
    if (!value[0].empty()) {
        unsigned size=0;
        auto end=value[0].data()+value[0].size();
        auto result=std::from_chars(value[0].data(),end,size);
        out.size=result.ec!=std::errc{} || result.ptr!=end || !size || value[0][0]=='0'
                 ?3:size==ref.bytes?1:2;
    }
    out.alg=value[1].empty()?0:value[1]=="sha256"?1:value[1]=="sha512"?2:3;
    if (!value[2].empty()) {
        unsigned len=out.alg==1?64:out.alg==2?128:0;
        if (len!=value[2].size() || value[2].find_first_not_of("0123456789abcdef")!=value[2].npos)
            out.digest=3;
        else
            out.digest=hash(value[2],out.alg==1?ref.short_pin:ref.long_pin)?1:2;
    }
    if (value[5]=="enforcing") out.mode|=1;
    if (value[6]=="orange") out.mode|=2;
    if (value[7]=="unlocked") out.mode|=4;
    if (seen&512) out.mode|=8;
    if (seen&1024) out.mode|=16;
    if (value[5]=="eio") out.mode|=32;
    if (value[6]=="green") out.mode|=64;
    if (value[7]=="locked") out.mode|=128;
    return out;
}

// Further classify the broad bit used since M40. Keep all old stop conditions.
inline void classify(string_view line,unsigned stage) {
    auto has=[&](string_view k){return line.find(k)!=line.npos;};
    phase|=stage;
    bool direct=has("ufsh") || has("ufs:") || has("UFS") || has("1d84000.") || has("ufs-");
    if (!direct) kind|=1;
    if (has("1d84000.")) kind|=2;
    if (has("probe") || has("bind")) kind|=4;
    if (has("error") && !has("failed") && !has("Failed")) kind|=8;
    if (has("supply") || has("power") || has("voltage")) kind|=16;
    if (has("firmware") || has("load") || has("property")) kind|=32;
    if (has("scsi") || has("SCSI") || has("lun") || has("LUN")) kind|=64;
    if (direct && !has("1d84000.")) kind|=128;
    if (has("irq") || has("IRQ") || has("mcq") || has("MCQ")) kind|=256;
}
} // namespace origin
