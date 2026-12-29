# SPDX-License-Identifier: MIT
"""Retain the RAM / 40 table, read, mount and teardown checks in the joint test."""
from pathlib import Path
from hashlib import sha256

def replace(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)

def get(name,digest):
    p=Path(name)
    if p.is_symlink() or sha256(p.read_bytes()).hexdigest()!=digest:
        raise ValueError(p)
    return p.read_text()

def emit(name,src):
    with Path(name).open("x") as f:
        f.write(src)
    print(name,sha256(src.encode()).hexdigest())

def derive():
    s=get("old/volumes.h","e35796b473dd898f41dbbbbed2ec6fc097f2ca791a6811674878aabf8afc41a2")
    s=s[:s.index("    template<class Guard> unsigned test(")]+'};\n#include "coexist.inc"\n} // namespace volumes\n'
    s=replace(s,"One local read-only linear table at a time.","Independent read-only targets.")
    s=s[:s.index("constexpr char map_name")]+s[s.index("constexpr char dm_node"):]
    s=replace(s,"which=0,sys_error=0;","which=0,sys_error=0,position=0,alias=0;")
    s=replace(s,"directory(unsigned index,dev_t id)", "directory(unsigned index,dev_t id,const char *mountpoint,bool count_names)")
    s=replace(s,"result.names+=total-2;", "if (count_names) result.names+=total-2;")
    s=replace(s,"struct Audit {","struct Audit {\n    string map_name,dst;\n    const char *mountpoint=nullptr;")
    s=replace(s,"strcpy(m->name,map_name);","if (map_name.size()<sizeof(m->name)) strcpy(m->name,map_name.c_str());")
    s=replace(s,"minor(target)!=0 ||","minor(target)>1048575 || map_name.empty() || map_name.size()>=sizeof(m->name) ||")
    s=replace(s,"strcmp(m->name,map_name)","strncmp(m->name,map_name.c_str(),sizeof(m->name))")
    s=replace(s,'string block="/sys/class/block/dm-0";','string dm="dm-"+std::to_string(minor(target));\n        string block="/sys/class/block/"+dm;')
    s=replace(s,'!items(base+"/holders","dm-0") || !exists_same(base+"/holders/dm-0",block)', '!exists_same(base+"/holders/"+dm,block)')
    for fn in ("mknod","open","mount","unlink"):
        s=replace(s,fn+"(dst",fn+"(dst.c_str()")
    s=replace(s,"!directory(index,target)","!directory(index,target,mountpoint,true)")
    emit("volumes.h",s)

if __name__=="__main__":
    derive()
