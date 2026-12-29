// SPDX-License-Identifier: MIT
// Test the same checks used by PID 1, with synthetic sysfs and real sample
// buffers. No /sys or /dev access, no module loading and no privileged calls.
#include <cstdint>
#include <sys/types.h>
#include <cassert>
#include <cstdio>
#include <map>
#include "plan.h"
#include "checks.h"
using namespace test38;
struct Fixtures {
    std::map<string,string> data;
    int scenario;
    unsigned reads=0;
    unsigned cmp=0;
    FILE *file;
    explicit Fixtures(int s):scenario(s),file(fopen("fixtures.bin","rb")) {
        assert(file);
        data[string(ctrl)+"/attributes/boot_lun_enabled"]=s==422?"0x00000001\n":"0x00000002\n";
        data[string(disk)+"/queue/logical_block_size"]=s==423?"512\n":"4096\n";
        data[string(disk)+"/size"]="495599616\n";
        data[string(disk)+"/dev"]="8:0\n";
        data[string(part)+"/dev"]=s==428?"259:0\n":"259:45\n";
        for (auto &p:required) {
            string base=string(disk)+p.num;
            data[base+"/start"]=p.start;
            data[base+"/size"]=p.size;
            data[base+"/partition"]=string(p.num)+"\n";
            data[base+"/uevent"]=string("MAJOR=259\nMINOR=45\nDEVNAME=sda")+p.num+
                "\nDEVTYPE=partition\nPARTN="+p.num+"\nPARTNAME="+p.name+"\n";
        }
        if (s==425) data[string(part)+"/start"]="1671169\n";
        if (s==426) data[string(disk)+"32/uevent"]+="PARTNAME=userdata\n";
        if (s==427) data[string(disk)+"33/size"]="268437463\n";
    }
    ~Fixtures() {assert(fclose(file)==0);}
    string get(const string &key) {return data.at(key);}
    bool same(const string &a,const string &b) {
        ++cmp;
        if (cmp==1) return a==string(ctrl)+"/of_node" && b=="/sys/firmware/devicetree/base/soc/ufshc@1d84000";
        if (cmp==2) return scenario!=421 && a==string(ctrl)+"/host0/target0:0:0/0:0:0:0/block/sda" && b==disk;
        if (a==part && b=="/sys/dev/block/259:45") return true;
        return a.starts_with(disk) && b==string(disk)+"/sda"+a.substr(string(disk).size());
    }
    bool clean(){return scenario!=429;}
    bool unique(){return scenario!=424;}
    bool page(void *buf,off_t off) {
        assert(reads<30 && off==samples[reads].offset);
        ++reads;
        if (scenario==442 && reads==7) return false;
        assert(fread(buf,4096,1,file)==1);
        if (scenario==443 && reads==21) static_cast<char *>(buf)[40]^=1;
        return true;
    }
};
int main() {
    for (int k:{0,421,422,423,424,425,426,427,428,429,442,443}) {
        Fixtures f(k);
        unsigned x=0,y=0,count=0;
        unsigned code=layout(f,x,y);
        if (!code) code=compare(f,count);
        assert(code==unsigned(k));
        assert(count==(k==0?30U:k==442?6U:k==443?20U:0U));
        assert(f.reads==(count+(k==442 || k==443)));
        printf("PASS code=%u pages=%u\n",code,count);
    }
    unsigned maj=0,min=0;
    for (auto bad:{"259:0\n","259:01\n","259:-1\n","259:+1\n","259:1048576\n","8:0\n","259:4  \n","259:3","259:1:2\n"})
        assert(!device(bad,maj,min));
    assert(device("259:46\n",maj,min) && maj==259 && min==46);
    assert(!quiet("0 0 0\n"));
    assert(!quiet(""));
    for (int i=-1;i<17;++i) {
        string t;
        for (int k=0;k<17;++k)t+=k==i?"  1":"  0";
        assert(quiet(t+"\n")==!((i>=4 && i<=7) || (i>=11 && i<=14)));
    }
    puts("PASS 10 device IDs and 20 counter sets");
}
