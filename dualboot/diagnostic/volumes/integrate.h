// SPDX-License-Identifier: MIT
// Called after the independent 30-page sample pass. PID 1 never starts
// another process. Only the device mapper owns the parent during a map.
static bool safe_log() {
    signals39=logmask();
    return signals39<256 && !(detail40&(32|64|128));
}
static unsigned check_parent(System &sys,dev_t parent,bool initial) {
    unsigned a=0,b=0;
    if (layout(sys,a,b) || makedev(a,b)!=parent ||
        !volumes::items(string(part)+"/holders") || !safe_log()) return 481;
    if (mknod("/dev/lp",S_IFBLK|0400,parent)) return failure(482);
    int fd=open("/dev/lp",O_RDONLY|O_DIRECT|O_NOFOLLOW|O_EXCL|O_CLOEXEC);
    int saved=errno;
    if (unlink("/dev/lp")) {if(fd>=0) close(fd);return 483;}
    if (fd<0) {errno=saved;return failure(484);}
    struct stat st{};
    uint64_t size=0;
    int bs=0;
    unsigned code=485;
    if (!fstat(fd,&st) && S_ISBLK(st.st_mode) && st.st_rdev==parent &&
        (fcntl(fd,F_GETFL)&O_ACCMODE)==O_RDONLY &&
        !ioctl(fd,BLKGETSIZE64,&size) && size==length &&
        !ioctl(fd,BLKSSZGET,&bs) && bs==4096 &&
        !layout(sys,a,b) && makedev(a,b)==parent)
        code=volumes::metadata(fd,initial)?0:490;
    if (close(fd)) return failure(486);
    if (!sys.clean() || !safe_log()) return 487;
    return code;
}
static unsigned run40(System &sys) {
    unsigned a=0,b=0;
    if (pages!=30 || storage!=255 || suppliers!=255 || paths!=511 || voters!=63 ||
        clocks!=127 || children!=255 || pending || available!=127 || index38!=48 ||
        layout(sys,a,b) || !safe_log() ||
        !sys.each("/sys/block",[](const string &name){return !name.starts_with("dm-");}))
        return 480;
    dev_t parent=makedev(a,b);
    if (!panel(180)) return failure(209);
    if (unsigned code=check_parent(sys,parent,true)) return code;
    auto guard=[&](unsigned i) {
        unsigned maj=0,min=0;
        return !layout(sys,maj,min) && makedev(maj,min)==parent &&
               safe_log() && panel(181+i);
    };
    volumes::Audit audit;
    unsigned code=audit.test(parent,part,guard);
    if (volumes::result.sys_error) err=volumes::result.sys_error;
    if (!volumes::result.cleanup && volumes::items(string(part)+"/holders") &&
        sys.each("/sys/block",[](const string &name){return !name.starts_with("dm-");})) {
        unsigned post=check_parent(sys,parent,false);
        if (!post) volumes::result.post=1;
        else if (!code) code=post;
    }
    if (!sys.clean() || !safe_log()) return code?code:553;
    return code?code:volumes::result.post==1?0:554;
}
