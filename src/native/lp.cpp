// SPDX-License-Identifier: Apache-2.0
// R5.21, Sony XQ-FS72 .265 factory geometry only. Narrow validator for LP
// 10.2, based on the record layout in Android system/core/fs_mgr/liblp/
// include/liblp/metadata_format.h. All multibyte fields are little endian.
#include "lp.h"
#include <string.h>
#include "lp_sha.inc"  // Unmodified 0BSD source, see NOTICE.sha256.

namespace pdx {
namespace {
using Byte = unsigned char;
constexpr size_t block = 4096, slotBytes = 65536, headerBytes = 256;
constexpr size_t prefixBytes = 3*block + 6*slotBytes;
constexpr uint64_t deviceBytes = 19327352832ULL;
static_assert(prefixBytes==405504);
constexpr Byte expectedPrefix[32] = {
    0xf9,0x20,0x39,0x91,0x85,0x9c,0xa8,0x04,0x5e,0x66,0x2e,0x65,0xaa,0xb5,0x40,0x58,
    0xde,0xd1,0x5b,0x27,0x56,0xa7,0x65,0x0a,0x68,0x62,0xb3,0x63,0x03,0xd2,0x5c,0x5e
};
constexpr char partitionNames[14][36] = {
    "system_a", "system_ext_a", "product_a", "vendor_a", "vendor_dlkm_a", "system_dlkm_a", "odm_a",
    "system_b", "system_ext_b", "product_b", "vendor_b", "vendor_dlkm_b", "system_dlkm_b", "odm_b"
};
constexpr char groupNames[3][36] = {"default","somc_dynamic_partitions_a","somc_dynamic_partitions_b"};
constexpr char deviceName[36] = "super";

uint32_t read32(const Byte* p) noexcept {
    return uint32_t(p[0]) | (uint32_t(p[1])<<8) | (uint32_t(p[2])<<16) | (uint32_t(p[3])<<24);
}
uint64_t read64(const Byte* p) noexcept { return read32(p) | (uint64_t(read32(p+4))<<32); }

bool matches(const Byte* data, size_t n, const Byte* expected) noexcept {
    Byte digest[32];
    digest256(data,n,digest);
    return memcmp(digest,expected,sizeof(digest))==0;
}

template<size_t N, size_t HashAt>
bool checkedHeader(const Byte* p) noexcept {
    static_assert(HashAt+32<=N);
    Byte copy[N];
    memcpy(copy,p,N);
    memset(copy+HashAt,0,32);
    return matches(copy,N,p+HashAt);
}

// Returns N for any unknown or non-NUL-padded name.
template<size_t N>
unsigned identify(const Byte* p, const char (&items)[N][36]) noexcept {
    for(unsigned n=0;n<N;++n) if(!memcmp(p,items[n],36))return n;
    return N;
}

bool checkCopies(const Byte* data) noexcept {
    const Byte* first=data+3*block;
    for(unsigned i=0;i<6;++i){
        const auto* h=first+i*slotBytes;
        if(read32(h)!=0x414c5030 || read32(h+4)!=0x0002000a || read32(h+8)!=headerBytes ||
           !checkedHeader<headerBytes,12>(h) || read32(h+128)!=1)return false;
        for(unsigned j=132;j<headerBytes;++j)if(h[j])return false;
        size_t len=read32(h+44);
        if(!len || len>slotBytes-headerBytes || !matches(h+headerBytes,len,h+48))return false;
        if(i && memcmp(h,first,slotBytes))return false;
    }
    return true;
}

struct Table { const Byte* data; uint32_t count; };
bool descriptors(const Byte* h, Table (&t)[4]) noexcept {
    const size_t bytes=read32(h+44);
    constexpr unsigned stride[4]={52,24,48,64};
    size_t cursor=0;
    for(unsigned i=0;i<4;++i){
        const auto* d=h+80+i*12;
        const uint32_t count=read32(d+4);
        if(read32(d)!=cursor || read32(d+8)!=stride[i] || count>(bytes-cursor)/stride[i])return false;
        t[i]={h+headerBytes+cursor,count};
        cursor+=count*stride[i];
    }
    return cursor==bytes && t[0].count==14 && t[1].count==7 &&
           t[2].count==3 && t[3].count==1;
}

struct Device {
    uint64_t first, limit;
    uint32_t alignment;
    unsigned group[3];
};
bool validateDevice(const Byte* dev, const Byte* groups, Device& out) noexcept {
    const uint64_t firstSector=read64(dev);
    const uint32_t align=read32(dev+8);
    if(firstSector>=deviceBytes/512 || !align || align%block || read32(dev+12)!=0 ||
       read64(dev+16)!=deviceBytes || memcmp(dev+24,deviceName,36) || read32(dev+60)!=0)return false;
    out.first=firstSector*512;
    out.alignment=align;
    if(out.first<prefixBytes || out.first%align)return false;
    unsigned seen=0;
    uint64_t limits[3]={};
    for(unsigned i=0;i<3;++i){
        auto* g=groups+i*48;
        const unsigned id=identify(g,groupNames);
        if(id>=3 || (seen&(1u<<id)) || read32(g+36)!=0)return false;
        seen|=1u<<id;
        out.group[i]=id;
        limits[id]=read64(g+40);
        if(limits[id]%block || limits[id]>deviceBytes-out.first)return false;
    }
    out.limit=limits[1];
    return seen==7 && !limits[0] && out.limit && out.limit==limits[2];
}

bool validSpans(const Table& ext, const Device& dev) noexcept {
    // Check in sectors before converting. The descriptor count is bounded
    // by a single metadata slot. Comparing pairs avoids heap allocation.
    for(unsigned i=0;i<ext.count;++i){
        const Byte* e=ext.data+24*i;
        const uint64_t n=read64(e), s=read64(e+12);
        if(read32(e+8)!=0 || read32(e+20)!=0 || n==0 || n%8 || s>=deviceBytes/512 ||
           s<dev.first/512 || n>deviceBytes/512-s || (s*512)%dev.alignment)return false;
        for(unsigned j=0;j<i;++j){
            auto* prev=ext.data+24*j;
            const uint64_t start=read64(prev+12);
            if(start<s+n && s<start+read64(prev))return false;
        }
    }
    return true;
}

int decode(const Byte* data, Layout& out) noexcept {
    for(unsigned i=1;i<=2;++i){
        const auto* g=data+i*block;
        if(read32(g)!=0x616c4467 || read32(g+4)!=52 || read32(g+40)!=slotBytes ||
           read32(g+44)!=3 || read32(g+48)!=block || !checkedHeader<52,8>(g))return 3;
    }
    if(memcmp(data+block,data+block*2,block))return 3;
    if(!checkCopies(data))return 4;
    Table t[4]{};
    Device dev{};
    if(!descriptors(data+3*block,t) || !validateDevice(t[3].data,t[2].data,dev))return 5;
    const auto& ext=t[1];
    if(!validSpans(ext,dev))return 7;
    unsigned assigned=0, seen=0;
    uint64_t used=0;
    Layout result{};
    for(unsigned i=0;i<14;++i){
        auto* p=t[0].data+i*52;
        const unsigned id=identify(p,partitionNames);
        const unsigned group=read32(p+48);
        if(id>=14 || seen&(1u<<id) || read32(p+36)!=1 || group>=3 ||
           dev.group[group]!=(id<7 ? 1u : 2u))return 6;
        seen|=1u<<id;
        const unsigned start=read32(p+40),count=read32(p+44);
        if(start>ext.count || count>ext.count-start)return 7;
        if(id>=7){
            if(count)return 6;
            continue;
        }
        if(count!=1)return 6;
        if(assigned&(1u<<start))return 7;
        assigned|=1u<<start;
        const Byte* e=ext.data+24*start;
        const uint64_t length=read64(e)*512;
        if(length>dev.limit-used)return 7;
        if(length!=referenceSize[id])return 6;
        used+=length;
        result.offset[id]=read64(e+12)*512;
        result.bytes[id]=length;
    }
    if(assigned!=0x7f)return 7;
    if(seen!=0x3fff)return 6;
    out=result;
    return 0;
}
} // namespace

void digest256(const unsigned char* data, size_t size, unsigned char out[32]) noexcept {
    if(!out)return;
    if(!data && size){ memset(out,0,32); return; }
    static const Byte empty=0;
    calc_sha_256(out,data ? data : &empty,size);
}

int parseLayout(const unsigned char* data, size_t size, Layout& out) noexcept {
    out={};
    if(!data || size!=prefixBytes)return 1;
    if(!matches(data,size,expectedPrefix))return 2;
    return decode(data,out);
}
} // namespace pdx
