// SPDX-License-Identifier: MIT
// Read only the pre-defined sparse QEMU disk on stdin. No tablet I/O.
// The key and minimum indexes are for this virtual test, not chip state.
#include <libavb/libavb.h>
#include <openssl/sha.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define SECTOR 4096ULL
#define CHECK(expr) do { if (!(expr)) { fprintf(stderr,"check at %d\n",__LINE__); exit(2); } } while (0)
static const struct { const char *name; unsigned first, end; } parts[] = {
    {"boot_a",256,24832}, {"dtbo_a",24832,30976}, {"init_boot_a",30976,33024},
    {"recovery_a",33024,58624}, {"vbmeta_a",58624,58880},
    {"vbmeta_system_a",58880,59136}, {"vendor_boot_a",59136,83712},
};
static const uint64_t minimum[] = {0, 1, 1743465600, 1743465600};
static bool newer, other_key;
static unsigned indexes;
static bool matches(const void *p, size_t n, const char *pin) {
    unsigned char hash[32];
    char hex[65];
    CHECK(SHA256(p,n,hash));
    for (int i=0;i<32;++i) snprintf(hex+2*i,3,"%02x",hash[i]);
    return strcmp(hex,pin)==0;
}
static int find(const char *name) {
    for (unsigned i=0;i<sizeof(parts)/sizeof(parts[0]);++i)
        if (!strcmp(name,parts[i].name)) return (int)i;
    return -1;
}
static AvbIOResult capacity(AvbOps *ops,const char *part,uint64_t *size) {
    (void)ops;
    int i=find(part);
    if(i<0) return AVB_IO_RESULT_ERROR_NO_SUCH_PARTITION;
    *size=(parts[i].end-parts[i].first)*SECTOR;
    return AVB_IO_RESULT_OK;
}
static AvbIOResult fetch(AvbOps *ops,const char *part,int64_t pos,size_t n,void *buf,size_t *got) {
    uint64_t size=0;
    *got=0;
    AvbIOResult r=capacity(ops,part,&size);
    if (r!=AVB_IO_RESULT_OK) return r;
    if(pos<0) pos+=(int64_t)size;
    if(pos<0 || (uint64_t)pos>size) return AVB_IO_RESULT_ERROR_RANGE_OUTSIDE_PARTITION;
    if(n>size-pos) n=size-pos;
    if(pread(STDIN_FILENO,buf,n,parts[find(part)].first*SECTOR+pos)!=(ssize_t)n)
        return AVB_IO_RESULT_ERROR_IO;
    *got=n;
    return AVB_IO_RESULT_OK;
}
static AvbIOResult root(AvbOps *ops,const uint8_t *k,size_t n,const uint8_t *md,size_t mdlen,bool *trusted) {
    (void)ops; (void)md;
    *trusted=!other_key && mdlen==0 && n==520 && matches(k,n,
        "bb9cd3d38a9e74efed387ef068eeb8f6d2c23f5221fe0d53bdc697e44dcedf62");
    return AVB_IO_RESULT_OK;
}
static AvbIOResult floor_index(AvbOps *ops,size_t slot,uint64_t *floor) {
    (void)ops;
    if(slot>=4) return AVB_IO_RESULT_ERROR_IO;
    *floor=minimum[slot]+(newer && slot==3);
    indexes |= 1U<<slot;
    return AVB_IO_RESULT_OK;
}
static AvbIOResult unlocked(AvbOps *ops,bool *value) {
    (void)ops;
    *value=true; // This guest has no locked bootloader.
    return AVB_IO_RESULT_OK;
}
static AvbIOResult virtual_guid(AvbOps *ops,const char *name,char *out,size_t n) {
    (void)ops;
    // volumes.table() sets each GUID to the one-based entry number repeated.
    if(strcmp(name,"vbmeta_a") || n<37) return AVB_IO_RESULT_ERROR_IO;
    memcpy(out,"05050505-0505-0505-0505-050505050505",37);
    return AVB_IO_RESULT_OK;
}

int main(int argc,char **argv) {
    struct stat st;
    unsigned char hdr[6*4096];
    CHECK(argc==2 && access("/.dockerenv",F_OK)==0);
    CHECK(fstat(0,&st)==0 && S_ISREG(st.st_mode) && st.st_size==2854656LL*4096);
    CHECK((fcntl(0,F_GETFL)&O_ACCMODE)==O_RDONLY && fstat(1,&st)==0 && S_ISFIFO(st.st_mode));
    CHECK(pread(0,hdr,sizeof(hdr),0)==sizeof(hdr));
#ifdef VIRTUAL_SOC_BUS
    CHECK(matches(hdr,sizeof(hdr),"3e51cf2be0db6a3a290a35703178b21eef85f633fde7cf99e2f48b120efe8e34"));
#else
    CHECK(matches(hdr,sizeof(hdr),"4b38f1dc7a5ab5be52eab9f1b57f339f911e01207961c43f4c68163fefe75c88"));
#endif
    newer=!strcmp(argv[1],"future");
    other_key=!strcmp(argv[1],"untrusted");
    CHECK(newer || other_key || !strcmp(argv[1],"stock"));
    AvbOps ops={.read_from_partition=fetch,.validate_vbmeta_public_key=root,
                .read_rollback_index=floor_index,.read_is_device_unlocked=unlocked,
                .get_unique_guid_for_partition=virtual_guid,.get_size_of_partition=capacity};
    const char *want[]={"boot","recovery","init_boot","vendor_boot","dtbo",NULL};
    AvbSlotVerifyData *data=NULL;
    AvbSlotVerifyResult rc=avb_slot_verify(&ops,want,"_a",AVB_SLOT_VERIFY_FLAGS_NONE,
                             AVB_HASHTREE_ERROR_MODE_RESTART,&data);
    fprintf(stderr,"AVB %s\n",avb_slot_verify_result_to_string(rc));
    if(rc!=AVB_SLOT_VERIFY_RESULT_OK) {
        if(data) avb_slot_verify_data_free(data);
        return 1;
    }
    CHECK(data && !newer && !other_key && !strcmp(data->ab_suffix,"_a"));
    CHECK(data->num_vbmeta_images==4 && data->num_loaded_partitions==5 && indexes==15);
    CHECK(data->resolved_hashtree_error_mode==AVB_HASHTREE_ERROR_MODE_RESTART);
    const char *chain[]={"vbmeta","boot","recovery","vbmeta_system"};
    size_t total=0;
    for(unsigned i=0;i<4;i++) {
        AvbVBMetaData *m=&data->vbmeta_images[i];
        AvbVBMetaImageHeader h;
        CHECK(m->verify_result==AVB_VBMETA_VERIFY_RESULT_OK && !strcmp(chain[i],m->partition_name));
        avb_vbmeta_image_header_to_host_byte_order((const AvbVBMetaImageHeader*)m->vbmeta_data,&h);
        CHECK(h.flags==0 && data->rollback_indexes[i]==minimum[i]);
        total+=m->vbmeta_size;
    }
    CHECK(total==12928);
    for(unsigned i=0;i<5;i++) {
        int seen=0;
        for(unsigned j=0;j<5;j++) {
            AvbPartitionData *p=&data->loaded_partitions[j];
            CHECK(p->verify_result==AVB_SLOT_VERIFY_RESULT_OK && p->data_size>0);
            if(!strcmp(p->partition_name,want[i])) seen++;
        }
        CHECK(seen==1);
    }
    CHECK(data->cmdline && strlen(data->cmdline)<1024);
    fprintf(stderr,"verified metadata=4 payloads=5 floors=4 bytes=%zu\n",total);
    // Pipe to the isolated QEMU launcher, never a file or real boot target.
    CHECK(puts(data->cmdline)>=0);
    avb_slot_verify_data_free(data);
    return 0;
}
