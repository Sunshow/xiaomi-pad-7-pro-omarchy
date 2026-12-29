// SPDX-License-Identifier: MIT
// Unit-test values are placeholders. No data here is passed to a kernel.
#include "origin.h"
#include <cassert>
#include <cstdio>
using namespace origin;
using std::string;
int main() {
    const string dev="soc/1d84000.ufshc",digest(64,'f');
    const string base="androidboot.boot_devices = \""+dev+"\"\nandroidboot.bootdevice = \"1d84000.ufshc\"\n";
    const string alg="androidboot.vbmeta.hash_alg = \"sha256\"\n";
    const string size="androidboot.vbmeta.size = \"124\"\n";
    const string body="androidboot.vbmeta.digest = \""+digest+"\"\n";
    const string good=base+alg+size+body;
    auto go=[&](string_view s,string_view name="soc/1d84000.ufshc",unsigned labels=9,bool dt=false,string_view cmd="init=/init") {
        return parse(s,cmd,dt,name,labels,Sizes{124,"a","b"},[&](string_view x,string_view key) {
            return (key=="a" && x==digest) || (key=="b" && x==string(128,'a'));
        });
    };
    assert(!go(good).refusal() && go(good).present==31 && go(good).path==23);
    assert(!go(base+size+"androidboot.vbmeta.hash_alg = \"sha512\"\nandroidboot.vbmeta.digest = \""+string(128,'a')+"\"\n").refusal());
    assert(go(good,"other").refusal()==732 && go(good,dev,8).refusal()==732);
    assert(go(good,dev,9,true).refusal()==731 && go(good,dev,9,false,"androidboot.x").refusal()==731);
    assert(go(base).refusal()==733 && go(base+alg+size).refusal()==733);
    assert(go(base+alg+body).refusal()==733 && go(base+body+size).refusal()==733);
    for (auto added:{alg,body,size,base,string("androidboot.boot_device = \"x\"\n"),
         string("androidboot.vbmeta.digest.child = \"x\"\n"),string("androidboot.test = \"1\", \"2\"\n"),
         string("androidboot.vbmeta = \"x\"\n"),string("androidboot.bad = \"\"\n"),string("broken\n")})
        assert(go(good+added).refusal()==731);
    for (auto n:{"124x","-1","0124","0","123","987654321000"})
        assert(go(base+alg+body+"androidboot.vbmeta.size = \""+n+"\"\n").refusal()==734);
    for (auto n:{string(64,'a'),string(64,'x'),string(63,'f')})
        assert(go(base+alg+size+"androidboot.vbmeta.digest = \""+n+"\"\n").refusal()==734);
    assert(go(size+base+body+"androidboot.vbmeta.hash_alg = \"unknown\"\n").refusal()==734);
    classify("bufs error",1);
    assert(kind==9 && phase==1);
    classify("ufshcd 1d84000.ufshc: probe failed",2);
    assert(kind==15 && phase==3);
    puts("PASS two matches, source conflict, path and descriptor refusals, signal classification");
}
