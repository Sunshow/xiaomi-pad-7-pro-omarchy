// SPDX-License-Identifier: MIT
// Compare the entire tree after in-memory edits, including strings and padding.
#include <assert.h>
#include <libfdt.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int detach_pair(const void *, void *, unsigned, unsigned, unsigned long long, unsigned);
int retarget_pair(const void *, void *, unsigned, unsigned, unsigned long long, unsigned,
                  unsigned long long);
enum { CAP = 2u << 20, N = 22337604u };
static const char *lo = "linux,initrd-start", *hi = "linux,initrd-end";
static const uint64_t known = 0xb6ab1000;
static unsigned cases;

static void check(const void *data, int expected)
{
    const unsigned size = fdt_totalsize(data);
    unsigned char *out = malloc(CAP), *before = malloc(size);
    assert(out && before && size <= CAP);
    memcpy(before, data, size);
    memset(out, 0x33, CAP);
    assert(!detach_pair(data, out, size, size-1, known, N));
    assert(!detach_pair(data, out, size-1, CAP, known, N));
    assert(!detach_pair(data, out, size, CAP, known+1, N));
    assert(!detach_pair(data, out, size, CAP, known, N+1));
    assert(!detach_pair(data, out, size, CAP, known, N-2));
    assert(!detach_pair(data, out, size, CAP, UINT64_MAX-1, N));
    assert(!detach_pair(data, before+1, size, size, known, N));
    assert(!detach_pair(data, (void *)data, size, size, known, N));
    assert(!detach_pair(data, (unsigned char *)data+8, size, size, known, N));
    assert(detach_pair(data, out, size, CAP, known, N) == expected);
    assert(!memcmp(data, before, size));
    if (expected) {
        int node = fdt_path_offset(before, "/chosen"), count = 0;
        int off;
        fdt_for_each_property_offset(off, data, node) {
            int len;
            const char *key = NULL;
            const uint8_t *v = fdt_getprop_by_offset(data, off, &key, &len);
            assert(v && key);
            if (strcmp(key, lo) && strcmp(key, hi)) continue;
            assert(len == 4 || len == 8);
            size_t pos = v - (const uint8_t *)data - 12;
            for (int i = 0; i < 12+len; i += 4)
                memcpy(before + pos + i, "\0\0\0\4", 4);
            ++count;
        }
        assert(off == -FDT_ERR_NOTFOUND && count == 2);
        assert(!memcmp(out, before, size));
        assert(!fdt_check_full(out, size));
    }
    if (size < CAP) assert(out[size] == 0x33);
    // Independently reconstruct the expected bytes by editing the input copy
    // with libfdt. The rest of the DT, including padding, must be unchanged.
    memcpy(before, data, size);
    assert(!retarget_pair(data, out, size, CAP, known, N, known));
    assert(!retarget_pair(data, out, size, CAP, known, N, known - 4096));
    assert(!retarget_pair(data, out, size, CAP, known, N, known + 4096));
    assert(!retarget_pair(data, out, size, CAP, known, N, 1));
    assert(!retarget_pair(data, out, size, CAP, known, N, UINT64_MAX - 4095));
    assert(!retarget_pair(data, out, size, CAP, known, N, 0));
    for (int high = 0; high <= 1; ++high) {
        uint64_t dst = high ? 0x100000000ULL : 0xc8000000ULL;
        int chosen = fdt_path_offset(data, "/chosen"), length = -1;
        if (expected) assert(fdt_getprop(data, chosen, lo, &length));
        int allowed = expected && (length == 8 || !high);
        assert(retarget_pair(data, out, size, CAP, known, N, dst) == allowed);
        assert(!memcmp(data, before, size));
        if (allowed) {
            unsigned char *reference = malloc(size);
            assert(reference);
            memcpy(reference, data, size);
            int off, changed = 0;
            fdt_for_each_property_offset(off, data, chosen) {
                const char *key;
                int width;
                const uint8_t *v = fdt_getprop_by_offset(data, off, &key, &width);
                assert(v && key);
                if (strcmp(key, lo) && strcmp(key, hi)) continue;
                assert(width == length);
                uint64_t val = dst + (!strcmp(key, hi) ? N : 0);
                size_t pos = v - (const uint8_t *)data;
                for (int i = 0; i < width; ++i)
                    reference[pos + width - 1 - i] = val >> (8*i);
                ++changed;
            }
            assert(changed == 2 && !memcmp(reference, out, size));
            free(reference);
        }
    }
    ++cases;
    free(before);
    free(out);
}

int main(int argc, char **argv)
{
    assert(argc == 5);
    for (int i = 1; i < argc; ++i) {
        unsigned char *raw = malloc(CAP), *buf = malloc(CAP);
        FILE *in = fopen(argv[i], "rb");
        assert(raw && buf && in);
        size_t n = fread(raw, 1, CAP, in);
        assert(n < CAP && !ferror(in) && !fclose(in) && !fdt_check_full(raw, n));
        assert(!fdt_open_into(raw, buf, CAP-64));
        int node = fdt_path_offset(buf, "/chosen");
        assert(node > 0);
        check(buf, 0);
        assert(!fdt_setprop_u64(buf, node, lo, known));
        check(buf, 0);
        assert(!fdt_setprop_u64(buf, node, hi, known + N));
        check(buf, 1);
        assert(!fdt_setprop_u32(buf, node, hi, known + N));
        check(buf, 0);
        assert(!fdt_setprop_u32(buf, node, lo, known));
        check(buf, 1);
        assert(!fdt_setprop_u32(buf, node, lo, known + 1));
        check(buf, 0);
        assert(!fdt_setprop_u32(buf, node, lo, known));
        assert(!fdt_setprop_u32(buf, node, hi, known + N - 1));
        check(buf, 0);
        assert(!fdt_setprop_u32(buf, node, hi, known + N));
        assert(fdt_add_subnode(buf, 0, "chosen@1") > 0);
        check(buf, 0);
        free(raw);
        free(buf);
    }
    printf("PASS %u board-tree cases plus 9 bad arguments plus 8 retarget checks per case, exact DT diffs\n", cases);
}
