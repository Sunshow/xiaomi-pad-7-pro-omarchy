// SPDX-License-Identifier: MIT
// Additional dependency of freestanding libfdt's editing routines.
#include <stddef.h>
void *memset(void *dst, int value, size_t n)
{
    unsigned char *p = dst;
    while (n--) *p++ = (unsigned char)value;
    return dst;
}
