// SPDX-License-Identifier: MIT
// All state only in memory. The only 'writes' here are counters and strings.
#include <cassert>
#include <charconv>
#include <iostream>
#include <memory>
#include <mutex>
#include <optional>
#include <sstream>
#include <string>
#define LOG(level) ignored
#define PLOG(level) ignored
static std::ostringstream ignored;
static std::optional<std::string> marker, checkpoint;
static bool noSwitch;
static unsigned rollbacks, checkpointWrites, marks;
static std::optional<bool> success;
static const std::string kMetadataCPFile="checkpoint";
static constexpr char kBootIndicatorPath[]="ota";
int fakeAccess(const char* p, int) {
    assert(p==kBootIndicatorPath);
    return marker ? 0 : -1;
}
struct FileStat {};
int fakeStat(const char* name, FileStat*) {
    assert(name==kMetadataCPFile);
    return checkpoint ? 0 : -1;
}
namespace android::base {
bool ReadFileToString(const std::string& path, std::string* result) {
    assert(path==kMetadataCPFile || path==kBootIndicatorPath);
    const auto& file=path==kMetadataCPFile ? checkpoint : marker;
    if(file) *result=*file;
    return file.has_value();
}
bool WriteStringToFile(const std::string& value, const std::string& path) {
    if(path=="rollback") { assert(value=="1"); ++rollbacks; }
    else { assert(path==kMetadataCPFile); checkpoint=value; ++checkpointWrites; }
    return true;
}
bool ParseInt(const std::string& s, int* out) {
    auto [end,ec]=std::from_chars(s.data(),s.data()+s.size(),*out);
    return ec==std::errc{} && end==s.data()+s.size();
}
std::string GetProperty(const std::string&, const std::string& fallback) { return fallback; }
}
struct BootControlClient {
    static std::unique_ptr<BootControlClient> WaitForService() {
        return std::make_unique<BootControlClient>();
    }
    int GetCurrentSlot() { return 0; }
    std::string GetSuffix(int n) { assert(n==0); return "_a"; }
    std::optional<bool> IsSlotMarkedSuccessful(int n) { assert(n==0); return success; }
    void MarkBootSuccessful() { ++marks; }
};
struct Status { bool good; static Status ok() {return {true};} };
Status error(const std::string&) { return {false}; }
Status error(int,const std::string&) { return {false}; }
bool isCheckpointing, needsCheckpointWasCalled;
std::mutex isCheckpointingLock;
enum class UpdateState { None, Unverified, Merging, MergeFailed, MergeCompleted };
static UpdateState state;
struct SnapshotManager {
    enum class Slot { Unknown, Source, Target };
    struct Device { std::string GetSlotSuffix() {return "_a";} } dev;
    Device* device_=&dev;
    auto LockShared() { return std::make_unique<int>(1); }
    UpdateState ReadUpdateState(int*) { return state; }
    std::string GetSnapshotBootIndicatorPath() { return kBootIndicatorPath; }
    std::string GetRollbackIndicatorPath() { return "rollback"; }
    bool IsSnapshotWithoutSlotSwitch() { return noSwitch; }
    static bool IsSnapshotManagerNeeded();
    std::string ReadUpdateSourceSlotSuffix();
    Slot GetCurrentSlot();
    bool NeedSnapshotsInFirstStageMount();
};
// REFERENCE
void snapshot(const char* label, const char* source, bool other, UpdateState s,
              bool expected, unsigned writes) {
    SnapshotManager sm;
    if(source) marker=source; else marker.reset();
    noSwitch=other; state=s; rollbacks=0;
    const bool needed=sm.IsSnapshotManagerNeeded() && sm.NeedSnapshotsInFirstStageMount();
    assert(needed==expected && rollbacks==writes);
    std::cout<<"PASS snap "<<label<<" snapshots="<<needed<<" rollback_marker="<<rollbacks<<"\n";
}
// These independent test calls exercise the predicates, not the full init sequence.
void cp(const char* label, std::optional<bool> good, const char* file, bool attempt,
        bool need, bool rollback, unsigned writes, unsigned requests) {
    checkpointWrites=marks=0;
    isCheckpointing=needsCheckpointWasCalled=false;
    success=good;
    if(file) checkpoint=file; else checkpoint.reset();
    if(attempt) assert(cp_markBootAttempt().good);
    assert(cp_needsRollback()==rollback);
    assert(cp_needsCheckpoint()==need);
    assert(cp_needsCheckpoint()==need);
    assert(cp_commitChanges().good);
    assert(writes==checkpointWrites && requests==marks);
    std::cout<<"PASS vold "<<label<<" need="<<need<<" rollback="<<rollback
             <<" counter_write="<<checkpointWrites<<" mark_if_committed="<<marks<<"\n";
}
int main() {
    using enum UpdateState;
    snapshot("missing",nullptr,false,None,false,0);
    snapshot("empty","",false,None,false,0);
    snapshot("source","_a",false,None,false,1);
    snapshot("source-no-switch","_a",true,None,true,0);
    snapshot("target-no-switch","_b",true,None,false,0);
    snapshot("target","_b",false,Unverified,true,0);
    snapshot("merging","_b",false,Merging,true,0);
    snapshot("failed","_b",false,MergeFailed,true,0);
    snapshot("finished","_b",false,MergeCompleted,false,0);
    cp("clean",true,nullptr,true,false,false,0,0);
    cp("unknown",std::nullopt,nullptr,true,false,false,0,0);
    cp("unconfirmed",false,nullptr,true,true,false,0,1);
    cp("retry-zero",true,"0",true,false,true,0,0);
    cp("retry-one",true,"1",true,false,true,1,0);
    cp("retry-two",true,"2",true,true,false,1,1);
    cp("source",true,"-1 _a",true,true,true,0,1);
    cp("other",true,"-1 _b",true,true,false,0,1);
    cp("pre-attempt",true,"1",false,true,false,0,1);
}
