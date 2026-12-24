// SPDX-License-Identifier: MIT
// Linked only in the QEMU test. Shim the small android-base string API
// used by the pinned Android 15 reader for this ASCII fixture.
#include <algorithm>
#include <functional>
#include <string_view>
#include <set>

namespace android::base {
std::vector<std::string_view> Split(std::string_view s, std::string_view delim) {
    assert(delim == "\n");
    std::vector<std::string_view> parts;
    for (;;) {
        const auto n = s.find('\n');
        parts.push_back(s.substr(0, n));
        if (n == s.npos) return parts;
        s.remove_prefix(n+1);
    }
}
std::string Trim(std::string_view s) {
    auto p = s.find_first_not_of(" \r\n\t");
    if (p == s.npos) return "";
    return std::string(s.substr(p, s.find_last_not_of(" \r\n\t")-p+1));
}
void ConsumePrefix(std::string_view *s, std::string_view prefix) {
    if (s->substr(0, prefix.size()) == prefix) s->remove_prefix(prefix.size());
}
void ConsumeSuffix(std::string_view *s, std::string_view suffix) {
    if (s->size() >= suffix.size() && s->substr(s->size()-suffix.size()) == suffix)
        s->remove_suffix(suffix.size());
}
std::string StringReplace(std::string_view s, std::string_view from, std::string_view to, bool all) {
    assert(all && !from.empty());
    std::string result;
    for (;;) {
        auto n = s.find(from);
        result.append(s.substr(0,n));
        if (n == s.npos) return result;
        result.append(to);
        s.remove_prefix(n+from.size());
    }
}
}

// AOSP_BOOTCONFIG_READER

static void test_consumers() {
    std::string suffix, board;
    assert(access("/lab-vendor", F_OK) == 0 && !strstr(cmd, "androidboot.slot"));
    assert(GetBootconfigFromString(cfg, "androidboot.hardware", &board) && board == "muyu-lab");
    assert(GetBootconfigFromString(cfg, "androidboot.slot_suffix", &suffix));
    assert(suffix == "_a" || suffix == "_b");
    unsigned count = 0;
    ImportBootconfigFromString(cfg, [&](const std::string &key, const std::string &value) {
        if (key == "androidboot.slot_suffix") {
            ++count;
            assert(value == suffix);
        }
    });
    assert(count == 1);
    // Synthetic GPT flag bytes, matching the two success bits and active B.
    flags[0] = 0x72;
    flags[1] = 0x67;
    config = suffix;
    prop = suffix.c_str();
    Fstab rows = base;
    assert(fs_mgr_update_for_slotselect(&rows));
    const int current = get_current_slot(), active = get_active_boot_slot();
    assert(rows.size() == 19 && current == (suffix == "_b") && active == 1);
    assert(is_slot_marked_successful(current) == 1);
    std::set<std::string> logical;
    for (size_t i = 0; i < rows.size(); ++i) {
        assert(rows[i].blk_device == base[i].blk_device + suffix);
        if (base[i].logical_partition_name.empty()) continue;
        assert(rows[i].logical_partition_name == base[i].logical_partition_name + suffix);
        logical.insert(rows[i].logical_partition_name);
    }
    assert(logical.size() == 8 && logical.count("mi_ext"+suffix) && logical.count("product"+suffix));
    prop = current ? "_a" : "_b";
    assert(get_current_slot() != unsigned(current) && get_active_boot_slot() == 1);
    prop = suffix.c_str();
    assert(flags[0] == 0x72 && flags[1] == 0x67);
    dprintf(1, "MUYU-REF rows=%zu logical=%zu current=%c active=B success=1 conflict=detected\n",
            rows.size(), logical.size(), current ? 'B' : 'A');
}
