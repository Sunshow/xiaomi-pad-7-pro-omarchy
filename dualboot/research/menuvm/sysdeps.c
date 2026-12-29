// SPDX-License-Identifier: MIT
// Fixed invocation-scoped allocation for the AOSP verifier in virtual EFI.
// The caller resets and wipes this space on every return, including errors.
#include <string.h>
#include "libavb/avb_sysdeps.h"
static _Alignas(16) unsigned char pool[32768];
static size_t cursor;
void reset44(void) {
    volatile unsigned char *p=pool;
    for (size_t i=0;i<cursor;i++) p[i]=0;
    cursor=0;
}
void *avb_malloc_(size_t n) {
    if (!n || n>sizeof(pool)-cursor) return NULL;
    void *r=pool+cursor;
    cursor+=(n+15)&~(size_t)15;
    return r;
}
void avb_free(void *p) { (void)p; }
int avb_memcmp(const void *a,const void *b,size_t n) { return memcmp(a,b,n); }
void *avb_memcpy(void *d,const void *s,size_t n) { return memcpy(d,s,n); }
void *avb_memset(void *d,int v,size_t n) { return memset(d,v,n); }
size_t avb_strlen(const char *s) { return strlen(s); }
int avb_strncmp(const char *a,const char *b,size_t n) {
    for (size_t i=0;i<n;i++) {
        int d=(unsigned char)a[i]-(unsigned char)b[i];
        if (d || !a[i]) return d;
    }
    return 0;
}
int avb_strcmp(const char *a,const char *b) { return avb_strncmp(a,b,SIZE_MAX); }
void avb_print(const char *s) { (void)s; }
void avb_printv(const char *s,...) { (void)s; }
void avb_printf(const char *s,...) { (void)s; }
void avb_abort(void) { __builtin_trap(); }
uint32_t avb_div_by_10(uint64_t *n) { uint32_t r=*n%10; *n/=10; return r; }
