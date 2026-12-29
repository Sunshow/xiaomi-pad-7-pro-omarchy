// SPDX-License-Identifier: MIT
// In-memory mocks for the specific AOSP functions selected by replay.py.
// No Android interfaces, system control calls or opened files.
#include <algorithm>
#include <cassert>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using std::string;
struct bootloader_message { char command[32]{}, recovery[768]{}; };
struct Recorder {
    bootloader_message msg{};
    unsigned reads=0, requests=0, entered=0, user=0, stopped=0, next=0, power=0;
    bool dynamic=true, fail=false, fsck=false;
    string target;
};
static Recorder r;
static void strcopy(char *d,const char *s,size_t n) {
    assert(strlen(s)<n);
    memcpy(d,s,strlen(s)+1);
}
#define strlcpy strcopy
#define arraysize(x) (sizeof(x)/sizeof((x)[0]))
struct Silence { template<class T> Silence &operator<<(const T &) { return *this; } };
#define LOG(x) Silence{}
constexpr unsigned ANDROID_RB_POWEROFF=1, ANDROID_RB_RESTART2=2, ANDROID_RB_THERMOFF=3;
struct BuiltinArguments {};
template<typename T> struct Result {};
static bool read_bootloader_message(bootloader_message *buf,string *) {
    ++r.reads; *buf=r.msg; return true;
}
static bool write_bootloader_message(const bootloader_message &buf,string *) {
    ++r.requests;
    if (r.fail) return false;
    r.msg=buf;return true;
}
namespace android::base {
bool GetBoolProperty(const string &name,bool) {
    assert(name=="ro.boot.dynamic_partitions");return r.dynamic;
}
}
static std::vector<string> Split(const string &s,const string &sep) {
    assert(sep==",");
    std::vector<string> result;
    size_t at=0;
    while (true) {
        size_t end=s.find(',',at);
        result.push_back(s.substr(at,end-at));
        if (end==string::npos) return result;
        at=end+1;
    }
}
static void TurnOffBacklight() {}
static void StopSendingMessages() {++r.stopped;}
static void HandleUserspaceReboot() {++r.user;}
static void DoReboot(unsigned c,const string &,const string &target,bool fsck) {
    assert(r.next==1 && r.stopped==1 && r.entered==0);
    r.power=c; r.target=target; r.fsck=fsck;
}
struct ActionManager {
    static ActionManager &GetInstance() {static ActionManager a;return a;}
    void ClearQueue() {assert(!r.next);}
    void QueueEventTrigger(const string &name) {assert(name=="shutdown");++r.next;}
    template<class F> void QueueBuiltinAction(F f,const string &s) {
        assert(s=="shutdown_done" && r.next==1);
        f(BuiltinArguments{});
    }
};
static void EnterShutdown() {assert(r.power && r.stopped);++r.entered;}
#include "routing.inc"

int main() {
    unsigned trials=0;
    for (bool pending:{false,true}) for (bool fail:{false,true}) {
        const string old=pending?"bootonce-bootloader":"";
        auto sample=[&](const char *input,bool dynamic=true) {
            ++trials;r=Recorder{};r.fail=fail;r.dynamic=dynamic;
            strcopy(r.msg.command,old.c_str(),sizeof(r.msg.command));
            HandlePowerctlMessage(input);
            if (r.entered) assert(r.next==1 && r.stopped==1 && r.user==0);
            if (r.fail || !r.requests) assert(r.msg.command==old);
        };
        sample("reboot");
        assert(r.entered && r.power==2 && r.target.empty() && !r.reads && !r.requests);
        sample("reboot,userrequested");
        assert(r.entered && r.power==2 && r.target=="userrequested" && !r.reads && !r.requests);
        sample("shutdown,userrequested");
        assert(r.entered && r.power==1 && r.fsck && !r.reads && !r.requests);
        sample("shutdown,thermal");
        assert(r.entered && r.power==3 && !r.fsck && !r.reads && !r.requests);
        sample("reboot,userspace");
        assert(r.user==1 && !r.entered && !r.reads && !r.requests);
        sample("reboot,bootloader");
        assert(r.entered && r.target=="bootloader" && r.reads==1 && r.requests==unsigned(!pending));
        sample("reboot,fastboot",false);
        assert(r.entered && r.target=="bootloader" && r.reads==1 && r.requests==unsigned(!pending));
        sample("reboot,fastboot");
        assert(r.reads==0 && r.requests==1 && r.entered==unsigned(!fail));
        if (!fail) assert(r.target=="recovery" && string(r.msg.command)=="boot-recovery" &&
                          string(r.msg.recovery)=="recovery\n--fastboot\n");
        sample("reboot,recovery");
        assert(r.reads==1 && r.requests==unsigned(!pending) && r.entered==unsigned(pending || !fail));
        if (r.entered) assert(r.target=="recovery");
        sample("reboot,quiescent");
        assert(r.reads==1 && r.requests==unsigned(!pending) && r.entered==unsigned(pending || !fail));
        sample("other");
        assert(!r.user && !r.stopped && !r.entered && !r.reads && !r.requests);
        printf("PASS pending=%d fail=%d samples=11\n",pending,fail);
    }
    assert(trials==44);
    puts("PASS 44 shutdown routing cases, in-memory records only");
}
