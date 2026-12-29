# SPDX-License-Identifier: MIT
"""Render every possible pair of 0..47-byte ASCII messages with identifiable glyphs."""
from pathlib import Path
import subprocess
import sys
import tempfile


HEADER = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef size_t UINTN;
typedef uint32_t UINT32;
typedef uint8_t UINT8;
typedef char CHAR8;
typedef struct {UINT32 *Canvas;} SCREEN;
#define STATIC static
#define VOID void
#define CONST const
#define MIN(a,b) ((a) < (b) ? (a) : (b))
#define MAX(a,b) ((a) > (b) ? (a) : (b))
#define AsciiStrLen strlen
#define LEFT 280
#define W 1600
#define UNIXNU_GLYPH_WIDTH 8
#define UNIXNU_GLYPH_HEIGHT 19
static CHAR8 Detail[48], Check[48];
static UINT8 gCaFontGlyphs[95][19];
"""

TEST = r"""
static void render(const char *s, size_t width) {
    static UINT32 pixels[W*19*2];
    SCREEN screen = { pixels };
    memset(pixels, 0, sizeof(pixels));
    Line(&screen, 0, s);
    size_t n = strlen(s);
    unsigned x = LEFT + 1036 - 16*width;
    for (unsigned j = 0; j < W; ++j) {
        unsigned i = (j-x)/16;
        unsigned c = 0;
        if (j >= x && i < n && i < 37) {
            if (n <= 37 || i < 19) c = s[i];
            else if (i < 22) c = '.';
            else c = s[n-15+i-22];
        }
        unsigned mask = 0x80 >> (((j-x)/2)%8);
        assert(pixels[j] == ((c & mask) ? 0xF4C28D : 0u));
        assert(pixels[W+j] == pixels[j]);
    }
    assert(x >= LEFT+444);
}
int main(void) {
    for (int i=0; i<95; ++i) gCaFontGlyphs[i][0] = i+32;
    for (int i=0; i<=47; ++i) {
        if (i) Detail[i-1] = '!' + i;
        for (int j=0; j<=47; ++j) {
            memset(Check, 0, sizeof(Check));
            for (int k=0; k<j; ++k) Check[k]='~'-k;
            int width = MAX(i,j);
            width = MIN(37,MAX(31,width));
            render(Detail, width);
            render(Check, width);
        }
    }
    puts("PASS 2304 paired lengths, aligned text, original placement and suffix");
}
"""

if __name__ == "__main__":
    src = Path(sys.argv[1]).read_text()
    start = src.index("STATIC VOID\nLine (")
    end = src.index("STATIC VOID\nStamp (", start)
    with tempfile.TemporaryDirectory() as tmp:
        code = Path(tmp)/"line.c"
        code.write_text(HEADER + src[start:end] + TEST)
        cmd = ["cc", "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
               "-fsanitize=address,undefined", "-fno-sanitize-recover=all", code, "-o", "line"]
        subprocess.run(cmd, cwd=tmp, check=True)
        subprocess.run(["./line"], cwd=tmp, check=True)
