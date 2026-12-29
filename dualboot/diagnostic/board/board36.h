// SPDX-License-Identifier: MIT
// Numeric comparisons only. No strings or full property values leave EFI.
struct fact36 { const char *key; const uint8_t *data; int len; };
#include "values36.inc"

#define VIEW36_BYTES 470364U
__asm__(".section .rdata,\"dr\"\n.balign 16\n.globl view36\nview36:\n.incbin \"view36.lz4\"\n"
        "end_view36:\n.text");
extern const uint8_t view36[], end_view36[];

static void identity36(const void *dt, word33 *out)
{
    word33 seen=0, match=0, bad=0, lengths=0, extra=0;
    for (unsigned i=0; i<sizeof(facts)/sizeof(facts[0]); ++i) {
        int n;
        const struct fact36 *f=&facts[i];
        int times=count(dt,0,f->key);
        if (!times) continue;
        const uint8_t *p=fdt_getprop(dt,0,f->key,&n);
        if (!p || n<0 || times!=1) { bad|=1U<<i; continue; }
        seen|=1U<<i;
        lengths|=(word33)(n<255?n:255)<<(8*i);
        if (n==f->len && !memcmp(p,f->data,n)) match|=1U<<i;
        if (i==2 && n>0 && !(n%8) && n<=128) {
            unsigned found=0;
            for (int j=0;j<n;j+=8)
                if (load_be(p+j,4)==0x282 && load_be(p+j+4,4)==0x10000) ++found;
            if (found==1) extra|=1;
        }
    }
    if (!fdt_node_check_compatible(dt,0,"qcom,cliffs-mtp")) extra|=2;
    if (!fdt_node_check_compatible(dt,0,"qcom,cliffs")) extra|=4;
    if (!fdt_node_check_compatible(dt,0,"qcom,mtp")) extra|=8;
    if (!fdt_node_check_compatible(dt,0,"xiaomi,muyu")) extra|=16;
    if (!fdt_node_check_compatible(dt,0,"qcom,sm8635")) extra|=32;
    out[14]=seen|(match<<8)|(bad<<16)|(extra<<24);
    out[15]=lengths;
}
