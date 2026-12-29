// SPDX-License-Identifier: MIT
// Single-name test directory inside an empty QEMU guest. Private binderfs
// device allocated by this PID 1. No real Android /dev/binder is opened.
// Accept only the two children and the AOSP addService/checkService parcels.
// The directory does not handle IBootControl calls.
#include <linux/android/binder.h>
#include <linux/android/binderfs.h>
#include <poll.h>
#include <signal.h>
#include <sys/prctl.h>
#include <time.h>

#define BOOT_NAME "android.hardware.boot.IBootControl/default"
#define BINDER_PATH "/labfs/slotlab"
#define VENDOR_SERVER "/vendor/bin/hw/android.hardware.boot-service.qti"
#define CLIENT_BIN "/system/bin/reader"
enum { MAP_LEN=1024*1024 };
struct directory {
    int fd;
    void *mapping;
    struct flat_binder_object object;
    int32_t stability;
    pid_t service,client;
    int checks;
};

static void send_commands(int f,const void *data,size_t length) {
    struct binder_write_read w={.write_buffer=(uintptr_t)data,.write_size=length};
    int rc;
    do {rc=ioctl(f,BINDER_WRITE_READ,&w);} while(rc<0 && errno==EINTR);
    CHECK(!rc && w.write_consumed==length);
}
static void open_directory(struct directory *d) {
    CHECK(getpid()==1 && access("/dev/binder",F_OK)<0 && errno==ENOENT);
    CHECK(!mount("binder","/labfs","binder",MS_NOSUID|MS_NOEXEC,NULL));
    struct binderfs_device dev={.name="slotlab"};
    int f=open("/labfs/binder-control",O_CLOEXEC|O_RDWR|O_NOFOLLOW);
    CHECK(f>=0 && !ioctl(f,BINDER_CTL_ADD,&dev) && !close(f));
    struct stat st;
    CHECK(!lstat(BINDER_PATH,&st) && S_ISCHR(st.st_mode) &&
          st.st_rdev==makedev(dev.major,dev.minor));
    CHECK(!chmod(BINDER_PATH,0660) && !chown(BINDER_PATH,0,1000));
    CHECK(!symlink(BINDER_PATH,"/dev/binder"));
    d->fd=open(BINDER_PATH,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    struct binder_version v={0};
    CHECK(d->fd>=0 && !ioctl(d->fd,BINDER_VERSION,&v) && v.protocol_version==8);
    d->mapping=mmap(NULL,MAP_LEN,PROT_READ,MAP_PRIVATE,d->fd,0);
    CHECK(d->mapping!=MAP_FAILED);
    int zero=0;
    CHECK(!ioctl(d->fd,BINDER_SET_MAX_THREADS,&zero) && !ioctl(d->fd,BINDER_SET_CONTEXT_MGR,&zero));
    uint32_t enter=BC_ENTER_LOOPER;
    send_commands(d->fd,&enter,sizeof enter);
}
static uint32_t word(const unsigned char *p) {
    uint32_t v;
    memcpy(&v,p,4);
    return v;
}
static size_t consume(const unsigned char *p,size_t size,const char *expected) {
    size_t length=strlen(expected),padded=(4+2*(length+1)+3)&~3UL;
    CHECK(size>=padded && word(p)==length);
    for (size_t i=0;i<=length;i++) CHECK(p[4+2*i]==expected[i] && !p[5+2*i]);
    return padded;
}
static const unsigned char *view(struct directory *d,uintptr_t start,size_t n) {
    uintptr_t base=(uintptr_t)d->mapping;
    CHECK(start>=base && n<=MAP_LEN && start-base<=MAP_LEN-n);
    return (const unsigned char*)start;
}
static void dispatch(struct directory *d,struct binder_transaction_data *call) {
    CHECK(!call->target.ptr && !call->cookie && call->sender_euid==1000 &&
          (call->sender_pid==d->service || (d->client>0 && call->sender_pid==d->client)) &&
          !(call->flags&TF_ONE_WAY) && call->data_size<=1024);
    unsigned char reply[32]={0};  // The directory writes only the RPC status and the stored object.
    binder_size_t offset=4;
    struct binder_transaction_data tx={.data_size=4};
    tx.data.ptr.buffer=(uintptr_t)reply;
    if (call->code==0x5f504e47) { // PING_TRANSACTION
        CHECK(!call->offsets_size && !call->data_size);
    } else {
        size_t size=call->data_size;
        const unsigned char *p=view(d,call->data.ptr.buffer,size);
        printf("LAB directory code=%u size=%zu offsets=%llu\n",call->code,size,
               (unsigned long long)call->offsets_size);
        CHECK(size>=12 && word(p+8)==0x53595354);  // SYST
        size_t pos=12;
        pos+=consume(p+pos,size-pos,"android.os.IServiceManager");
        pos+=consume(p+pos,size-pos,BOOT_NAME);
        if (call->code==3) {
            CHECK(call->sender_pid==d->service && !d->object.handle &&
                  call->offsets_size==sizeof(offset) && size==pos+sizeof(d->object)+12);
            binder_size_t at;
            memcpy(&at,view(d,call->data.ptr.offsets,sizeof at),sizeof at);
            CHECK(at==pos);
            memcpy(&d->object,p+pos,sizeof(d->object));
            CHECK(d->object.hdr.type==BINDER_TYPE_HANDLE && d->object.handle>0);
            pos+=sizeof(d->object);
            d->stability=word(p+pos);
            CHECK(d->stability==63 && !word(p+pos+4));
            uint32_t acquire[]={BC_ACQUIRE,d->object.handle};
            send_commands(d->fd,acquire,sizeof acquire);
            puts("LAB registered vendor.boot-qti VINTF");
        } else {
            CHECK(call->code==2 && call->sender_pid==d->client && d->client>0 &&
                  d->object.handle && !call->offsets_size && size==pos && !d->checks);
            memcpy(reply+4,&d->object,sizeof(d->object));
            memcpy(reply+4+sizeof(d->object),&d->stability,4);
            tx.data_size=sizeof reply;
            tx.offsets_size=sizeof offset;
            tx.data.ptr.offsets=(uintptr_t)&offset;
            ++d->checks;
            puts("LAB handed original binder to reader");
        }
    }
    unsigned char response[4+sizeof tx+4+sizeof(binder_uintptr_t)];
    uint32_t op=BC_REPLY;
    memcpy(response,&op,4);
    memcpy(response+4,&tx,sizeof tx);
    op=BC_FREE_BUFFER;
    memcpy(response+4+sizeof tx,&op,4);
    memcpy(response+8+sizeof tx,&call->data.ptr.buffer,sizeof(binder_uintptr_t));
    send_commands(d->fd,response,sizeof response);
}
static void process(struct directory *d) {
    unsigned char input[4096];
    struct binder_write_read r={.read_buffer=(uintptr_t)input,.read_size=sizeof input};
    int rc;
    do {rc=ioctl(d->fd,BINDER_WRITE_READ,&r);} while(rc<0 && errno==EINTR);
    CHECK(!rc && r.read_consumed && r.read_consumed<=sizeof input);
    for (size_t i=0;i<r.read_consumed;) {
        CHECK(i+4<=r.read_consumed);
        uint32_t op=word(input+i);
        i+=4;
        if (op==BR_NOOP || op==BR_TRANSACTION_COMPLETE || op==BR_OK) continue;
        struct binder_transaction_data call;
        if (op!=BR_TRANSACTION) printf("LAB unexpected directory event=%u\n",op);
        CHECK(op==BR_TRANSACTION && i+sizeof call<=r.read_consumed);
        memcpy(&call,input+i,sizeof call);
        i+=sizeof call;
        dispatch(d,&call);
    }
}
static pid_t child(const char *program,const char *suffix) {
    pid_t p=fork();
    CHECK(p>=0);
    if (p) return p;
    alarm(25);
    if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) || setgid(1000) || setuid(1000)) _exit(100);
    char *const env[]={"LD_LIBRARY_PATH=/system/lib64",NULL};
    char *const args[]={(char*)program,(char*)suffix,NULL};
    execve(program,args,env);
    _exit(102);
}
static int exercise(const struct sample *t,const char *props) {
    struct directory d={0};
    open_directory(&d);
    CHECK(!link(props,PROP));
    puts("LAB private directory ready");
    d.service=child(VENDOR_SERVER,NULL);
    int result=-1,status=-1;
    for (unsigned i=0;i<450;i++) {
        struct pollfd p={.fd=d.fd,.events=POLLIN};
        int rc=poll(&p,1,60);
        if (rc<0 && errno==EINTR) continue;
        CHECK(rc>=0 && !(p.revents&(POLLHUP|POLLERR|POLLNVAL)));
        if (rc) process(&d);
        if (d.object.handle && !d.client) d.client=child(CLIENT_BIN,t->suffix);
        if (d.client) {
            pid_t got=waitpid(d.client,&result,WNOHANG);
            CHECK(got>=0);
            if (got==d.client) break;
        }
        pid_t got=waitpid(d.service,&status,WNOHANG);
        CHECK(got>=0);
        if (got==d.service) {
            printf("LAB server exited status=%d\n",status);
            CHECK(!t->misc && !d.object.handle && !d.client &&
                  WIFSIGNALED(status) && WTERMSIG(status)==SIGABRT);
            d.service=0;
            result=status;
            break;
        }
    }
    if (d.service) {
        CHECK(d.client>0 && d.checks==1 && result==0);
        CHECK(!kill(d.service,SIGTERM) && waitpid(d.service,&status,0)==d.service &&
              WIFSIGNALED(status) && WTERMSIG(status)==SIGTERM);
    }
    CHECK(!munmap(d.mapping,MAP_LEN) && !close(d.fd) && !unlink("/dev/binder") && !umount("/labfs"));
    return result;
}
