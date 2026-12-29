// SPDX-License-Identifier: MIT
// Included in a temporary copy of the v1 reader, inside a QEMU-only initrd.
// The stock service owns the transaction. No reply or disk state is mocked.
extern unsigned getuid(void);
extern int open(const char *, int, ...);
extern long read(int, void *, unsigned long);
extern int close(int);
extern char *strstr(const char *, const char *);
extern int AStatus_getServiceSpecificError(const Status *);

static void contents(const char *path, char *buf, int capacity) {
    int fd=open(path,0);
    CHECK(fd>=0);
    long size=read(fd,buf,capacity-1);
    CHECK(size>0 && size<capacity-1 && !close(fd));
    buf[size]=0;
}

static void trial(Binder *remote, int current, int next, int a, int b, int merge) {
    char line[1024];
    CHECK(getppid()==1 && getuid()==1000);
    contents("/sys/firmware/devicetree/base/model",line,sizeof line);
    CHECK(!strcmp(line,"linux,dummy-virt"));
    contents("/proc/cmdline",line,sizeof line);
    CHECK(strstr(line,"muyu.synthetic_only=1"));
    contents("/sys/block/loop0/loop/backing_file",line,sizeof line);
    CHECK(strstr(line,"memfd:lab-disk"));
    contents("/samples/action",line,sizeof line);
    CHECK(current==0 && a==1 && b==1 && merge==0 && (next==0 || next==1));
    if (!strcmp(line,"observe") || next==1) {
        dprintf(1,"TRIAL observe target=%d\n",next);
        return;
    }
    CHECK(!strcmp(line,"request") && next==0);
    // android.hardware.boot.IBootControl v1, ninth declaration.
    enum { SET_ACTIVE_BOOT_SLOT=9 };
    Parcel *in=0, *out=0;
    Status *status=0;
    CHECK(!AIBinder_prepareTransaction(remote,&in) && !AParcel_writeInt32(in,1));
    CHECK(!AIBinder_transact(remote,SET_ACTIVE_BOOT_SLOT,&in,&out,0));
    CHECK(out && !AParcel_readStatusHeader(out,&status) && status);
    int ok=AStatus_isOk(status), ex=AStatus_getExceptionCode(status);
    int detail=AStatus_getServiceSpecificError(status);
    AStatus_delete(status);
    AParcel_delete(out);
    int now=read_value(remote,CURRENT,-1), target=read_value(remote,ACTIVE,-1);
    int sa=read_value(remote,SUCCESS,0), sb=read_value(remote,SUCCESS,1);
    int state=read_value(remote,MERGE,-1);
    dprintf(1,"TRIAL ok=%d exception=%d detail=%d current=%d target=%d success=%d,%d merge=%d\n",
            ok,ex,detail,now,target,sa,sb,state);
}
