// SPDX-License-Identifier: MIT
#pragma once
#include <string.h>
#include <stdbool.h>
#define RESIDENT_SHA256 "6d1d1117a283417fba4f4a8c270339bcf4bc1587232b28939c099e61e0c65ef4"
#define BASE_SHA256 "1cc350c0ea3101738507cd6f99f9b56f645751faf741727192eeabefdd61b471"
/* Keep a single boot_b identity throughout each validated transaction. */
static bool accepted_image(const struct image *im,const char *answer) {
    static int previous;
    if(strlen(answer)!=68 || strcmp(answer+64,"  -\n")) return false;
    if(strcmp(im->name,"boot_b")) return !memcmp(answer,im->digest,64);
    if(strcmp(im->device,"sde39") || im->bytes!=100663296 ||
       strcmp(im->digest,BASE_SHA256)) return false;
    int generation=!memcmp(answer,BASE_SHA256,64) ? 1 :
                   !memcmp(answer,RESIDENT_SHA256,64) ? 2 : 0;
    if(!generation || (previous && previous!=generation)) return false;
    previous=generation;
    return true;
}
