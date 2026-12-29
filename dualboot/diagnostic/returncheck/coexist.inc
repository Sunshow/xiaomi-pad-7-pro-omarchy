// SPDX-License-Identifier: MIT
// Create eight read-only linear target devices with distinct names. Retain
// all mounts through the second pass. Never force a busy mapping to go away.
static constexpr unsigned order[]={3,5,2,0,6,7,4,1};
static constexpr const char *paths[]={"/tree","/tree/system_ext","/tree/product",
    "/tree/mnt/vendor/mi_ext","/tree/vendor","/tree/vendor_dlkm","/tree/system_dlkm","/tree/odm"};
struct Group {
    Audit unit[8];
    int ctl=-1;
    bool root=false,ram=false,bound=false;
    static bool directory_at(const char *where,dev_t expected) {
        struct stat st{};
        return !lstat(where,&st) && S_ISDIR(st.st_mode) && st.st_dev==expected;
    }
    bool holders(const string &base,unsigned count) {
        auto dir=base+"/holders";
        DIR *d=opendir(dir.c_str());
        if (!d) return false;
        unsigned seen=0;
        bool ok=true;
        while (ok) {
            errno=0;
            auto *entry=readdir(d);
            if (!entry) {ok=!errno;break;}
            string name=entry->d_name;
            if (name=="." || name=="..") continue;
            unsigned k=0;
            for (;k<count;++k) {
                const auto &u=unit[k];
                if (!u.created || name!="dm-"+std::to_string(minor(u.target))) continue;
                string sub="/sys/class/block/"+name;
                if ((seen&(1U<<k)) || !exists_same(dir+"/"+name,sub) ||
                    !exact(sub+"/dev",number(u.target)+"\n") || !exact(sub+"/dm/name",u.map_name+"\n") ||
                    !exact(sub+"/ro","1\n") || !items(sub+"/holders") ||
                    !items(sub+"/slaves",base.substr(base.rfind('/')+1)) ||
                    !exists_same(sub+"/slaves/"+base.substr(base.rfind('/')+1),base)) ok=false;
                seen|=1U<<k;
                break;
            }
            if (k==count) ok=false;
        }
        return !closedir(d) && ok && seen==(1U<<count)-1;
    }
    unsigned attach(dev_t parent,const string &base,unsigned i) {
        auto &u=unit[i];
        u.ctl=ctl;
        u.dst="/dev/readcheck"+std::to_string(i);
        u.map_name="muyu-readcheck"+std::to_string(i);
        u.mountpoint=paths[i];
        if (i && !directory_at(paths[i],i==3?memory:unit[0].target)) return 561;
        if (unsigned code=u.map(order[i],parent,base)) return code;
        if (!holders(base,i+1)) return 562;
        if (!i) {
            if (!directory_at("/tree/system",u.target) || !directory_at("/tree/mnt",u.target)) return 563;
            if (mount("tmpfs","/tree/mnt","tmpfs",MS_NODEV|MS_NOEXEC|MS_NOSUID,"size=1M,mode=0755")) return fail(564);
            ram=true;
            struct stat st{};
            if (lstat("/tree/mnt",&st) || st.st_dev==u.target || !S_ISDIR(st.st_mode) ||
                mkdir("/tree/mnt/vendor",0755) || mkdir(paths[3],0755)) return fail(565);
            memory=st.st_dev;
        }
        ++result.position;
        return 0;
    }
    dev_t memory=0;
    unsigned verify_all(dev_t parent,const string &base) {
        if (!directory_at("/tree/mi_ext",unit[0].target)) return 566;
        if (mount(paths[3],"/tree/mi_ext",nullptr,MS_BIND,nullptr)) return fail(567);
        bound=true;
        struct statvfs v{};
        if (!exists_same(paths[3],"/tree/mi_ext") || statvfs("/tree/mi_ext",&v) ||
            (v.f_flag&flags)!=flags || !directory_at("/tree/system",unit[0].target) || !holders(base,8))
            return 568;
        for (unsigned k=0;k<8;k++) {
            auto &u=unit[k];
            int ro=0;
            if (!directory_at(paths[k],u.target) || ioctl(u.fd,BLKROGET,&ro) || ro!=1 ||
                !u.table(plan[order[k]],number(parent)) || statvfs(paths[k],&v) || (v.f_flag&flags)!=flags ||
                !directory(order[k],u.target,paths[k],false)) return 569;
        }
        result.alias=1;
        return 0;
    }
    void unwind(const string &base) {
        if (bound && umount("/tree/mi_ext")) result.cleanup|=128;
        for (unsigned i=8;i--;) {
            if (!i && ram && umount("/tree/mnt")) result.cleanup|=128;
            auto &u=unit[i];
            bool active=u.created;
            u.release();
            if (active && !holders(base,i)) result.cleanup|=256;
        }
        if (ctl>=0 && close(ctl)) result.cleanup|=32;
        if (root && rmdir("/tree")) result.cleanup|=64;
    }
    template<class Guard> unsigned test(dev_t parent,const string &base,Guard &guard) {
        if (!exact("/sys/class/misc/device-mapper/dev","10:236\n") ||
            !exists_same("/sys/dev/char/10:236","/sys/class/misc/device-mapper") ||
            !items(base+"/holders") || mkdir("/tree",0700)) return fail(501);
        root=true;
        unsigned code=0;
        if (mknod(dm_node,S_IFCHR|0400,makedev(10,236))) code=fail(502);
        else {
            ctl=open(dm_node,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
            if (unlink(dm_node)) result.cleanup|=16;
            struct stat st{};
            if (ctl<0 || fstat(ctl,&st) || !S_ISCHR(st.st_mode) || st.st_rdev!=makedev(10,236) ||
                ioctl(ctl,DM_VERSION,unit[0].begin()) || result.cleanup) code=fail(503);
        }
        for(unsigned i=0;!code && i<8;++i) {
            result.which=i+1;
            if (!guard(i) || !holders(base,i) || !exact(base+"/dev",number(parent)+"\n")) {code=504;break;}
            code=attach(parent,base,i);
        }
        if (!code) code=verify_all(parent,base);
        if (!code && !guard(8)) code=570;
        unwind(base);
        if (!code && (result.cleanup || result.lp!=98 || result.maps!=8 || result.rows!=15 || result.edges!=30 ||
            result.cross!=7 || result.ro!=8 || result.mounts!=8 || result.names!=103 ||
            result.unmounted!=8 || result.removed!=8 || result.position!=8 || result.alias!=1)) code=552;
        return code;
    }
};
