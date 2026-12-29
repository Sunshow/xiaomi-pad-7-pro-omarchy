// SPDX-License-Identifier: MIT
#include <assert.h>
#include <stdint.h>
struct image { const char *name,*device,*digest; uint64_t bytes; };
#include "resident.h"
int main(int argc,char **argv) {
    struct image im={"boot_b","sde39",BASE_SHA256,100663296};
    assert(argc==2);
    const char *current=argv[1][0]=='1'?BASE_SHA256 "  -\n":RESIDENT_SHA256 "  -\n";
    const char *other=argv[1][0]!='1'?BASE_SHA256 "  -\n":RESIDENT_SHA256 "  -\n";
    assert(!accepted_image(&im,"") && !accepted_image(&im,BASE_SHA256 "  -"));
    char tmp[69];
    for(int i=0;i<68;i++) {
        memcpy(tmp,current,sizeof tmp);
        tmp[i]^=1;
        assert(!accepted_image(&im,tmp));
    }
    im.bytes--;
    assert(!accepted_image(&im,current));
    im.bytes++;
    im.device="sde38";
    assert(!accepted_image(&im,current));
    im.device="sde39";
    assert(accepted_image(&im,current) && accepted_image(&im,current));
    assert(!accepted_image(&im,other));
    im.name="boot_a";
    im.digest="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    assert(!accepted_image(&im,current) && !accepted_image(&im,other));
    assert(accepted_image(&im,"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa  -\n"));
}
