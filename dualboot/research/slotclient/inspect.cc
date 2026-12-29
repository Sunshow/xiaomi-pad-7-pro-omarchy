// SPDX-License-Identifier: MIT
// Independently parse both tables and the input message, without relying
// on the vendor's answers. Only sealed anonymous regular files are accepted.
#include "state.h"
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>

static bool source(int fd,off_t size) {
    struct stat st{};
    int mask=F_SEAL_SEAL|F_SEAL_WRITE|F_SEAL_SHRINK|F_SEAL_GROW;
    return fd>=0 && !fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==size &&
           fcntl(fd,F_GET_SEALS)==mask;
}
extern "C" void inspect_tables(int disk,int ab) {
    using namespace boot_query;
    constexpr off_t last=4095;
    Copy a{},b{};
    auto v=invalid;
    if (source(disk,16<<20) &&
        pread(disk,&a,sizeof a,block_size)==sizeof a &&
        pread(disk,b.header,block_size,last*block_size)==block_size &&
        pread(disk,b.entries,sizeof b.entries,(last-6)*block_size)==sizeof b.entries)
        v=parse(a,b,last);
    int merge=-1,from=-1,command=-1;
    unsigned char msg[7],cmd[32];
    if (source(ab,512<<10) && pread(ab,msg,7,32768)==7 && pread(ab,cmd,32,0)==32 &&
        msg[0]==2 && u32(msg+1)==0x56740ab0 && msg[5]<=4 && msg[6]<=1) {
        merge=msg[5];
        from=msg[6];
        static const char old[32]="bootonce-bootloader";
        command=zero(cmd,32)?0:!memcmp(cmd,old,32)?1:2;
    }
    printf("INPUT tables=%c/%u/%u merge=%d source=%d command=%d\n",
           v.active,v.successful,v.unbootable,merge,from,command);
}
