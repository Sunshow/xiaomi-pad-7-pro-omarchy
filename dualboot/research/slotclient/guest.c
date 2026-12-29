// SPDX-License-Identifier: MIT
// QEMU PID 1. All loop devices use sealed, synthetic memory files.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <linux/loop.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

static void stop(int line) {
    dprintf(1,"LAB failed line=%d errno=%d\n",line,errno);
    reboot(RB_POWER_OFF);
    _exit(1);
}
#define CHECK(x) do { if (!(x)) stop(__LINE__); } while(0)
enum { PAGE=4096, DISK=16<<20, MISC=512<<10 };
struct sample {
    const char *name, *suffix;
    int disk, misc;
    unsigned char merge, source;
    const char *command;
};
extern void inspect_tables(int disk,int ab);
static const struct sample cases[]={
#include "samples.inc"
};
static const char *paths[]={"/dev/block/sde","/dev/block/sda12","/dev/block/sde11","/dev/block/sde39"};
#define BY "/dev/block/bootdevice/by-name/"
#define PROP "/dev/__properties__"
static unsigned char image[DISK],misc[MISC],buf[65536];
#ifdef TEST_BINDER
#include "directory.h"
#endif

static int sealed(const char *name,const unsigned char *data,int length) {
    int f=memfd_create(name,MFD_CLOEXEC|MFD_ALLOW_SEALING);
    CHECK(f>=0 && write(f,data,length)==length);
    int seal=F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL;
    CHECK(!fcntl(f,F_ADD_SEALS,seal) && fcntl(f,F_GET_SEALS)==seal);
    return f;
}
static void compare(int f,const unsigned char *data,int length) {
    for (int off=0; off<length; off+=(int)sizeof buf)
        CHECK(pread(f,buf,sizeof buf,off)==sizeof buf && !memcmp(buf,data+off,sizeof buf));
}
static int sysline(const char *p) {
    int f=open(p,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    CHECK(f>=0);
    ssize_t n=read(f,buf,sizeof(buf)-1);
    CHECK(n>0 && !close(f));
    buf[n]=0;
    return n;
}
static int attach(int i,int backing,int offset,int size) {
    char p[96];
    snprintf(p,sizeof p,"/sys/block/loop%d/size",i);
    CHECK(sysline(p)==2 && !strcmp((char*)buf,"0\n"));
    CHECK(!mknod(paths[i],S_IFBLK|0666,makedev(7,i)));
    int f=open(paths[i],O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    struct loop_config c={.fd=backing,.block_size=PAGE};
    c.info.lo_offset=offset;
    c.info.lo_sizelimit=size;
    c.info.lo_flags=LO_FLAGS_READ_ONLY;
    CHECK(f>=0 && !ioctl(f,LOOP_CONFIGURE,&c));
    int ro=0,block=0;
    uint64_t length=0;
    struct loop_info64 info={0};
    struct stat st;
    CHECK(!fstat(backing,&st) && !ioctl(f,LOOP_GET_STATUS64,&info));
    CHECK(info.lo_inode==st.st_ino && info.lo_device==st.st_dev &&
          info.lo_offset==(uint64_t)offset && info.lo_sizelimit==(uint64_t)size &&
          (info.lo_flags&LO_FLAGS_READ_ONLY));
    CHECK(!ioctl(f,BLKROGET,&ro) && ro==1 &&
          !ioctl(f,BLKSSZGET,&block) && block==PAGE &&
          !ioctl(f,BLKGETSIZE64,&length) && length==(uint64_t)size);
    return f;
}
static unsigned long long sectors(int i) {
    char p[96];
    snprintf(p,sizeof p,"/sys/block/loop%d/stat",i);
    sysline(p);
    unsigned long long reads=0,writes=0,discard=0;
    CHECK(sscanf((char*)buf,"%*u %*u %llu %*u %*u %*u %llu %*u %*u %*u %*u %*u %*u %llu",
                 &reads,&writes,&discard)==3);
    CHECK(!writes && !discard);
    return reads;
}
static void test(const struct sample *t) {
    char input[96];
    printf("LAB begin %s\n",t->name);
    snprintf(input,sizeof input,"/samples/%s",t->name);
    int f=open(input,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    CHECK(f>=0 && read(f,buf,sizeof buf)==PAGE*9 && !close(f));
    memset(image,0,sizeof image);
    memcpy(image,buf,5*PAGE);
    memcpy(image+DISK-PAGE,buf+5*PAGE,PAGE);
    memcpy(image+DISK-7*PAGE,buf+6*PAGE,3*PAGE);
    memset(misc,0,sizeof misc);
    CHECK(strlen(t->command)<32);
    memcpy(misc,t->command,strlen(t->command));
    // Virtual A/B v2. Only synthetic examples, never device bytes.
    memcpy(misc+32768,"\x02\xb0\x0a\x74\x56",5);
    misc[32773]=t->merge;
    misc[32774]=t->source;
    int disk=sealed("lab-disk",image,DISK);
    int ab=sealed("lab-misc",misc,MISC);
    int handles[4]={-1,-1,-1,-1};
    if (t->disk) handles[0]=attach(0,disk,0,DISK);
    if (t->misc) {
        handles[1]=attach(1,ab,0,MISC);
        CHECK(!symlink(paths[1],BY "misc"));
    }
    handles[2]=attach(2,disk,2<<20,2<<20);
    handles[3]=attach(3,disk,6<<20,2<<20);
    inspect_tables(t->disk ? disk : -1,t->misc ? ab : -1);
    CHECK(!symlink(paths[2],BY "boot_a") && !symlink(paths[3],BY "boot_b"));
    snprintf(input,sizeof input,"/samples/prop%s",t->suffix);
#ifndef TEST_BINDER
    CHECK(!link(input,PROP));
#endif
    unsigned long long before[4]={0};
    for (int i=0;i<4;i++) if (handles[i]>=0) before[i]=sectors(i);
#ifdef TEST_BINDER
    int status=exercise(t,input);
#else
    pid_t pid=fork();
    CHECK(pid>=0);
    if (!pid) {
        alarm(18);
        if (setgid(1000) || setuid(1000)) _exit(101);
        char *const env[]={"LD_LIBRARY_PATH=/system/lib64",NULL};
        char *const args[]={"/system/bin/query",(char*)t->suffix,NULL};
        execve(args[0],args,env);
        _exit(102);
    }
    int status=0;
    CHECK(waitpid(pid,&status,0)==pid);
#endif
    unsigned long long result[4]={0};
    for (int i=3;i>=0;i--) if (handles[i]>=0) {
        result[i]=sectors(i)-before[i];
        CHECK(!ioctl(handles[i],LOOP_CLR_FD,0) && !close(handles[i]) && !unlink(paths[i]));
    }
    CHECK(!unlink(PROP) && !unlink(BY "boot_a") && !unlink(BY "boot_b"));
    if (t->misc) CHECK(!unlink(BY "misc"));
    compare(disk,image,DISK);
    compare(ab,misc,MISC);
    CHECK(!close(disk) && !close(ab));
    printf("LAB end %s status=%d reads=%llu,%llu,%llu,%llu unchanged=%d\n",
           t->name,status,result[0],result[1],result[2],result[3],DISK+MISC);
}
int main(void) {
    if (getpid()!=1 || getuid()!=0) return 1;
    setvbuf(stdout,NULL,_IONBF,0);
    umask(0);
    int flags=MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC;
    CHECK(!mount("sysfs","/sys","sysfs",flags,NULL) &&
          !mount("proc","/proc","proc",flags,NULL));
    sysline("/sys/firmware/devicetree/base/model");
    CHECK(!strcmp((char*)buf,"linux,dummy-virt"));
    sysline("/proc/cmdline");
    CHECK(strstr((char*)buf,"slotclient.memonly=1")!=NULL);
    CHECK(!symlink("/dev/block/bootdevice/by-name","/dev/block/by-name"));
    for (unsigned i=0;i<sizeof cases/sizeof *cases;i++) test(&cases[i]);
    puts("LAB done");
    return reboot(RB_POWER_OFF);
}
