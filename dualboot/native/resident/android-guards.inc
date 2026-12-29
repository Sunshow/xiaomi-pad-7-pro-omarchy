// SPDX-License-Identifier: MIT
// Extract of the preflight checks. Host and storage adapters are not included.
#define BAT "/sys/class/power_supply/battery/"
#define MANAGER "com.rifsxd.ksunext"
#define OTA "com.android.updater"

static void prop(const char *name,const char *expected) {
    char b[PROP_VALUE_MAX]={0};
    __system_property_get(name,b);
    if(strcmp(b,expected)) {
        fprintf(stderr,"property refused: %s\n",name);
        exit(2);
    }
}
static void absent(const char *file) {
    struct stat s;
    CHECK(lstat(file,&s)<0 && errno==ENOENT);
}
static void guards(void) {
    prop("ro.product.device","muyu");
    prop("ro.build.version.incremental","OS2.0.107.0.VOYCNXM");
    prop("ro.boot.slot_suffix","_a");
    prop("ro.boot.flash.locked","0");
    prop("ro.boot.verifiedbootstate","orange");
    prop("ro.boot.veritymode","eio");
    prop("ro.crypto.state","encrypted");
    prop("ro.crypto.type","file");
    prop("sys.boot_completed","1");
    prop("init.svc.bootanim","stopped");
    prop("init.svc.update_engine","running");
    prop("sys.powerctl","");
    prop("ro.boot.snapshot_merge_status","");
    CHECK(eq("/sys/fs/selinux/enforce","1") && eq(BAT "health","Good\n"));
    char b[64],c;
    long pct,temp;
    CHECK(attr(BAT "capacity",b,sizeof b) && sscanf(b,"%ld %c",&pct,&c)==1 && pct>=30 && pct<=100);
    CHECK(attr(BAT "temp",b,sizeof b) && sscanf(b,"%ld %c",&temp,&c)==1 && temp>=50 && temp<=430);
    CHECK(attr(BAT "status",b,sizeof b) &&
          (!strcmp(b,"Charging\n") || !strcmp(b,"Full\n") || !strcmp(b,"Discharging\n")));
    DIR *dir=opendir("/metadata/ota/snapshots");
    CHECK(dir);
    errno=0;
    for(struct dirent *e;(e=readdir(dir));)
        CHECK(!strcmp(e->d_name,".") || !strcmp(e->d_name,".."));
    CHECK(errno==0 && !closedir(dir));
    CHECK(access("/metadata/vold",R_OK|X_OK)==0);
    absent("/metadata/ota/state");
    absent("/metadata/ota/merge_state");
    absent("/metadata/vold/checkpoint");
    absent("/metadata/vold/checkpoint_tmp");
    control_message();
}
static void mounts(void) {
    static const char *want[]={"/","/system_ext","/product","/vendor","/vendor_dlkm",
                               "/system_dlkm","/odm","/mi_ext","/data","/metadata"};
    FILE *f=fopen("/proc/self/mounts","re");
    CHECK(f);
    char *buf=NULL;
    size_t n=0;
    unsigned seen=0;
    while(getline(&buf,&n,f)>0) {
        char path[128],type[32],opt[4];
        if(sscanf(buf,"%*s %127s %31s %3s",path,type,opt)!=3) continue;
        for(unsigned i=0;i<10;i++) if(!strcmp(path,want[i])) {
            CHECK(!(seen & (1u<<i)));
            CHECK(!strcmp(type,i<8?"erofs":"f2fs") && !strcmp(opt,i<8?"ro,":"rw,"));
            seen|=1u<<i;
        }
    }
    free(buf);
    CHECK(feof(f) && !fclose(f) && seen==1023);
}
static void updates(void) {
    char out[1024];
#define PACKAGES "/system/bin/cmd","package","list","packages"
    capture((char *const[]){PACKAGES,"--user","0",MANAGER,NULL},-1,out,sizeof out,0);
    CHECK(!strcmp(out,"package:" MANAGER "\n"));
    capture((char *const[]){PACKAGES,"-u","--user","0",OTA,NULL},-1,out,sizeof out,0);
    CHECK(!strcmp(out,"package:" OTA "\n"));
    capture((char *const[]){PACKAGES,"--user","0",OTA,NULL},-1,out,sizeof out,0);
    CHECK(!out[0]);
    capture((char *const[]){"/system/bin/timeout","1","/system/bin/update_engine_client","--follow",NULL},
            -1,out,sizeof out,124);
    char *ev=strstr(out,"onStatusUpdate(");
    const char *ok="onStatusUpdate(UPDATE_STATUS_IDLE (0), 0)\n";
    CHECK(ev && !strncmp(ev,ok,strlen(ok)) && !strstr(ev+1,"onStatusUpdate(") && !strstr(out,"ERROR"));
    puts("manager present, updater frozen, engine idle");
}
