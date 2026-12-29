// SPDX-License-Identifier: MIT
// Isolated component-test reader. Only read calls from frozen IBootControl v1.
// API declarations follow AOSP android-15.0.0_r1 libs/binder/ndk/include_*.
typedef _Bool boolean;
typedef struct AIBinder Binder;
typedef struct AParcel Parcel;
typedef struct AStatus Status;
typedef struct AIBinder_Class Class;
extern int dprintf(int,const char *,...);
extern int getppid(void);
extern int strcmp(const char *,const char *);
extern int __system_property_get(const char *,char *);
extern Class *AIBinder_Class_define(const char *,void *(*)(void *),void (*)(void *),
                                  int (*)(Binder *,unsigned,const Parcel *,Parcel *));
extern Binder *AServiceManager_checkService(const char *);
extern boolean AIBinder_isRemote(const Binder *);
extern boolean AIBinder_associateClass(Binder *,const Class *);
extern int AIBinder_prepareTransaction(Binder *,Parcel **);
extern int AIBinder_transact(Binder *,unsigned,Parcel **,Parcel **,unsigned);
extern int AParcel_writeInt32(Parcel *,int);
extern int AParcel_readInt32(const Parcel *,int *);
extern int AParcel_readString(const Parcel *,void *,boolean (*)(void *,int,char **));
extern int AParcel_readBool(const Parcel *,boolean *);
extern int AParcel_readStatusHeader(const Parcel *,Status **);
extern boolean AStatus_isOk(const Status *);
extern int AStatus_getExceptionCode(const Status *);
extern void AStatus_delete(Status *);
extern void AParcel_delete(Parcel *);
extern void AIBinder_decStrong(Binder *);
extern void _exit(int) __attribute__((noreturn));
#define CHECK(x) do { if (!(x)) { dprintf(2,"READER error line=%d\n",__LINE__); _exit(95); } } while(0)
#define TYPE "android.hardware.boot.IBootControl"
enum Read { ACTIVE=1,CURRENT=2,COUNT=3,MERGE=4,SUFFIX=5,SUCCESS=7 };

static void *unused(void *data) {return data;}
static void destroy(void *data) {(void)data;}
static int local(Binder *b,unsigned n,const Parcel *in,Parcel *out) {
    (void)b;(void)n;(void)in;(void)out;
    return -1;  // This process never implements the service.
}
static boolean receive(void *data,int length,char **target) {
    if (length!=3) return 0;
    *target=data;
    return 1;
}
static int read_value(Binder *b,enum Read code,int slot) {
    Parcel *input=0,*output=0;
    Status *status=0;
    CHECK(code==ACTIVE || code==CURRENT || code==COUNT ||
          code==MERGE || code==SUFFIX || code==SUCCESS);
    CHECK(!AIBinder_prepareTransaction(b,&input));
    if (code==SUFFIX || code==SUCCESS) {
        CHECK(slot==0 || slot==1);
        CHECK(!AParcel_writeInt32(input,slot));
    } else CHECK(slot==-1);
    int rc=AIBinder_transact(b,(unsigned)code,&input,&output,0);
    if (rc) dprintf(2,"READER code=%u transport=%d\n",code,rc);
    CHECK(!rc && output && !AParcel_readStatusHeader(output,&status) && status);
    int value=-1;
    if (!AStatus_isOk(status)) {
        dprintf(1,"READER code=%u exception=%d\n",code,AStatus_getExceptionCode(status));
    } else if (code==SUFFIX) {
        char s[4]={0};
        CHECK(!AParcel_readString(output,s,receive));
        CHECK(!strcmp(s,slot?"_b":"_a"));
        value=slot;
    } else if (code==SUCCESS) {
        boolean yes=0;
        CHECK(!AParcel_readBool(output,&yes));
        value=yes;
    } else CHECK(!AParcel_readInt32(output,&value));
    AStatus_delete(status);
    AParcel_delete(output);
    return value;
}
static int reader(int argc,char **argv,char **envp) {
    (void)envp;
    char prop[256]={0},board[256]={0};
    CHECK(getppid()==1 && argc==2);
    CHECK(__system_property_get("ro.hardware",board)==8 && !strcmp(board,"muyu-lab"));
    int n=__system_property_get("ro.boot.slot_suffix",prop);
    CHECK(n==(*argv[1]?2:0) && !strcmp(prop,argv[1]));
    Class *type=AIBinder_Class_define(TYPE,unused,destroy,local);
    CHECK(type);
    Binder *b=AServiceManager_checkService(TYPE "/default");
    CHECK(b && AIBinder_isRemote(b) && AIBinder_associateClass(b,type));
    int slots=read_value(b,COUNT,-1);
    CHECK(slots==2);
    CHECK(read_value(b,SUFFIX,0)==0 && read_value(b,SUFFIX,1)==1);
    int current=read_value(b,CURRENT,-1);
    int next=read_value(b,ACTIVE,-1);
    int sa=read_value(b,SUCCESS,0);
    int sb=read_value(b,SUCCESS,1);
    int merge=read_value(b,MERGE,-1);
    dprintf(1,"BINDER prop=%s slots=%d suffix=_a,_b current=%d active=%d success=%d,%d merge=%d\n",
            n?prop:"none",slots,current,next,sa,sb,merge);
    AIBinder_decStrong(b);
    return 0;
}
extern void __libc_init(void *,void *,int (*)(int,char **,char **),const void *)
    __attribute__((noreturn));
__attribute__((used)) static void start_reader(void *args) {
    static const unsigned long empty[16]={0};
    __libc_init(args,0,reader,empty);
}
__asm__(".text\n.global _start\n.type _start,%function\n_start:\n"
        "bti j\nmov x29,#0\nmov x30,#0\nmov x0,sp\nb start_reader\n"
        ".size _start, .-_start\n");
