// SPDX-License-Identifier: MIT
// An independent read-only dm-verity layer. Input comes only from the pinned,
// signed system image descriptors. No FEC repair, boot policy or persistent I/O.
struct Descriptor { const char *label; U blocks,tree; const char *root,*salt; };
#include "descriptors.inc"
static_assert(sizeof(descriptors)/sizeof(*descriptors)==8);
struct Progress43 { unsigned ready=0,reads=0,checked=0,removed=0,step=0; };
inline Progress43 audit43;

struct Verity {
    dev_t id=0;
    string name,node,body,base;
    int ctl=-1,fd=-1;
    U blocks=0;
    bool created=false,node_ok=false;
    alignas(8) unsigned char buffer[2048];

    dm_ioctl *begin(unsigned flags=0) {
        memset(buffer,0,sizeof(buffer));
        auto *m=reinterpret_cast<dm_ioctl *>(buffer);
        m->version[0]=4;
        m->data_size=sizeof(buffer);
        m->data_start=sizeof(*m);
        m->flags=flags;
        if (name.size()<sizeof(m->name)) strcpy(m->name,name.c_str());
        return m;
    }
    bool status(bool table) {
        auto *m=begin(table?DM_STATUS_TABLE_FLAG:0);
        const unsigned required=DM_ACTIVE_PRESENT_FLAG|DM_READONLY_FLAG;
        if (ioctl(ctl,DM_TABLE_STATUS,m) || m->dev!=id || m->target_count!=1 ||
            (m->flags&required)!=required ||
            (m->flags&(DM_SUSPEND_FLAG|DM_BUFFER_FULL_FLAG|DM_INACTIVE_PRESENT_FLAG)) ||
            m->data_start<sizeof(*m) || m->data_start%8 || m->data_size>sizeof(buffer) ||
            m->data_start>=m->data_size || m->data_size-m->data_start<=sizeof(dm_target_spec))
            return false;
        auto *t=reinterpret_cast<dm_target_spec *>(buffer+m->data_start);
        auto *s=reinterpret_cast<char *>(t+1);
        size_t len=m->data_size-m->data_start-sizeof(*t);
        if (t->sector_start || t->length!=blocks*8 || t->status || memcmp(t->target_type,"verity",7)
            || !memchr(s,0,len)) return false;
        if (!table) return !strcmp(s,"V");
        return s==body || s==body+" 0";
    }
    bool link() const {
        if (!created || !id) return false;
        string child="dm-"+std::to_string(minor(id));
        string dest="/sys/class/block/"+child;
        string source=base.substr(base.rfind('/')+1);
        return exact(dest+"/dm/name",name+"\n") && exact(dest+"/ro","1\n") &&
               exact(dest+"/dev",number(id)+"\n") && exact(dest+"/size",std::to_string(blocks*8)+"\n") &&
               exists_same(dest,"/sys/dev/block/"+number(id)) && items(dest+"/holders") &&
               items(dest+"/slaves",source) && exists_same(dest+"/slaves/"+source,base) &&
               items(base+"/holders",child) && exists_same(base+"/holders/"+child,dest);
    }
    unsigned attach(int control,unsigned index,dev_t dev,int source,U sectors) {
        if (index>=8 || created || control<0 || source<0 || !dev) return 701;
        const auto &d=descriptors[index];
        blocks=d.blocks;
        base="/sys/class/block/dm-"+std::to_string(minor(dev));
        auto hex=[](const char *s) {return strlen(s)==64 && strspn(s,"0123456789abcdef")==64;};
        if (strcmp(d.label,plan[index].name) || blocks<2 || blocks>sectors/8 ||
            !d.tree || d.tree>sectors/8-blocks || !hex(d.root) || !hex(d.salt) ||
            !exact(base+"/ro","1\n") || !exact(base+"/dev",number(dev)+"\n") ||
            !items(base+"/holders")) return 702;
        string n=std::to_string(blocks);
        body="1 "+number(dev)+" "+number(dev)+" 4096 4096 "+n+" "+n+" sha256 "+d.root+" "+d.salt;
        name="muyu-verify-"+std::to_string(index);
        node="/dev/sealed"+std::to_string(index);
        ctl=control;
        auto *m=begin(DM_READONLY_FLAG);
        if (ioctl(ctl,DM_DEV_CREATE,m)) return fail(703);
        id=m->dev;
        created=true;
        if (id==dev || major(id)!=major(dev) || minor(id)>1048575 ||
            strncmp(m->name,name.c_str(),sizeof(m->name))) return 704;
        m=begin(DM_READONLY_FLAG);
        m->target_count=1;
        auto *t=reinterpret_cast<dm_target_spec *>(buffer+m->data_start);
        size_t bytes=(sizeof(*t)+body.size()+8)&~size_t(7);
        if (m->data_start+bytes>sizeof(buffer)) return 705;
        t->next=bytes;
        t->length=blocks*8;
        strcpy(t->target_type,"verity");
        memcpy(t+1,body.c_str(),body.size()+1);
        if (ioctl(ctl,DM_TABLE_LOAD,m)) return fail(706);
        if (ioctl(ctl,DM_DEV_SUSPEND,begin(DM_READONLY_FLAG))) return fail(707);
        if (!status(true)) return 708;
        if (!status(false)) return 709;
        if (!link()) return 710;
        if (mknod(node.c_str(),S_IFBLK|0400,id)) return fail(711);
        node_ok=true;
        fd=open(node.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECT);
        if (fd<0) return fail(712);
        struct stat st{};
        int ro=0,bs=0;
        U bytes_out=0;
        if (fstat(fd,&st) || !S_ISBLK(st.st_mode) || st.st_rdev!=id ||
            ioctl(fd,BLKROGET,&ro) || ro!=1 || ioctl(fd,BLKGETSIZE64,&bytes_out) ||
            bytes_out!=blocks*4096 || ioctl(fd,BLKSSZGET,&bs) || bs!=4096) return fail(713);
        ++audit43.ready;
        alignas(4096) unsigned char a[4096], b[4096];
        auto compare=[&](U at) -> unsigned {
            if (at>=blocks || pread(source,a,4096,at*4096)!=4096) return fail(714);
            if (pread(fd,b,4096,at*4096)!=4096) return fail(715);
            if (memcmp(a,b,sizeof(a))) return 716;
            ++audit43.reads;
            return 0;
        };
        for (U pos:{0ULL,blocks/2,blocks-1})
            if (auto error=compare(pos)) return error;
        for (unsigned i=1;i<plan[index].count;++i) {
            U pos=plan[index].rows[i].logical/8;
            if (pos>=blocks) continue;
            if (auto error=compare(pos-1)) return error;
            if (auto error=compare(pos)) return error;
        }
        return status(false) && status(true) && link()?0:717;
    }
    bool release() {
        bool clean=true;
        if (fd>=0) { if (close(fd)) clean=false; fd=-1; }
        if (node_ok) {
            if (unlink(node.c_str())) clean=false;
            else node_ok=false;
        }
        if (created) {
            if (ioctl(ctl,DM_DEV_REMOVE,begin())) clean=false;
            else { ++audit43.removed; created=false; }
        }
        return clean;
    }
};
