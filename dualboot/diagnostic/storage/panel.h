// SPDX-License-Identifier: MIT
// Update only rows 176..335 of the existing volatile M37 viewport.
static unsigned index38, suppliers, storage, pages, err;
static bool panel(unsigned status, bool done=false) {
    constexpr unsigned width=3200, height=160;
    constexpr off_t offset=655360+176*width*4;
    static uint32_t line[height][width] __attribute__((aligned(4096)));
    static uint32_t atlas[height][2640];
    static bool ready;
    static_assert(offset%4096==0 && sizeof(line)%4096==0 &&
                  offset+sizeof(line)<=655360+3200*512*4);
    if (viewport<0) return false;
    if (!ready) {
        for (int i=0;i<2;++i) {
            struct stat st{};
            int f=open(i?"/atlas":"/strip",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
            if (f<0 || fstat(f,&st) || !S_ISREG(st.st_mode) ||
                st.st_size!=(i?off_t(sizeof(atlas)):off_t(3200*512*4))) return false;
            ssize_t n=i?read(f,atlas,sizeof(atlas)):pread(f,line,sizeof(line),176*width*4);
            if (close(f) || n!=(i?ssize_t(sizeof(atlas)):ssize_t(sizeof(line)))) return false;
        }
        ready=true;
    }
    auto paint=[](unsigned x,unsigned src,unsigned n) {
        for (unsigned y=0;y<height;++y) memcpy(line[y]+x,atlas[y]+src,n*4);
    };
    paint(240,720+640*(done?(status?2:1):0),640);
    unsigned x=1062;
    for (unsigned v:{status,index38,suppliers,storage,pages,err}) {
        if (v>999) v=999;
        for (unsigned k=0;k<3;++k,v/=10) paint(x+(2-k)*72,72*(v%10),72);
        x+=332;
    }
    return pwrite(viewport,line,sizeof(line),offset)==ssize_t(sizeof(line)) && !fsync(viewport);
}
