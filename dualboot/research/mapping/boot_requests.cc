// SPDX-License-Identifier: MIT
// Memory-only collaborators. No real preferences, slot interfaces or Android services.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>
using std::string;
struct Log { template<class T> Log& operator<<(const T&) { return *this; } };
#define LOG(x) Log()
#define TEST_AND_RETURN_FALSE(x) do {if(!(x)) return false;} while (false)
struct Error {};
bool LogAndSetGenericError(Error*,int,const char*,const char*) {return false;}
struct ApexInfo {};
struct Apex { void AllocateSpace(const std::vector<ApexInfo>&) {assert(false);} };
enum class OTAResult { NOT_ATTEMPTED, OTA_SUCCESSFUL, ROLLED_BACK, UPDATED_NEED_REBOOT };
enum class UpdateStatus { IDLE, UPDATED_NEED_REBOOT, CLEANUP_PREVIOUS_UPDATE };
UpdateStatus UpdateStatusToString(UpdateStatus s) {return s;}
enum Key {kPrefsBootId,kPrefsUpdateCompletedOnBootId,kPrefsPreviousSlot,kPrefsPreviousVersion};
namespace utils { bool GetBootId(string* b) {*b="now"; return true;} }
struct PrefsInterface {
    std::optional<string> marker;
    string last="old";
    int previous=0;
    bool fail_missing=false;
    bool Exists(Key k) {assert(k==kPrefsUpdateCompletedOnBootId); return marker.has_value();}
    bool GetString(Key k,string* v) {
        if(k==kPrefsBootId) *v=last;
        else if(k==kPrefsPreviousVersion) *v="same-build";
        else {assert(k==kPrefsUpdateCompletedOnBootId); if(!marker) return false; *v=*marker;}
        return true;
    }
    bool GetInt64(Key k,int64_t* v) {
        assert(k==kPrefsPreviousSlot);
        if(previous<0) return false;
        *v=previous;
        return true;
    }
    bool Delete(Key k) {
        if(k==kPrefsUpdateCompletedOnBootId) {
            if(!marker && fail_missing) return false;
            marker.reset();
        } else {assert(k==kPrefsPreviousSlot);previous=-1;}
        return true;
    }
};
struct Processor {
    bool running=false;
    unsigned enqueued=0;
    bool IsRunning() const {return running;}
    void EnqueueAction(int type) {assert(type==1);++enqueued;}
    void set_delegate(void*) {}
    void StartProcessing() {assert(enqueued==1);running=true;}
};
struct Hardware {
    void SetWarmReset(bool v) {assert(!v);}
    void SetVbmetaDigestForInactiveSlot(bool v) {assert(v);}
};
struct BootControlInterface {using Slot=int;};
using Slot=BootControlInterface::Slot;
struct Response {
    bool ok,success;
    string errMsg;
    bool IsOk() const {return ok;}
};
struct Module {
    int current=0, active=1;
    bool accept=true,transport=true,confirmed=true;
    string calls;
    Response SetActiveBootSlot(Slot slot) {
        assert(slot==current);
        calls+="S";
        if(accept) active=slot;
        return {true,accept,{}};
    }
    Response MarkBootSuccessful() {
        calls+="M";
        return {transport,confirmed,{}};
    }
};
namespace base {
template<class T> using Callback=std::function<T>;
template<class F> auto Bind(F f,bool success) {return [=](){f(success);};}
}
template<class F> F Bind(F f) {return f;}
#define FROM_HERE 0
namespace brillo {
// Record the service result separately from acceptance of the callback task.
struct MessageLoop {
    static constexpr int kTaskIdNull=0;
    static inline bool accept=true;
    static inline std::function<void()> queued;
    static MessageLoop* current() {static MessageLoop m;return &m;}
    int PostTask(int,std::function<void()> task) {
        if(!accept) return kTaskIdNull;
        queued=std::move(task);
        return 1;
    }
};
}
struct BootControlAndroid {
    Module* module_;
    bool SetActiveBootSlot(Slot);
    bool MarkBootSuccessfulAsync(base::Callback<void(bool)>);
    Slot GetCurrentSlot() const {return module_->current;}
    int SlotName(Slot n) {return n;}
    BootControlAndroid* GetDynamicPartitionControl() {return this;}
    int GetCleanupPreviousUpdateAction(BootControlAndroid*,PrefsInterface*,void*) {return 1;}
    bool ResetUpdate(PrefsInterface*) {return true;}
};
struct UpdateAttempterAndroid {
    PrefsInterface* prefs_;
    Processor* processor_;
    BootControlAndroid* boot_control_;
    Hardware* hardware_;
    Apex* apex_handler_android_=nullptr;
    UpdateStatus status_=UpdateStatus::IDLE;
    std::optional<OTAResult> after{};
    string GetCurrentBuildVersion() const {return "same-build";}
    void SetStatusAndNotify(UpdateStatus s) {status_=s;}
    void UpdateStateAfterReboot(OTAResult r) {after=r;}
    Slot GetCurrentSlot() const;
    bool UpdateCompletedOnThisBoot() const;
    bool OTARebootSucceeded() const;
    OTAResult GetOTAUpdateResult() const;
    bool ClearUpdateCompletedMarker();
    void Init();
    void ScheduleCleanupPreviousUpdate();
    bool ResetStatus(Error*);
    bool resetShouldSwitchSlotOnReboot(Error*);
};

// INSERT AOSP FUNCTIONS

int main() {
    using enum OTAResult;
    for(int slot:{0,1}) {
        for(int i=0;i<5;i++) {
            PrefsInterface prefs;
            prefs.previous=i==1?1-slot:i==2?-1:slot;
            if(i==3) prefs.marker="old";
            if(i==4) prefs.marker=prefs.last="now";
            Module model;
            model.current=slot;
            model.active=1-slot;
            Processor proc;
            BootControlAndroid boot{&model};
            Hardware hw;
            UpdateAttempterAndroid engine{&prefs,&proc,&boot,&hw};
            engine.Init();
            assert(model.calls.empty() && model.active==1-slot);
            if(i==4) {
                assert(engine.status_==UpdateStatus::UPDATED_NEED_REBOOT && !engine.after && !proc.running);
            } else {
                assert(proc.enqueued==1 && proc.running);
                assert(engine.after==(i==1?OTA_SUCCESSFUL:i==3?ROLLED_BACK:NOT_ATTEMPTED));
            }
            printf("PASS startup current=%c previous=%d case=%d cleanup_queued=%u direct_calls=0\n",
                   'a'+slot,prefs.previous,i,proc.enqueued);
        }
        for(const char* c:{"idle","busy","cleanup","pending","explicit","set-fails",
                           "transport-fails","post-fails","reply-false","delete-missing"}) {
            string which=c;
            using Loop=brillo::MessageLoop;
            Loop::queued=nullptr;
            Loop::accept=which!="post-fails";
            Module model;
            model.current=slot;
            model.active=1-slot;
            model.accept=which!="set-fails";
            model.transport=which!="transport-fails";
            model.confirmed=which!="reply-false";
            Processor proc;
            proc.running=which=="busy";
            PrefsInterface prefs;
            prefs.marker="now";
            prefs.previous=slot;
            prefs.fail_missing=which=="delete-missing";
            BootControlAndroid boot{&model};
            Hardware hw;
            Error error;
            UpdateAttempterAndroid engine{&prefs,&proc,&boot,&hw};
            engine.status_=which=="idle" || which=="explicit"?UpdateStatus::IDLE:
                which=="cleanup"?UpdateStatus::CLEANUP_PREVIOUS_UPDATE:UpdateStatus::UPDATED_NEED_REBOOT;
            bool ok=which=="explicit"?engine.resetShouldSwitchSlotOnReboot(&error):engine.ResetStatus(&error);
            if(Loop::queued) Loop::queued();
            bool none=which=="idle" || which=="busy" || which=="cleanup" || which=="delete-missing";
            assert(model.calls==(none?"":which=="set-fails"?"S":"SM"));
            assert(model.active==((none || which=="set-fails")?1-slot:slot));
            assert(ok==(which=="idle" || which=="pending" || which=="explicit" || which=="reply-false"));
            printf("PASS reset current=%c case=%s calls=%s active=%c returned=%d\n",
                   'a'+slot,c,model.calls.empty()?"-":model.calls.c_str(),'a'+model.active,ok);
        }
    }
}
