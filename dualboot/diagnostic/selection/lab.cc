// SPDX-License-Identifier: MIT
// This PID 1 and all test inputs are exclusive to the diskless guest.
#include "mounts.h"
#include "guard.inc"
#include <cstdio>
#include <cstring>
using namespace selection;
[[noreturn]] static void finish(int line) {
    auto &p=progress;
    dprintf(1,"END42 line=%d errno=%d fields=%u,%u,%u,%u,%u,%u files=%u heads=%u mounts=%u unmount=%u released=%u clean=%u detail=%u\n",
        line,errno,p.early,p.logical,p.late,p.current,p.next,p.ok,p.files,p.parts,p.mounted,p.unmounted,p.released,p.cleanup,p.detail);
    reboot(RB_AUTOBOOT);
    _exit(1);
}
#define CHECK(x) do {if(!(x)) finish(__LINE__);}while(0)
static int loops[3]{};
static dev_t simulated[3]{};
static bool iscase(const char *s) {return same("/case",s,strlen(s));}
static void disk(unsigned i) {
    std::string file="/pages"+std::to_string(i),node="/dev/mock"+std::to_string(i);
    int input=open(file.c_str(),O_RDONLY|O_NOFOLLOW);
    int f=open("/ram/f",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0400);
    auto bytes=off_t(parts[i].sectors)*512;
    CHECK(input>=0 && f>=0 && !ftruncate(f,bytes));
    unsigned char buf[4096];
    for(;;) {
        unsigned index;
        auto len=read(input,&index,4);
        if (!len) break;
        off_t pos=off_t(index)*4096;
        CHECK(len==4 && pos<=bytes-4096 && read(input,buf,sizeof(buf))==4096);
        if (iscase("different") && i==2 && !index) buf[42]^=1;
        CHECK(pwrite(f,buf,sizeof(buf),pos)==4096);
    }
    CHECK(!close(input) && !close(f));
    f=open("/ram/f",O_RDONLY|O_NOFOLLOW);
    CHECK(f>=0 && !unlink("/ram/f"));
    simulated[i]=makedev(7,i);
    CHECK(!mknod(node.c_str(),S_IFBLK|0400,simulated[i]));
    loops[i]=open(node.c_str(),O_RDONLY|O_NOFOLLOW);
    loop_config c{};
    c.fd=f;
    c.block_size=4096;
    c.info.lo_flags=LO_FLAGS_READ_ONLY;
    CHECK(loops[i]>=0 && !ioctl(loops[i],LOOP_CONFIGURE,&c) && !close(f));
}
static dev_t populate(const char *path,const char *list) {
    CHECK(!mount("none",path,"tmpfs",MS_NOEXEC|MS_NODEV|MS_NOSUID,"size=16M,mode=0700"));
    FILE *f=fopen(list,"r");
    CHECK(f);
    char name[192],file[384],buf[16384];
    while (fscanf(f,"%191s",name)==1) {
        CHECK(!strstr(name,"..") && !strchr(name,'/'));
        CHECK(snprintf(file,sizeof(file),"%s/%s",path,name)>0);
        for (char *p=file+strlen(path)+1;*p;p++) {
            if (*p=='@') {*p=0; CHECK(!mkdir(file,0700) || errno==EEXIST); *p='/';}
        }
        int a=open(("/input/"+std::string(name)).c_str(),O_RDONLY|O_NOFOLLOW);
        int b=open(file,O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0400);
        CHECK(a>=0 && b>=0);
        for (;;) {
            auto n=read(a,buf,sizeof(buf));
            if (!n) break;
            CHECK(n>0 && write(b,buf,n)==n);
        }
        CHECK(!close(a) && !close(b));
    }
    CHECK(!fclose(f));
    if (!strcmp(path,"/tree/vendor"))
        for(auto p:targets) CHECK(!mkdir(p,0700));
    CHECK(!mount(nullptr,path,nullptr,options|MS_REMOUNT,nullptr));
    struct stat st{};
    CHECK(!stat(path,&st));
    return st.st_dev;
}
int main() {
    if(!virt()) return 1;
    CHECK(!mount("proc","/proc","proc",options,nullptr));
    const char *names[]={"mi_ext_a","odm_a","product_a","system_a","system_dlkm_a","system_ext_a","vendor_a","vendor_dlkm_a"};
    unsigned code=before(0x72,iscase("flags")?0x27:0x67,names);
    if (!code) {
        dev_t a=populate("/tree/system","/slist"),b=populate("/tree/vendor","/vlist");
        code=after(a,b);
        if (!code) {
            CHECK(!mount("none","/ram","tmpfs",MS_NOEXEC|MS_NODEV|MS_NOSUID,"size=400M,mode=0700"));
            for(unsigned i=0;i<3;++i) disk(i);
            auto fn=[](unsigned i,int &f,dev_t &dev) {
                if (i==1 && iscase("stop")) return false;
                dev=simulated[i];
                f=open(("/dev/mock"+std::to_string(i)).c_str(),O_RDONLY|O_EXCL|O_DIRECT|O_NOFOLLOW);
                return f>=0;
            };
            if (iscase("bounds")) {
                // Guest only. Real devices never receive these out-of-range reads.
                Firmware bt;
                CHECK(fn(2,bt.source,bt.original) && !bt.mount_one(2,b));
                constexpr off_t end=4*1024*1024;
                alignas(4096) unsigned char page[8192];
                struct statfs st{};
                CHECK(!statfs(targets[2],&st) && st.f_blocks==4093);
                for (int fd:{bt.source,bt.loop}) {
                    CHECK(pread(fd,page,4096,0)==4096 && page[19]==0 && page[20]==0x40);
                    CHECK(pread(fd,page,4096,end-4096)==4096);
                    CHECK(pread(fd,page,8192,end-4096)==4096);
                    CHECK(pread(fd,page,4096,end)==0);
                    CHECK(pread(fd,page,4096,16*end-4096)==0);
                }
                CHECK(bt.verified(2));
                bt.release(2,b);
                CHECK(progress.mounted==1 && progress.unmounted==1 && progress.released==1 && !progress.cleanup);
                dprintf(1,"BOUNDS42 devices=2 declared=67108864 actual=4194304 last=4096 cross=4096 at=0 beyond=0\n");
            } else code=firmware(b,fn);
            for(unsigned i=0;i<3;++i) {
                std::string node="/sys/block/loop"+std::to_string(8+i)+"/size";
                CHECK(at(targets[i],b) && same(node.c_str(),"0\n",2));
                CHECK(!ioctl(loops[i],LOOP_CLR_FD,0) && !close(loops[i]));
            }
            CHECK(!umount("/ram"));
        }
        CHECK(!umount("/tree/vendor") && !umount("/tree/system"));
    }
    dprintf(1,"RESULT42 code=%u\n",code);
    finish(0);
}
