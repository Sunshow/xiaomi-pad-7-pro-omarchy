// SPDX-License-Identifier: MIT
// Extract of the preflight checks. Host and storage adapters are not included.
#define BAT "/sys/class/power_supply/qcom-battmgr-bat/"
static void missing(const char *p) {
    struct stat st;
    CHECK(lstat(p,&st)<0 && errno==ENOENT);
}
static void linux_guards(void) {
    char s[1024],last;
    long pct,temp;
    int fd=open("/sys/firmware/devicetree/base/model",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    const char expected[]="Xiaomi Pad 7 Pro (muyu)";
    CHECK(fd>=0 && read(fd,s,sizeof s)==sizeof expected && !close(fd) && !memcmp(s,expected,sizeof expected));
    CHECK(eq(BAT "health","Good\n"));
    CHECK(attr(BAT "capacity",s,sizeof s) && sscanf(s,"%ld %c",&pct,&last)==1 && pct>=30 && pct<=100);
    CHECK(attr(BAT "temp",s,sizeof s) && sscanf(s,"%ld %c",&temp,&last)==1 && temp>=50 && temp<=430);
    CHECK(eq(BAT "status","Charging\n") || eq(BAT "status","Full\n") || eq(BAT "status","Discharging\n"));
    missing("/var/lib/pacman/db.lck");
    missing("/run/systemd/shutdown/scheduled");
    CHECK(attr(SYS "sda33/uevent",s,sizeof s) && strstr(s,"\nPARTNAME=linux\n") && eq(SYS "sda33/size","268437464\n"));
    CHECK(attr(SYS "sda12/uevent",s,sizeof s) && strstr(s,"\nPARTNAME=misc\n"));
    struct statfs root;
    CHECK(!statfs("/",&root) && root.f_type==0x9123683e);
    capture((char *const[]){"/usr/bin/findmnt","-no","SOURCE,FSTYPE","/",NULL},-1,s,sizeof s,0);
    CHECK(!strcmp(s,"/dev/sda33[/@] btrfs\n"));
    capture((char *const[]){"/usr/bin/btrfs","device","stats","-c","/",NULL},-1,s,sizeof s,0);
    control_message();
}
