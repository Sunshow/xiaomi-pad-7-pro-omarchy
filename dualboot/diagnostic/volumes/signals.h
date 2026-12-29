// SPDX-License-Identifier: MIT
// Cumulative categories only. Don't retain or display kernel text.
#include <string_view>
constexpr unsigned category40(std::string_view s) {
    auto has=[&](const char *k){return s.find(k)!=std::string_view::npos;};
    const bool ufs=has("ufs") || has("UFS") || has("1d84000.");
    unsigned mask=0;
    if (ufs && (has("failed") || has("error") || has("Failed") || has("not ready"))) {
        mask|=1;
        if (has("-517") || has("defer") || has("supplier")) mask|=2;
        if (has("clock") || has("clk") || has("regulator") || has("vcc") || has("icc")) mask|=4;
        if (has("phy") || has("PHY") || has("link") || has("UIC")) mask|=8;
        if (has("qos") || has("QoS") || has("firmware") || has("attribute")) mask|=16;
    }
    if (ufs && (has("timed out") || has("timeout waiting") || has("fatal error") ||
                has("reset failed") || has("abort failed"))) mask|=32;
    if (has("I/O error") || has("blk_update_request:") || has("critical medium error") ||
        has("SCSI error") || has("Buffer I/O") || has("rejecting I/O")) mask|=64;
    if (has("Unhandled context fault") || has("SMMU fault") || has("WARNING: CPU:") ||
        has("BUG:") || has("erofs: error") || has("EROFS-fs error")) mask|=128;
    return mask;
}
static_assert(category40("ufshcd failed to get clk -517")==7);
static_assert(category40("ufs: link error")==9);
static_assert(category40("UFS error reading firmware")==17);
static_assert(category40("UFS timed out")==32);
static_assert(category40("blk_update_request: I/O error")==64);
static_assert(category40("WARNING: CPU:")==128);
static_assert(category40("unrelated clock error")==0);
