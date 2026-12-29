// SPDX-License-Identifier: MIT
// The reference code sees a memory-only file and a fake Boot Control client.
// Serialize as the legacy string accepted by the real reference reader.
static constexpr int LOCK_EX=2;
enum class MergeStatus { NONE, UNKNOWN, SNAPSHOTTED, MERGING, CANCELLED };
struct Memory {
    bool block_file=false,block_hal=false;
    MergeStatus visible=MergeStatus::UNKNOWN;
    std::string calls;
};
static Memory model;
static const char *label(UpdateState state) {
    switch (state) {
    case UpdateState::None: return "none";
    case UpdateState::Initiated: return "initiated";
    case UpdateState::MergeCompleted: return "merge-completed";
    case UpdateState::MergeNeedsReboot: return "merge-needs-reboot";
    case UpdateState::Unverified: return "unverified";
    case UpdateState::Merging: return "merging";
    case UpdateState::MergeFailed: return "merge-failed";
    default: assert(false);
    }
}
static bool WriteStringToFileAtomic(const std::string& content,const std::string& key) {
    assert(key=="memory");
    model.calls+='F';
    if (model.block_file) return false;
    android::base::input=content;
    return true;
}
#define LIBSNAPSHOT_USE_HAL
