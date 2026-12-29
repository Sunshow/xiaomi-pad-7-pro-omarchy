// SPDX-License-Identifier: MIT
// Recheck a single, already fully verified factory release in a virtual EFI
// guest. Only produce the three measurements. No device or boot-state APIs.
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "libavb/avb_vbmeta_image.h"
#include "libavb/avb_sha.h"
#include "measure_pins.h"

static int same(const uint8_t *data, size_t size, const uint8_t pin[32])
{
    _Alignas(16) AvbSHA256Ctx hash;
    avb_sha256_init(&hash);
    avb_sha256_update(&hash,data,size);
    return !memcmp(avb_sha256_final(&hash),pin,32);
}

// kb is the original GKI, rd is the original combined source, never a
// preselected destination. On error the caller must discard the result.
int measure44(const uint8_t *kb, size_t nk, const uint8_t *rd, size_t nr,
              const uint8_t *chain, size_t nc, uint8_t *out, size_t cap)
{
    static const size_t sizes[] = {6912,1728,1472,2816};
    static const uint64_t release[] = {0,1743465600,1,1743465600};
    static const char letters[] = "0123456789abcdef";
    static const char method[] = "androidboot.vbmeta.hash_alg=";
    static const char prefix[] = "\nandroidboot.vbmeta.size=";
    const char *algorithm=NULL;
    static const char field[] = "\nandroidboot.vbmeta.digest=";
    if (!out || cap!=156) return 1;
    memset(out,0,cap);
    if (!kb || !rd || !chain || nk!=35817984 || nr!=22337604 || nc!=12928) return 2;
    size_t total=0;
    _Alignas(16) AvbSHA256Ctx hash;
    avb_sha256_init(&hash);
    for (unsigned i=0;i<4;i++) {
        if (total>nc || sizes[i]>nc-total) return 3;
        const uint8_t *data=chain+total, *key=NULL;
        size_t keylen=0;
        if (avb_vbmeta_image_verify(data,sizes[i],&key,&keylen)!=AVB_VBMETA_VERIFY_RESULT_OK)
            return 10+i;
        if (!key || keylen!=520 || !same(key,keylen,release_key)) return 20+i;
        AvbVBMetaImageHeader h;
        avb_vbmeta_image_header_to_host_byte_order((const AvbVBMetaImageHeader *)data,&h);
        if (h.flags || h.rollback_index!=release[i] ||
            h.algorithm_type!=AVB_ALGORITHM_TYPE_SHA256_RSA2048 ||
            h.authentication_data_block_size+h.auxiliary_data_block_size+sizeof(h)!=sizes[i] ||
            !same(data,sizes[i],meta_pin[i])) return 30+i;
        if (!i && h.algorithm_type==AVB_ALGORITHM_TYPE_SHA256_RSA2048) algorithm="sha256";
        avb_sha256_update(&hash,data,sizes[i]);
        total+=sizes[i];
    }
    if (total!=nc) return 4;
    if (!same(kb,nk,kernel_pin)) return 40;
    if (!same(rd,20026575,vendor_pin)) return 41;
    if (!same(rd+20026575,2307770,generic_pin)) return 42;
    for (size_t i=22334345;i<22336719;i++) if (rd[i]) return 43;
    const uint8_t *digest=avb_sha256_final(&hash);
    uint8_t digits[8];
    unsigned n=0;
    for (;total;total/=10) digits[n++]='0'+total%10;
    if (!algorithm || n+sizeof(method)-1+6+sizeof(prefix)-1+sizeof(field)-1+65!=cap) return 44;
    memcpy(out,method,sizeof(method)-1);
    out+=sizeof(method)-1;
    memcpy(out,algorithm,6);
    out+=6;
    memcpy(out,prefix,sizeof(prefix)-1);
    out+=sizeof(prefix)-1;
    while (n) *out++=digits[--n];
    memcpy(out,field,sizeof(field)-1);
    out+=sizeof(field)-1;
    for (unsigned i=0;i<32;i++) {
        *out++=letters[digest[i]>>4];
        *out++=letters[digest[i]&15];
    }
    *out='\n';
    return 0;
}
