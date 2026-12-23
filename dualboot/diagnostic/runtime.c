// SPDX-License-Identifier: MIT
// Freestanding routines used by the read-only portion of libfdt.
#include <stddef.h>
#include <stdint.h>

int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *p = a, *q = b;
    for (size_t i = 0; i < n; ++i)
        if (p[i] != q[i]) return (int)p[i] - q[i];
    return 0;
}
void *memchr(const void *s, int c, size_t n) {
    const uint8_t *p = s;
    for (size_t i = 0; i < n; ++i)
        if (p[i] == (uint8_t)c) return (void *)(p+i);
    return NULL;
}
size_t strlen(const char *s) {
    size_t n = 0;
    while (s[n]) ++n;
    return n;
}
char *strrchr(const char *s, int c) {
    char *last = NULL;
    do { if (*s == (char)c) last = (char *)s; } while (*s++);
    return last;
}
