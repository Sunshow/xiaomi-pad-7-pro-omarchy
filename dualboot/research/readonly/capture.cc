// SPDX-License-Identifier: MIT
// Local binary fixture only. Nothing is returned except aggregate state.
#include "state.h"
#include <cstdio>
#include <initializer_list>
#include <unistd.h>
#include <sys/stat.h>
int main() {
    using namespace boot_query;
    struct stat st{};
    if (fstat(0,&st) || !S_ISREG(st.st_mode) || st.st_size!=57344) return 1;
    Copy a{}, b{};
    if (pread(0,&a,sizeof(a),24576)!=sizeof(a) ||
        pread(0,&b,sizeof(b),40960)!=sizeof(b)) return 2;
    if (parse(a,b,499711)!=State{'b',3,0}) return 3;
    for (unsigned i=0;i<2;++i) {
        auto &c=i?b:a;
        for (auto offset:{0,16,32,72,80,88}) {
            c.header[offset]^=1;
            if (parse(a,b,499711)!=invalid) return 4;
            c.header[offset]^=1;
        }
        for (unsigned j=0;j<count;++j) {
            c.entries[j*stride+54]^=1;
            if (parse(a,b,499711)!=invalid) return 5;
            c.entries[j*stride+54]^=1;
        }
    }
    puts("PASS capture active=b success=3 bad=0 rejects=204");
}
