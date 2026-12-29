// SPDX-License-Identifier: MIT
#pragma once
#include <sys/types.h>
namespace selection {
struct Progress {
    unsigned early=0,logical=0,late=0,current=0,next=0,ok=0,files=0,parts=0,
             mounted=0,unmounted=0,released=0,cleanup=0,checks=0,detail=0;
};
inline Progress progress;
unsigned before(unsigned char a,unsigned char b,const char *const *plan);
unsigned after(dev_t system,dev_t vendor);
bool hash(const void *data,size_t n,const char *digest);
}
