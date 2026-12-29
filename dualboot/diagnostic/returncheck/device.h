// SPDX-License-Identifier: MIT
// Read only the primary/backup GPT areas on LUN0 and LUN4. The remaining
// partition labels and the bsg endpoints are observed via sysfs only.
namespace returncheck {
struct File {
    int fd;
    bool read_at(void *p,size_t size,uint64_t pos) {
        return pread(fd,p,size,pos)==ssize_t(size);
    }
};
static string name(unsigned lun) {return "sd"+string(1,char('a'+lun));}
static string path(unsigned lun) {return "/sys/class/block/"+name(lun);}
static bool disk_ok(System &sys,unsigned lun) {
    string base=path(lun);
    return sys.same(base,string(test38::ctrl)+"/host0/target0:0:0/0:0:0:"+std::to_string(lun)+"/block/"+name(lun))
        && sys.same(base,"/sys/dev/block/8:"+std::to_string(lun*16))
        && sys.get(base+"/dev")=="8:"+std::to_string(lun*16)+"\n"
        && sys.get(base+"/queue/logical_block_size")=="4096\n"
        && only_field(sys.get(base+"/uevent"),"DEVTYPE","disk");
}
static bool inventory(System &sys,Facts &out) {
    for (unsigned i=0;i<6;i++) if (!disk_ok(sys,i)) return false;
    unsigned visible=0;
    if (!sys.each("/sys/class/block",[&](const string &n) {
        if (!n.starts_with("sd")) return true;
        if (n.size()<3 || n[2]<'a' || n[2]>'f') return false;
        if (n.size()>3) ++visible;
        return true;
    }) || visible!=122) return false;
    for (const auto &e:labels) {
        string partno=std::to_string(e.index);
        string node=name(e.lun)+partno;
        string base="/sys/class/block/"+node;
        auto ev=sys.get(base+"/uevent");
        string id=sys.get(base+"/dev");
        if (!sys.same(base,path(e.lun)+"/"+node) || id.empty() || id.back()!='\n' ||
            id.find_first_not_of("0123456789:\n")!=string::npos ||
            !sys.same(base,"/sys/dev/block/"+id.substr(0,id.size()-1)) ||
            !only_field(ev,"DEVTYPE","partition") || !only_field(ev,"DEVNAME",node) ||
            !only_field(ev,"PARTNAME",e.name) || !only_field(ev,"PARTN",partno) ||
            sys.get(base+"/partition")!=partno+"\n") return false;
        ++out.labels;
    }
    // This is observation only. Do not infer safe command filtering from presence.
    if (exists("/sys/class/bsg")) {
        out.bsg=1;
        if (!sys.each("/sys/class/bsg",[&](const string &n) {
            if (n.starts_with("ufs-bsg")) out.bsg|=2;
            if (n=="ufs-bsg0") out.bsg|=4;
            return true;
        })) return false;
    }
    return out.labels==122;
}
static bool query(System &sys,unsigned lun,Facts &out) {
    if ((lun!=0 && lun!=4) || !disk_ok(sys,lun) || !sys.clean() ||
        !volumes::items(path(lun)+"/holders")) return false;
    dev_t id=makedev(8,16*lun);
    if (mknod("/dev/gpt-check",S_IFBLK|0400,id)) return false;
    int fd=open("/dev/gpt-check",O_RDONLY|O_EXCL|O_DIRECT|O_NOFOLLOW|O_CLOEXEC);
    if (unlink("/dev/gpt-check") || fd<0) { if (fd>=0) close(fd); return false; }
    struct stat st{};
    uint64_t total=0;
    int size=0;
    bool ok=!fstat(fd,&st) && S_ISBLK(st.st_mode) && st.st_rdev==id &&
        (fcntl(fd,F_GETFL)&O_ACCMODE)==O_RDONLY && !ioctl(fd,BLKGETSIZE64,&total) &&
        !ioctl(fd,BLKSSZGET,&size) && size==4096 && disk_ok(sys,lun);
    File reader{fd};
    for (const auto &c:copies) if (c.lun==lun)
        ok=ok && c.length==total && compare_copy(reader,c,out);
    return !close(fd) && ok && sys.clean() && disk_ok(sys,lun);
}
static unsigned verify(System &sys,bool post) {
    Facts measured;
    Facts &out=post?measured:facts;
    if (!inventory(sys,out)) return post?585:581;
    if (!query(sys,0,out)) return post?586:582;
    if (!query(sys,4,out)) return post?587:583;
    if (out.flags!=3 || out.tables!=4 || (post && out.bsg!=facts.bsg)) return post?588:584;
    if (post) facts.flags|=4;
    return 0;
}
} // namespace returncheck
