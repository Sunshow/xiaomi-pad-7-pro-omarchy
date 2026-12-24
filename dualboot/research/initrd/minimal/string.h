/* SPDX-License-Identifier: MIT */
/* Declarations for libfdt under clang's freestanding Windows target. */
#include <stddef.h>
size_t strlen(const char *);
int memcmp(const void *, const void *, size_t);
char *strrchr(const char *, int);
void *memchr(const void *, int, size_t);
void *memcpy(void *, const void *, size_t);
void *memmove(void *, const void *, size_t);
void *memset(void *, int, size_t);
size_t strnlen(const char *, size_t);
