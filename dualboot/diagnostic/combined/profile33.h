// SPDX-License-Identifier: MIT
// A bounded independent profile for the observed fastboot config. Diagnostic
// only. No boot policy, string logging, filesystem or device operations.
#define CFG33 865U
#define TAIL33 (CFG33 + 20U)
#define FRONT33 22336719U
#define F33(n) (1ULL << (n))
typedef const unsigned char *input33;
typedef unsigned long long word33;

static unsigned le33(input33 p)
{
    return p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24;
}

static unsigned sum33(input33 p)
{
    unsigned sum = 0;
    for (unsigned i = 0; i < CFG33; ++i) sum += p[i];
    return sum;
}

static int is33(input33 p, unsigned n, const char *s)
{
    return n == strlen(s) && !memcmp(p,s,n);
}

static int starts33(input33 p, unsigned n, const char *s)
{
    return n >= strlen(s) && !memcmp(p,s,strlen(s));
}

static int name33(unsigned x)
{
    return (x >= 'a' && x <= 'z') || (x >= 'A' && x <= 'Z') ||
           (x >= '0' && x <= '9') || x == '_' || x == '-' || x == '.';
}

static int blank33(unsigned x) { return x == ' ' || x == '\t'; }

// Report presence/ambiguity for each source, even if another already rejects.
static word33 args33(input33 p, unsigned n)
{
    if (!p || n != 1437 || p[n-1]) return 0;
    word33 m = 1;
    for (unsigned i = 0; i < n-1;) {
        while (i < n-1 && p[i] == ' ') ++i;
        if (i == n-1) break;
        unsigned start = i;
        while (i < n-1 && p[i] != ' ') {
            unsigned c = p[i++];
            if (c < 33 || c >= 127 || c == '"' || c == 39 || c == '\\') m |= 8;
        }
        unsigned width = i-start;
        input33 x = p+start;
        if (is33(x,width,"init=/init")) m |= (m & 2) ? 16 : 2;
        else if (is33(x,width,"bootconfig")) m |= (m & 4) ? 16 : 4;
        else if (starts33(x,width,"androidboot.")) m |= 32;
        else if (starts33(x,width,"init=") || starts33(x,width,"rdinit=") ||
                 starts33(x,width,"root=") || starts33(x,width,"bootconfig=") ||
                 starts33(x,width,"skip_initramfs") || starts33(x,width,"recovery") ||
                 starts33(x,width,"charger") || is33(x,width,"--")) m |= 64;
        else if (starts33(x,width,"androidboot") || starts33(x,width,"ro.boot.")) m |= 128;
    }
    return m;
}

static int controller33(input33 p, unsigned n)
{
    const char ctl[] = "1d84000.ufshc";
    unsigned matches = 0;
    for (unsigned i=0; i<n; ++i) {
        if (i+1<n && p[i]=='_' && (p[i+1]=='a' || p[i+1]=='b')) return 0;
        if ((!i || p[i-1] == '/') && is33(p+i,n-i,ctl)) ++matches;
    }
    return matches == 1;
}

// Accept exactly one hardware parent with hardware.sku. Reject repeated keys,
// other parent/leaf pairs, unsupported syntax and conflicting input sources.
static word33 cfg33(input33 p, unsigned len, unsigned char slot, unsigned *pos)
{
    static const char *const must[] = {"slot_suffix","force_normal_boot","fstab_suffix",
                                      "hardware","hardware.sku","bootdevice","boot_devices"};
    static const char *const veto[] = {"slot","mode","bootmode","recovery","force_recovery",
        "super_partition","android_dt_dir","boot_device","skip_initramfs","charger"};
    unsigned short start[29], sizes[29];
    unsigned rows=0, at=0;
    word33 m=0;
    *pos=0;
    if (!p || len != TAIL33 || p[CFG33-1] || le33(p+CFG33)!=CFG33 ||
        le33(p+CFG33+4)!=sum33(p) || memcmp(p+CFG33+8,"#BOOTCONFIG\n",12)) return 0;
    m=1;
    const unsigned end=CFG33-1;
    while (at<end) {
        while (at<end && (blank33(p[at]) || p[at]=='\n')) ++at;
        if (at==end) break;
        if (rows>=29 || !starts33(p+at,end-at,"androidboot.")) return m|F33(16);
        unsigned k = at += 12;
        while (at<end && name33(p[at])) {
            if (p[at]=='.' && (at==k || p[at-1]=='.')) return m|F33(16);
            ++at;
        }
        unsigned l = at-k;
        if (!l || l>=116 || p[at-1]=='.') return m|F33(16);
        for (unsigned i=0; i<rows; ++i) {
            unsigned z = l<sizes[i] ? l : sizes[i];
            if (memcmp(p+k,p+start[i],z)) continue;
            if (sizes[i]==l) return m|F33(17);
            unsigned longer = l==z ? start[i] : k;
            if (p[longer+z]=='.' && !(is33(p+k,z,"hardware") &&
                is33(p+longer,l==z ? sizes[i] : l,"hardware.sku"))) return m|F33(18);
        }
        start[rows]=k;
        sizes[rows++]=l;
        while (at<end && blank33(p[at])) ++at;
        if (at==end || p[at++]!='=') return m|F33(16);
        while (at<end && blank33(p[at])) ++at;
        unsigned v=at;
        while (at<end && (name33(p[at]) || p[at]==':' || p[at]=='/' || p[at]=='@')) ++at;
        unsigned n=at-v;
        while (at<end && blank33(p[at])) ++at;
        if (!n || (at<end && p[at++]!='\n')) return m|F33(16);
        for (unsigned i=0; i<sizeof(veto)/sizeof(*veto); ++i) {
            unsigned z = strlen(veto[i]);
            if (starts33(p+k,l,veto[i]) && (z==l || p[k+z]=='.')) m |= F33(19);
        }
        for (unsigned i=0; i<7; ++i) {
            unsigned z = strlen(must[i]);
            if (l>z && p[k+z]=='.' && starts33(p+k,l,must[i]) &&
                !(i==3 && is33(p+k,l,"hardware.sku"))) m |= F33(18);
            if (!is33(p+k,l,must[i])) continue;
            if ((!i && (n!=2 || p[v]!='_' || p[v+1]!=slot)) ||
                (i==1 && !is33(p+v,n,"0")) || (i==2 && !is33(p+v,n,"default")) ||
                (i==3 && !is33(p+v,n,"qcom"))) m |= F33(20);
            if (!i) *pos=v+1;
            if (i>=5 && controller33(p+v,n)) m |= F33(i+4);
            m |= F33(i+1);
        }
    }
    if (rows==29) m |= F33(8);
    return m;
}

static int disjoint33(word33 a, unsigned n, word33 b, unsigned m)
{
    return a && b && n && m && a<=~0ULL-n && b<=~0ULL-m && (a+n<=b || b+m<=a);
}
