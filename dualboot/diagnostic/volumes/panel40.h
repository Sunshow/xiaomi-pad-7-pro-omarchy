// SPDX-License-Identifier: MIT
static unsigned index38,suppliers,storage,pages,err;
static unsigned row,clocks,voters,paths,children,pending,signals39,available;
static unsigned detail40;
static bool panel(unsigned status,bool=false) {
    static uint32_t buf[512][3200] __attribute__((aligned(4096)));
    static uint32_t atlas[92][560];
    static bool ready;
    if (viewport<0) return false;
    if (!ready) {
        for (int i=0;i<2;++i) {
            struct stat st{};
            int fd=open(i?"/atlas":"/strip",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
            const ssize_t len=i?sizeof(atlas):sizeof(buf);
            if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size!=len ||
                read(fd,i?static_cast<void *>(atlas):static_cast<void *>(buf),len)!=len || close(fd)) return false;
        }
        ready=true;
    }
    const auto &r=volumes::result;
    unsigned values[2][12]={
        {status,index38,suppliers,storage,clocks,voters,paths,signals39,detail40,pages,r.which,err},
        {r.lp,r.maps,r.rows,r.edges,r.cross,r.ro,r.mounts,r.names,r.unmounted,r.removed,r.cleanup,r.post}};
    for (unsigned i=0;i<2;++i) {
        unsigned x=519;
        for (unsigned v:values[i]) {
            if (v>999) v=999;
            for (unsigned k=0;k<3;++k,v/=10) for (unsigned y=0;y<92;++y)
                memcpy(buf[99+193*i+y]+x+(2-k)*56,atlas[y]+(v%10)*56,56*4);
            x+=208;
        }
    }
    static_assert(292+92<512 && 655360+sizeof(buf)<8388608);
    return pwrite(viewport,buf,sizeof(buf),655360)==ssize_t(sizeof(buf)) && !fsync(viewport);
}
