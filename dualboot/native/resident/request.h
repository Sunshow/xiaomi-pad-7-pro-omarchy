// SPDX-License-Identifier: MIT
#pragma once
/* The booted kernel consumes its request and stages this root-only file in /run.
 * Never accept a persisted request from another boot, or a direct CLI launch. */
static void resident_request(const char *argv0) {
    struct utsname m;
    struct stat st;
    struct statfs run;
    char text[128];
    const char *binary="/usr/local/lib/muyu-native/prepare-a";
    const char *marker="/run/muyu-native/confirmed-a";
    CHECK(!uname(&m) && !strcmp(m.version,"#M48 SMP PREEMPT_DYNAMIC Tue Dec 22 06:52:38 UTC 2026"));
    CHECK(getppid()==1 && !strcmp(argv0,binary));
    CHECK(!lstat(binary,&st) && S_ISREG(st.st_mode) && !st.st_uid && !st.st_gid &&
          (st.st_mode&07777)==0700 && st.st_nlink==1);
    CHECK(!statfs("/run/muyu-native",&run) && run.f_type==0x01021994);
    CHECK(!lstat("/run/muyu-native",&st) && S_ISDIR(st.st_mode) && !st.st_uid &&
          !st.st_gid && (st.st_mode&07777)==0700);
    CHECK(!lstat(marker,&st) && S_ISREG(st.st_mode) && !st.st_uid && !st.st_gid &&
          (st.st_mode&07777)==0600 && st.st_nlink==1 && eq(marker,"M48-confirmed-A\n"));
    int fd=open("/sys/kernel/notes",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    CHECK(fd>=0);
    capture((char *const[]){SUM,NULL},fd,text,sizeof text,0);
    CHECK(!close(fd) && !strcmp(text,"b27a0de6e7e8ac8a4a291dae23b933a6025c2be2c5cb27141c86a3f4ea1a2f81  -\n"));
    puts("M48 request and kernel notes checked");
}
