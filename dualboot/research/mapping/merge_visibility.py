# SPDX-License-Identifier: MIT
"""Exercise status publication, ordering and cleanup in a temporary ASan/UBSan build."""
from pathlib import Path
import sys
from hashlib import sha256

def change(s,old,new):
    if s.count(old)!=1:raise ValueError(old)
    return s.replace(old,new)

def main():
    wd=Path.cwd()
    if not (__debug__ and Path("/.dockerenv").exists() and Path("/tmp") in wd.parents and
            wd.name=="mapping26" and wd.parent.name.startswith("bundle-m40.")):
        raise SystemExit("isolated lab required")
    for path,pin in (("replay.py","9408a090ecff22bcd5e395aa7c61430ec532388a016c4f5241666bd2c1fa5dc2"),
                     ("cleanup.py","37e2f13c50baf0082362b3979198b07af4e2086bcf965779d5637a4cddfe4cee"),
                     ("cleanup.cc","e157c3e0dfc72effe47077afdc78dc59692e8afa522b19d9414bd93e4f7bbe90")):
        if sha256(Path(path).read_bytes()).hexdigest()!=pin:raise ValueError(path)
    sys.path.insert(0,str(wd))
    import cleanup
    from replay import require,program
    base=cleanup.build()
    from check_slot_consumers import function
    snap=Path("snapshot.cpp").read_text()
    write=function(snap,"bool SnapshotManager::WriteSnapshotUpdateStatus(")
    body=function(snap,"auto SnapshotManager::CheckMergeState(LockedFile* lock,")
    start=body.index("    SnapshotUpdateStatus update_status")
    branch=body[start:body.index("        case UpdateState::Merging:")]
    require("case UpdateState::None:" in branch and "case UpdateState::MergeCompleted:" in branch and
            "return MergeResult(update_status.state());" in branch,"direct states")
    require("SetBootControlMergeStatus" in write and all(x not in write for x in ("open(","system(","/dev/")),"I/O")
    code=change(base,"struct LockedFile {};",Path("merge_visibility.cc").read_text()+
        "\nstruct LockedFile { int lock_mode() const {return LOCK_EX;} };")
    code=change(code,"    UpdateState value{};","""    UpdateState value{};
    bool SerializeToString(std::string *s) const { *s=label(value);return true; }""")
    code=change(code,"    struct Device {","""    bool WriteSnapshotUpdateStatus(LockedFile*,const SnapshotUpdateStatus&);
    struct Device {
        bool SetBootControlMergeStatus(MergeStatus s) {
            model.calls+='H';
            if (model.block_hal) return false;
            model.visible=s;return true;
        }""")
    code=change(code,"        return ReadUpdateState(&token);","""        auto* lock=&token;
        using MergeResult=UpdateState;
"""+branch+"""        default: return update_status.state();
        }""")
    code=code[:code.index("int main()")]+write+r'''
int main() {
    using S=UpdateState;
    using H=MergeStatus;
    LockedFile token;
    for (auto s : {S::None,S::MergeCompleted,S::Initiated,S::MergeNeedsReboot,
                   S::Unverified,S::Merging,S::MergeFailed}) {
        for (int fault : {0,1,2}) {
            SnapshotManager store;
            model={};
            model.block_file=fault==1;
            model.block_hal=fault==2;
            android::base::input="absent";
            bool ok=store.WriteSnapshotUpdateStatus(&token,SnapshotUpdateStatus{s});
            H expected=s==S::Unverified?H::SNAPSHOTTED:
                       (s==S::Merging || s==S::MergeFailed)?H::MERGING:H::NONE;
            const bool first=expected!=H::NONE;
            assert(ok==(fault==0));
            assert(model.calls==(first?(fault==2?"H":"HF"):(fault==1?"F":"FH")));
            assert(model.visible==((fault==2 || (!first && fault==1))?H::UNKNOWN:expected));
            assert(android::base::input==((fault==1 || (first && fault==2))?"absent":label(s)));
            printf("PASS order %s fault=%d calls=%s status=%d\n",label(s),fault,
                   model.calls.c_str(),int(model.visible));
        }
    }
    for (int slot : {0,1}) for (int scenario : {0,1,2,3}) {
        Boot boot{slot};
        SnapshotManager store;
        store.device.slot=slot;
        android::base::input="absent";
        model={};
        if (scenario==0) model.visible=H::NONE; // no state file + independently observed HAL value
        else assert(store.WriteSnapshotUpdateStatus(&token,
                    SnapshotUpdateStatus{scenario==1?S::None:S::MergeCompleted}));
        assert(model.visible==H::NONE);
        boot.confirmed=scenario!=3;
        Stats stats;
        Processor processor;
        CleanupPreviousUpdateAction task{&boot,&store,&stats,&processor};
        task.CheckSlotMarkedSuccessfulOrSchedule();
        const bool request=scenario==2;
        assert(boot.count==int(request) && boot.marked==(request?1-slot:-1));
        assert(task.waiting==int(!boot.confirmed));
        printf("PASS cleanup current=%c file=%s confirmed=%d reported=NONE mark_unbootable=%c wait=%d\n",
               'a'+slot,android::base::input.c_str(),int(boot.confirmed),
               request?'a'+boot.marked:'-',task.waiting);
    }
}
'''
    text=program(code,"")
    require(text.count("PASS order ")==21 and text.count("PASS cleanup ")==8,"coverage")
    print(text,end="")

if __name__=="__main__":main()
