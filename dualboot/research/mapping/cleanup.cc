// SPDX-License-Identifier: MIT
// Data-only doubles. No disk, device mapper, binder or property service.
#include <cassert>
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
#include <vector>

struct Quiet {
    template<class T> Quiet& operator<<(const T&) { return *this; }
};
#define LOG(x) Quiet()
#define PLOG(x) Quiet()
#define CHECK(x) assert(x)
#define TEST_AND_RETURN(x) do { if (!(x)) return; } while (0)
enum class UpdateState {
    None, Initiated, Unverified, Merging, MergeNeedsReboot, MergeCompleted, MergeFailed, Cancelled
};
enum class ErrorCode { kSuccess, kError, kDeviceCorrupted };
enum class DmDeviceState { ACTIVE, INACTIVE };
namespace android {
namespace base {
static std::string input;
bool ReadFileToString(const std::string&, std::string* out) {
    if (input == "absent") return false;
    *out = input;
    return true;
}
}
namespace snapshot { enum class MergeFailureCode { Ok }; }
}
using android::snapshot::MergeFailureCode;
struct LockedFile {};
struct SnapshotUpdateStatus {
    UpdateState value{};
    void set_state(UpdateState state) { value = state; }
    UpdateState state() const { return value; }
    // Limit fixtures to missing files and the legacy strings. No protobuf parser.
    bool ParseFromString(const std::string&) { return false; }
};
struct Stats {
    void set_merge_failure_code(MergeFailureCode) {}
    void set_state(UpdateState) {}
};
struct SnapshotManager {
    int removed = 0, inspected = 0, calls = 0;
    bool stale = false, without_switch = false;
    enum class Slot { Target, Unknown };
    struct Device {
        int slot = -1;
        std::string GetSlotSuffix() const { return slot == 0 ? "_a" : "_b"; }
    };
    Device device;
    Device* device_ = &device;
    struct Mapper {
        DmDeviceState GetState(const std::string&) const { return DmDeviceState::ACTIVE; }
    } dm_;
    SnapshotUpdateStatus ReadSnapshotUpdateStatus(LockedFile*);
    UpdateState ReadUpdateState(LockedFile*);
    std::string GetStateFilePath() { return "memory"; }
    std::unique_ptr<LockedFile> LockExclusive() { return std::make_unique<LockedFile>(); }
    bool IsSnapshotWithoutSlotSwitch() { return without_switch; }
    bool CancelUpdate();
    bool TryCancelUpdate(bool*);
    void RemoveInvalidSnapshots(LockedFile*);
    bool RemoveAllUpdateState(LockedFile*) { assert(false); return false; }
    Slot GetCurrentSlot() { return Slot::Unknown; }
    bool ListSnapshots(LockedFile*, std::vector<std::string>* list, const std::string& suffix) {
        assert(suffix == (device.slot == 0 ? "_a" : "_b"));
        ++inspected;
        if (stale) list->push_back("stale"+suffix);
        return true;
    }
    bool IsSnapshotDevice(const std::string&) { return false; }
    bool DeleteSnapshot(LockedFile*, const std::string& name) {
        assert(name == (device.slot == 0 ? "stale_a" : "stale_b"));
        ++removed;
        return true;
    }
    MergeFailureCode ReadMergeFailureCode() { return MergeFailureCode::Ok; }
    void SetMergeStatsFeatures(Stats*) {}
    // The result of polling/merging is an input. No actual merge takes place.
    template<class A, class B> UpdateState ProcessUpdateState(A, B) {
        ++calls;
        LockedFile token;
        return ReadUpdateState(&token);
    }
};
struct Boot {
    int current, marked = -1, count = 0;
    bool confirmed = true;
    int GetCurrentSlot() { return current; }
    bool IsSlotMarkedSuccessful(int slot) { assert(slot == current); return confirmed; }
    void MarkSlotUnbootable(int slot) { ++count; marked = slot; }
};
struct Processor {
    int calls = 0;
    ErrorCode result = ErrorCode::kSuccess;
    void ActionComplete(void*, ErrorCode code) { ++calls; result = code; }
};
struct CleanupPreviousUpdateAction {
    Boot* boot_control_;
    SnapshotManager* snapshot_;
    Stats* merge_stats_;
    Processor* processor_;
    bool kIsRecovery = false, running_ = true, cancel_failed_ = false;
    int waiting = 0, retry = 0, merge = 0;
    void CheckSlotMarkedSuccessfulOrSchedule();
    void WaitForMergeOrSchedule();
    void AcknowledgeTaskExecuted() {}
    void ScheduleWaitMarkBootSuccessful() { ++waiting; }
    // Supply successful metadata mount and omit asynchronous delay.
    void CheckForMergeDelay() { WaitForMergeOrSchedule(); }
    void OnMergePercentageUpdate() {}
    void BeforeCancel() {}
    void InitiateMergeAndWait() { ++merge; }
    void ScheduleWaitForMerge() { ++retry; }
};

// PINNED FUNCTIONS

int main() {
    for (int slot : {0, 1}) {
        for (std::string label : {"absent", "none", "initiated", "unverified", "merging",
                                  "merge-needs-reboot", "merge-completed", "merge-failed",
                                  "cancelled", "waiting", "stale", "without-switch"}) {
            Boot boot{slot};
            SnapshotManager snapshots;
            snapshots.device.slot = slot;
            Stats stats;
            Processor processor;
            CleanupPreviousUpdateAction task{&boot, &snapshots, &stats, &processor};
            boot.confirmed = label != "waiting";
            snapshots.stale = label == "stale";
            snapshots.without_switch = label == "without-switch";
            android::base::input = label;
            if (snapshots.stale || snapshots.without_switch) android::base::input = "absent";
            if (!boot.confirmed) android::base::input = "merge-completed";
            task.CheckSlotMarkedSuccessfulOrSchedule();
            const bool complete = label == "merge-completed";
            assert(boot.count == int(complete));
            assert(boot.marked == (complete ? 1-slot : -1));
            assert(snapshots.calls == int(boot.confirmed));
            assert(snapshots.inspected == int(label == "absent" || label == "none" || label == "stale"));
            assert(snapshots.removed == int(snapshots.stale));
            assert(task.waiting == int(!boot.confirmed));
            assert(task.merge == int(label == "unverified"));
            assert(task.retry == int(label == "merging"));
            assert(processor.calls + task.waiting + task.merge + task.retry == 1);
            auto expected = ErrorCode::kSuccess;
            if (label == "merge-needs-reboot" || snapshots.without_switch) expected = ErrorCode::kError;
            if (label == "merge-failed") expected = ErrorCode::kDeviceCorrupted;
            assert(processor.result == expected);
            printf("PASS cleanup current=%c state=%s mark_unbootable=%c remove_stale=%d wait=%d\n",
                   'a'+slot, label.c_str(), complete ? 'a'+boot.marked : '-',
                   snapshots.removed, task.waiting);
        }
    }
}
