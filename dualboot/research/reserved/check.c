// SPDX-License-Identifier: MIT
// Host test. Read a single fixture on stdin and return the packed copy on success.
#include <libfdt.h>
#include <stdio.h>
#include <stdlib.h>

int protect_pair(const void *, void *, unsigned, unsigned,
                 unsigned long long, unsigned, unsigned long long);
enum { CAP = 2u << 20 };
#define CHECK(x) do { if (!(x)) abort(); } while (0)
#define TRY(from, to, size, start, nbytes, end) \
    protect_pair(from, to, n, size, start, nbytes, end)

int main(void)
{
    const uint64_t start = 0xb6ab1000, end = 0xb8000000;
    const unsigned len = 22337604;
    unsigned char *ref = malloc(CAP), *pool = malloc(CAP*2);
    CHECK(ref && pool);
    size_t n = fread(ref, 1, CAP, stdin);
    CHECK(n >= 40 && n < CAP-8192 && feof(stdin) && !ferror(stdin));
    unsigned char *src = pool + CAP-4096, *dst = malloc(CAP);
    CHECK(dst);
    memcpy(src, ref, n);
    memset(dst, 0xdd, CAP);
    CHECK(!TRY(src, pool, CAP, start, len, end)); // growth overlaps src
    CHECK(!TRY(src, src, CAP, start, len, end));
    CHECK(!TRY(src, dst, n, start, len, end));
    CHECK(!TRY(src, dst, CAP+1, start, len, end));
    CHECK(!TRY(src, dst, CAP, start+4096, len, end));
    CHECK(!TRY(src, dst, CAP, start, len-1, end));
    CHECK(!TRY(src, dst, CAP, start, len, end-4096));
    CHECK(!memcmp(src, ref, n));
    if (TRY(src, dst, CAP, start, len, end)) {
        unsigned out = fdt_totalsize(dst);
        CHECK(out <= CAP && fwrite(dst, 1, out, stdout) == out);
    }
    CHECK(!memcmp(src, ref, n));
    free(dst);
    free(pool);
    free(ref);
    return 0;
}
