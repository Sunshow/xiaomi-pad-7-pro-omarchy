// SPDX-License-Identifier: MIT
// Only the existing volatile RAM viewport. Keep prior rows visible.
static unsigned index38, suppliers, storage, pages, err;
static unsigned row, clocks, voters, paths, children, pending, signals39, available;
static bool panel(unsigned status,bool=false) {
    static uint32_t buf[512][3200] __attribute__((aligned(4096)));
    static uint32_t atlas[92][560];
    static bool ready;
    if (row>=3 || viewport<0) return false;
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
    unsigned x=519;
    for (unsigned v:{status,index38,suppliers,storage,clocks,voters,paths,children,pending,signals39,pages,err}) {
        if (v>999) v=999;
        for (unsigned k=0;k<3;++k,v/=10) for (unsigned y=0;y<92;++y)
            memcpy(buf[118+94*row+y]+x+(2-k)*56,atlas[y]+(v%10)*56,56*4);
        x+=208;
    }
    // 8 lines per aligned group. Update only the active row's envelope.
    unsigned first=(118+94*row)&~7U;
    constexpr size_t bytes=104*3200*4;
    static_assert(304+104<512 && bytes%4096==0 && 655360+sizeof(buf)<8388608);
    return pwrite(viewport,buf[first],bytes,655360+first*3200*4)==ssize_t(bytes) && !fsync(viewport);
}
