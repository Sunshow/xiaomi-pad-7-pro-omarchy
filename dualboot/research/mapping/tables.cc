// SPDX-License-Identifier: MIT
// In-memory storage model. No block-device headers, dispatch or system calls.
#include <cassert>
#include <cstdint>
#include <iostream>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>
#define LERROR std::cerr
#define LINFO std::cerr
#define LOG(level) std::cerr
struct LpMetadataBlockDevice {};
struct Extent {
    uint64_t num_sectors, target_data;
    unsigned target_type = LP_TARGET_TYPE_LINEAR, target_source = 0;
};
struct Part {
    std::string name;
    unsigned attributes, first_extent_index, num_extents;
};
struct LpMetadata {
    std::vector<LpMetadataBlockDevice> block_devices = {{}};
    std::vector<Extent> extents;
    std::vector<Part> partitions;
};
struct CreateLogicalPartitionParams {
    std::string block_device;
    const LpMetadata* metadata;
    const Part* partition = nullptr;
    bool force_writable = false;
};
struct DmTarget {
    uint64_t start, count, offset;
    std::string type;
    virtual ~DmTarget() = default;
};
struct DmTargetLinear : DmTarget {
    DmTargetLinear(uint64_t s, uint64_t n, const std::string &device, uint64_t off) {
        assert(device=="super"); start=s; count=n; offset=off; type="linear";
    }
};
struct DmTargetZero : DmTarget {
    DmTargetZero(uint64_t s, uint64_t n) { start=s; count=n; offset=0; type="zero"; }
};
struct DmTable {
    std::vector<std::unique_ptr<DmTarget>> rows;
    bool ro=false;
    void set_readonly(bool r) { ro=r; }
    bool AddTarget(std::unique_ptr<DmTarget> target) {
        rows.emplace_back(std::move(target));
        return true;
    }
};
static std::string suffix;
static std::map<std::string,DmTable> output;
static LpMetadata slots[2];
std::string fs_mgr_get_slot_suffix() { return suffix; }
std::string GetPartitionName(const Part &p) { return p.name; }
std::unique_ptr<LpMetadata> ReadMetadata(const char* name, uint32_t slot) {
    assert(std::string(name)=="super" && slot<2);
    std::cout<<"META "<<slot<<"\n";
    return std::make_unique<LpMetadata>(slots[slot]);
}
bool GetPhysicalPartitionDevicePath(const CreateLogicalPartitionParams&,
                                   const LpMetadataBlockDevice&, const std::string& device,
                                   std::string* result) {
    assert(device=="super"); *result=device; return true;
}
bool CreateLogicalPartition(const CreateLogicalPartitionParams&, std::string*);
// AOSP_TABLES
bool CreateLogicalPartition(const CreateLogicalPartitionParams& params, std::string*) {
    auto [it, inserted] = output.try_emplace(params.partition->name);
    return inserted && CreateDmTableInternal(params, &it->second);
}
int main() {
    for (auto& image : slots) {
        unsigned parts;
        assert(std::cin>>parts && parts<=32);
        for (unsigned i=0; i<parts; ++i) {
            Part p;
            assert(std::cin>>p.name>>p.attributes>>p.num_extents && p.num_extents<=32);
            p.first_extent_index=image.extents.size();
            for (unsigned j=0; j<p.num_extents; ++j) {
                Extent e;
                assert(std::cin>>e.target_data>>e.num_sectors && e.num_sectors);
                image.extents.push_back(e);
            }
            image.partitions.push_back(p);
        }
    }
    while (std::cin>>suffix) {
        assert(suffix=="_a" || suffix=="_b");
        output.clear();
        auto meta=ReadCurrentMetadata("super");
        assert(meta && CreateLogicalPartitions(*meta,"super"));
        for (const auto& [name,t]:output) {
            std::cout<<"TABLE "<<name<<" "<<t.ro;
            for(const auto& r:t.rows) {
                assert(r->type=="linear");
                std::cout<<" "<<r->start<<" "<<r->count<<" "<<r->offset;
            }
            std::cout<<"\n";
        }
        std::cout<<"END\n";
    }
}
