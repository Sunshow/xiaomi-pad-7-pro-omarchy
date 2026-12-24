// SPDX-License-Identifier: MIT
// Freestanding dependencies of the COFF libfdt objects.
#include <stddef.h>
#include <stdint.h>
size_t strnlen(const char *s, size_t cap)
{
    size_t i = 0;
    while (i < cap && s[i]) ++i;
    return i;
}
void *memcpy(void *to, const void *from, size_t count)
{
    unsigned char *p = to;
    const unsigned char *q = from;
    for (size_t i = 0; i < count; ++i) p[i] = q[i];
    return to;
}
void *memmove(void *to, const void *from, size_t count)
{
    unsigned char *p = to;
    const unsigned char *q = from;
    if ((uintptr_t)p < (uintptr_t)q) return memcpy(to, from, count);
    for (size_t i = count; i > 0; --i) p[i-1] = q[i-1];
    return to;
}
