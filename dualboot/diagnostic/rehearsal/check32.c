// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdlib.h>
#include "inspect32.c"

int main(void)
{
    unsigned char *a = malloc(MAXTREE), *b = malloc(MAXTREE), *ref = malloc(MAXTREE);
    if (!a || !b || !ref) abort();
    size_t len = fread(a,1,MAXTREE,stdin);
    if (!feof(stdin) || ferror(stdin)) abort();
    memcpy(ref,a,len);
    unsigned long long v[4] = {0};
    inspect32(a, len, b, MAXTREE, v);
    if (memcmp(a, ref, len)) abort();
    printf("%llx %llx %llx %llx\n", v[0],v[1],v[2],v[3]);
    if (v[1]) {
        int chosen = fdt_path_offset(b, "/chosen"), n;
        unsigned char *p = (unsigned char *)fdt_getprop(b, chosen, "bootargs", &n);
        if (!p || n < 1) abort();
        *p ^= 1;
        if (equal32(a,b)) abort();
        *p ^= 1;
        if (!equal32(a,b) || fwrite(b,1,v[1],stdout) != v[1]) abort();
    }
    free(a);
    free(b);
    free(ref);
    return 0;
}
