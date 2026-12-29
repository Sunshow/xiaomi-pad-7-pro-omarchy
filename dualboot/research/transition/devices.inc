// SPDX-License-Identifier: MIT
// Only in the guarded QEMU loop fixture. This is a temporary root-cgroup
// device policy. It has no storage drivers, hooks into Android, or device I/O.
#include <linux/bpf.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <cstddef>

static int bpf_call(bpf_cmd cmd, union bpf_attr &attr) {
    return syscall(SYS_bpf,cmd,&attr,sizeof(attr));
}
static int policy(int cg) {
    // Test only. The sole permitted writable block node is loop0p3, which
    // MUST have been verified as 259:2 by make_fixture. Non-block devices
    // are unchanged except for a dummy character device standing in for BSG.
    static_assert(offsetof(bpf_cgroup_dev_ctx,access_type)==0 &&
                  offsetof(bpf_cgroup_dev_ctx,major)==4 && offsetof(bpf_cgroup_dev_ctx,minor)==8);
    constexpr int load=BPF_LDX|BPF_MEM|BPF_W;
    constexpr int eq=BPF_JMP|BPF_JEQ|BPF_K;
    constexpr int ne=BPF_JMP|BPF_JNE|BPF_K;
    constexpr int mov=BPF_ALU64|BPF_MOV|BPF_K;
    constexpr int end=BPF_JMP|BPF_EXIT;
    constexpr int bit=BPF_JMP|BPF_JSET|BPF_K;
    constexpr bpf_insn rules[]={
        {load,2,1,0,0},                         // 0 access and device kind
        {load,3,1,4,0},                         // 1 major
        {load,4,1,8,0},                         // 2 minor
        {bit,2,0,4,BPF_DEVCG_DEV_BLOCK},        // 3 block -> 8
        {ne,3,0,9,1},                           // 4 char not memory -> 14
        {ne,4,0,8,5},                           // 5 char not zero -> 14
        {bit,2,0,7,BPF_DEVCG_ACC_MKNOD<<16},    // 6 creating the alias is OK
        {BPF_JMP|BPF_JA,0,0,4,0},              // 7 deny opening zero -> 12
        {bit,2,0,1,BPF_DEVCG_ACC_WRITE<<16},    // 8 writable -> 10
        {BPF_JMP|BPF_JA,0,0,4,0},              // 9 non-write -> 14
        {ne,3,0,1,259},                         // 10 deny wrong major
        {eq,4,0,2,2},                           // 11 permit only 259:2
        {mov,0,0,0,0},{end,0,0,0,0},           // 12 deny
        {mov,0,0,0,1},{end,0,0,0,0}            // 14 permit
    };
    static_assert(sizeof(rules)/sizeof(*rules)==16);
    static char log[16384];
    union bpf_attr a{};
    a.prog_type=BPF_PROG_TYPE_CGROUP_DEVICE;
    a.expected_attach_type=BPF_CGROUP_DEVICE;
    a.insn_cnt=sizeof(rules)/sizeof(*rules);
    a.insns=uintptr_t(rules);
    a.license=uintptr_t("MIT");
    a.log_buf=uintptr_t(log);
    a.log_size=sizeof(log);
    a.log_level=1;
    int program=bpf_call(BPF_PROG_LOAD,a);
    if (program<0) { int err=errno; dprintf(1,"LOAD %d %.500s\n",err,log);stop(__LINE__,err); }
    a={};
    a.target_fd=cg;
    a.attach_bpf_fd=program;
    a.attach_type=BPF_CGROUP_DEVICE;
    MUST(!bpf_call(BPF_PROG_ATTACH,a));
    return program;
}

static void verify_access() {
    unsigned char page[unit]={};
    for (int i=0;i<4;i++) {
        int reader=open(paths[i],O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        MUST(reader>=0 && pread(reader,page,unit,unit)==unit && !close(reader));
        for(int mode:{O_RDWR,O_WRONLY,O_RDWR|O_DSYNC}) {
            int writer=open(paths[i],mode|O_NOFOLLOW|O_CLOEXEC);
            const int error=errno;
            if (i<3) MUST(writer<0 && error==EPERM);
            else MUST(writer>=0 && !close(writer));
        }
    }
    for(const char *path:{"/dev/copy","/dev/special"}) {
        int f=open(path,O_RDWR|O_NOFOLLOW|O_CLOEXEC);
        const int error=errno;
        MUST(f<0 && error==EPERM);
    }
    int f=open("/dev/special",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    const int error=errno;
    MUST(f<0 && error==EPERM);
}

static void restricted(int backing) {
    for (auto f:handle) MUST(!close(f));
    MUST(!close(backing));
    // No writable descriptor for the loop, any partition or the backing file.
    MUST(!mknod("/dev/special",S_IFCHR|0600,makedev(1,5)));
    int test=open("/dev/special",O_RDWR|O_CLOEXEC);
    MUST(test>=0 && !close(test));
    MUST(!mkdir("/groups",0700) && !mount("none","/groups","cgroup2",MS_NOSUID|MS_NOEXEC|MS_NODEV,nullptr));
    int cg=open("/groups",O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    MUST(cg>=0);
    int program=policy(cg);
    MUST(!close(program));
    MUST(!mknod("/dev/copy",S_IFBLK|0600,makedev(7,0)));
    verify_access();
    MUST(!mkdir("/groups/child",0700));
    int migrate=open("/groups/child/cgroup.procs",O_WRONLY|O_CLOEXEC);
    MUST(migrate>=0);
    int child=fork();
    MUST(child>=0);
    if (!child) {
        if (write(migrate,"0",1)!=1 || close(migrate) || close(cg)) _exit(5);
        verify_access();
        _exit(0);
    }
    int status;
    MUST(!close(migrate) && waitpid(child,&status,0)==child && WIFEXITED(status) && !WEXITSTATUS(status));
    MUST(!rmdir("/groups/child") && !close(cg) && !umount("/groups"));
    verify_access();
    int writer=open(paths[3],O_WRONLY|O_DSYNC|O_CLOEXEC|O_NOFOLLOW);
    MUST(writer>=0 && attempt(writer,unit,93)==1 && !close(writer));
    int f=open(paths[0],O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    MUST(f>=0);
    unsigned char page[unit]={};
    for(int i=0;i<4;i++) {
        MUST(pread(f,page,unit,base[i]+unit)==unit);
        for (auto value:page) MUST(value==(i==3?93:0));
    }
    MUST(!ioctl(f,LOOP_CLR_FD,0) && !close(f) && !umount("/ram"));
    MUST(same("/sys/class/block/loop0/size","0\n",2));
    dprintf(1,"RULE reads=4 rw_denied=3 writable=1 alias=denied char=denied child=ok remount_free=ok cleared=1\n");
    stop(0,0);
}
