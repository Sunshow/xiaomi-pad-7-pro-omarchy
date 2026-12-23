// SPDX-License-Identifier: MIT
// Host adapter for the same BaseUefiDecompressLib source used by Mu DXE.
#include <stdint.h>
#include <string.h>
#include <assert.h>

uint64_t LShiftU64(uint64_t n, unsigned count) { assert(count < 64); return n << count; }
uint32_t ReadUnaligned32(const void *p) { uint32_t n; memcpy(&n, p, sizeof n); return n; }
void *SetMem(void *p, size_t n, unsigned char b) { return memset(p, b, n); }
void *SetMem16(void *p, size_t n, uint16_t b) {
    assert(n % 2 == 0);
    for (size_t i = 0; i < n / 2; i++) ((uint16_t *)p)[i] = b;
    return p;
}
