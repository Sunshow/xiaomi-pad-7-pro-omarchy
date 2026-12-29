// SPDX-License-Identifier: MIT
// Store aggregate flags only, never show raw kernel lines or identifiers.
#include <sys/klog.h>
#include <limits.h>

static unsigned logmask() {
    static char buf[1024*1024+1];
    int len=klogctl(3,buf,sizeof(buf)-1); // SYSLOG_ACTION_READ_ALL, no clearing
    if (len<=0) return 256;
    string_view input(buf,len);
    unsigned seen=0;
    while (!input.empty()) {
        auto next=input.find('\n');
        auto s=input.substr(0,next);
        auto has=[&](const char *k){return s.find(k)!=string_view::npos;};
        if (has("Unable to find cma area") || (has("failed to allocate") && has("pool for atomic"))) seen|=1;
        if (has("TBU failed probe")) seen|=2;
        if (has("command db missing") || has("failed to get voter")) seen|=4;
        if (has("deferred probe") || has("supplier ") || has("-517")) seen|=8;
        if (has("failed") || has("error") || has("Failed") || has("not ready")) {
            if (has("smmu") || has("SMMU") || has("15000000.")) seen|=16;
            if (has("ufs") || has("UFS") || has("1d84000.")) seen|=32;
            if (has("interconnect") || has("bcm_voter") || has("rpmh") || has("clock-controller")) seen|=64;
        }
        if (has("WARNING: CPU:")) seen|=128;
        if (next==string_view::npos) break;
        input.remove_prefix(next+1);
    }
    return seen;
}
static void observe(System &s) {
    const char *timing[]={"/soc/dma_dev","/soc/clock-controller@ade0000","/soc/clock-controller@af00000",
                          "/soc/rsc@add4000","/soc/rsc@af20000","/soc/crm@1d01000","/soc/rsc@17a00000"};
    const char *vote[]={"/soc/rsc@17a00000/drv@2/bcm_voter","/soc/rsc@af20000/drv@0/bcm_voter",
                       "/soc/rsc@add4000/drv@0/bcm_voter","/soc/rsc@add4000/drv@1/bcm_voter",
                       "/soc/rsc@add4000/drv@2/bcm_voter","/soc/bcm_voter@0"};
    const char *noc[]={"/soc/interconnect@1","/soc/interconnect@24100000","/soc/interconnect@16E0000",
                       "/soc/interconnect@1600000","/soc/interconnect@1680000","/soc/interconnect@1400000",
                       "/soc/interconnect@7430000","/soc/interconnect@16C0000","/soc/interconnect@320C0000"};
    const char *child[]={"anoc_1_qtb@16f1000","anoc_2_qtb@171a000","cam_hf_qtb@14d2000",
                         "lpass_qtb@7b3000","mdp_hf_qtb@14d0000","nsp_qtb@7d3000","pcie_qtb@16cd000","sf_qtb@1451000"};
    const char *wait[]={"/soc/ufshc@1d84000","/soc/apps-smmu@15000000","/soc/dma_dev",
                        "/soc/rsc@add4000","/soc/rsc@af20000","/soc/interconnect@1","/soc/interconnect@24100000",
                        "/soc/clock-controller@ade0000","/soc/clock-controller@af00000"};
    available=clocks=voters=paths=children=pending=0;
    bool ran=s.each("/sys/bus/platform/devices",[&](const string &n){
        string d="/sys/bus/platform/devices/"+n;
        char link[PATH_MAX];
        ssize_t len=readlink((d+"/of_node").c_str(),link,sizeof(link));
        if (len<=0 || size_t(len)>=sizeof(link)) return true;
        string_view full(link,len);
        constexpr string_view pivot="/firmware/devicetree/base";
        auto pos=full.find(pivot);
        if (pos==string_view::npos) return true;
        auto of=full.substr(pos+pivot.size());
        bool bound=exists(d+"/driver");
        for (unsigned i=0;i<7;++i) if (of==timing[i] && s.same(d+"/of_node",DT34+string(timing[i]))) {
            available|=1U<<i;
            if (bound) clocks|=1U<<i;
        }
        if (bound) {
            for (unsigned i=0;i<6;++i) if (of==vote[i]) voters|=1U<<i;
            for (unsigned i=0;i<9;++i) if (of==noc[i]) paths|=1U<<i;
            constexpr string_view prefix="/soc/apps-smmu@15000000/";
            if (of.starts_with(prefix)) for (unsigned i=0;i<8;++i)
                if (of.substr(prefix.size())==child[i]) children|=1U<<i;
        } else for (unsigned i=0;i<9;++i) if (of==wait[i] && s.get(d+"/waiting_for_supplier")=="1\n")
            pending|=1U<<i;
        return true;
    });
    if (!ran) {available=0;clocks=999;}
    signals39=logmask();
    dprintf(1,"OBS39 row=%u clocks=%u votes=%u paths=%u children=%u waiting=%u logs=%u\n",
            row,clocks,voters,paths,children,pending,signals39);
}
