// SPDX-License-Identifier: Apache-2.0
// XQ-FS72 .265. Uses Linux dm-ioctl v4 and the "linear" table syntax.
// References: include/uapi/linux/dm-ioctl.h, drivers/md/dm-ioctl.c,
// drivers/md/dm-linear.c and include/linux/kdev_t.h in the Linux tree.
#include "dm523.h"
#include <sys/ioctl.h>
#include <linux/dm-ioctl.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

namespace pdx {
namespace {
// Bytes from the previously checked .265 LP map. This second local check
// prevents a caller from substituting an arbitrary backing range.
struct Range {uint64_t base,bytes;};
constexpr Range allowed[]={
    {4139778048,1007894528},{5161091072,937889792},{4194304,4135026688},
    {6099566592,1650360320},{7750025216,93687808},{5148508160,12374016},
    {1048576,2371584}
};
struct Request {
    dm_ioctl h;
    dm_target_spec target;
    char text[128];
};
static_assert(offsetof(Request,target)==sizeof(dm_ioctl) && sizeof(dm_ioctl)%8==0);
static_assert(offsetof(Request,text)==sizeof(dm_ioctl)+sizeof(dm_target_spec));
static_assert(sizeof(dev_t)==8);
constexpr unsigned transient=DM_SUSPEND_FLAG|DM_INTERNAL_SUSPEND_FLAG|
                             DM_DEFERRED_REMOVE|DM_BUFFER_FULL_FLAG;
constexpr unsigned tables=DM_ACTIVE_PRESENT_FLAG|DM_INACTIVE_PRESENT_FLAG;
unsigned padded(size_t n) noexcept {return unsigned((n+7u)&~size_t(7));}

bool makeId(Mapping& m,unsigned index) noexcept{
    unsigned char seed[16]{};
    if(getrandom(seed,sizeof(seed),GRND_NONBLOCK)!=ssize_t(sizeof(seed)))return false;
    constexpr char hex[]="0123456789abcdef";
    char tag[33]{};
    for(unsigned i=0;i<sizeof(seed);++i){
        tag[2*i]=hex[seed[i]>>4];tag[2*i+1]=hex[seed[i]&15];
    }
    int a=snprintf(m.name,sizeof(m.name),"pdx523_%u_%s",index,tag);
    int b=snprintf(m.uuid,sizeof(m.uuid),"PDX523-%u-%s",index,tag);
    return a>0 && size_t(a)<sizeof(m.name) && b>0 && size_t(b)<sizeof(m.uuid);
}
// Only CREATE provides the name. Subsequent operations select by the same
// UUID alone. Linux rejects a mixed selector and returns the actual name,
// UUID and encoded device in state queries.
void init(Request& q,const Mapping& m,unsigned flags=0) noexcept{
    memset(&q,0,sizeof(q));
    q.h.version[0]=4;
    q.h.data_size=sizeof(q);
    q.h.data_start=sizeof(q.h);
    q.h.flags=flags;
    memcpy(q.h.uuid,m.uuid,sizeof(m.uuid));
}
bool identity(const dm_ioctl& h,const Mapping& m) noexcept{
    return h.version[0]==4 && h.data_size>=offsetof(dm_ioctl,data) &&
           h.data_size<=sizeof(Request) && m.dev && h.dev==m.dev &&
           !memcmp(h.uuid,m.uuid,strlen(m.uuid)+1) &&
           !memcmp(h.name,m.name,strlen(m.name)+1) &&
           !(h.flags&(DM_BUFFER_FULL_FLAG|DM_DEFERRED_REMOVE));
}
bool ready(const dm_ioctl& h,bool inactive) noexcept{
    return !(h.flags&transient) && h.target_count==1 && (h.flags&DM_READONLY_FLAG) &&
           (h.flags&tables)==(inactive?DM_INACTIVE_PRESENT_FLAG:DM_ACTIVE_PRESENT_FLAG);
}
// Require a single 0-based read-only target and its exact backing tuple.
// Both query types return the text form major:minor, a space, then sectors.
bool table(const Mapping& m,const char* backing,uint64_t sectors,bool inactive) noexcept{
    Request q{};
    init(q,m,DM_STATUS_TABLE_FLAG|(inactive?DM_QUERY_INACTIVE_TABLE_FLAG:0));
    if(ioctl(m.control,DM_TABLE_STATUS,&q)!=0 || !identity(q.h,m) ||
       !ready(q.h,inactive) || !(q.h.flags&DM_STATUS_TABLE_FLAG) ||
       bool(q.h.flags&DM_QUERY_INACTIVE_TABLE_FLAG)!=inactive)return false;
    const size_t bytes=strlen(backing)+1;
    const size_t total=offsetof(Request,text)+bytes;
    // Table status excludes final alignment in data_size on recent kernels.
    return q.h.data_start==sizeof(q.h) &&
           (q.h.data_size==total || q.h.data_size==padded(total)) &&
           !q.target.status && !q.target.sector_start && q.target.length==sectors &&
           q.target.next==padded(sizeof(q.target)+bytes) &&
           !memcmp(q.target.target_type,"linear",sizeof("linear")) &&
           bytes<=sizeof(q.text) && !memcmp(q.text,backing,bytes);
}
void finish(Mapping& m) noexcept{
    if(m.control>=0){close(m.control);m.control=-1;}
}
}

Mapping::~Mapping() noexcept{finish(*this);}

int mapStart(Mapping& m,unsigned i,dev_t backing,uint64_t offset,uint64_t length) noexcept {
    if(m.control!=-1 || m.created || m.dev || m.uuid[0])return 5;
    if(i>=7 || !major(backing) || backing>UINT32_MAX ||
       allowed[i].base!=offset || allowed[i].bytes!=length)return 9;
    char linear[96]{};
    const int n=snprintf(linear,sizeof(linear),"%u:%u %llu",unsigned(major(backing)),
                         unsigned(minor(backing)),static_cast<unsigned long long>(offset/512));
    if(n<=0 || size_t(n)>=sizeof(linear))return 9;
    // No physical or mapped block fd is opened here. All changes are to a
    // single, newly created kernel device via the expected misc controller.
    m.control=open("/dev/device-mapper",O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK|O_NOCTTY);
    struct stat st{};
    if(m.control<0 || fstat(m.control,&st) || !S_ISCHR(st.st_mode) ||
       st.st_rdev!=makedev(10,236))return 4;
    if(!makeId(m,i))return 5;
    Request q{};
    init(q,m,DM_READONLY_FLAG);
    memcpy(q.h.name,m.name,sizeof(m.name));
    if(ioctl(m.control,DM_DEV_CREATE,&q)!=0)return 5;  // No retries or reuse.
    m.created=true;
    // Linux huge_encode_dev uses the same low 32 bits as Android dev_t.
    if(!major(q.h.dev) || q.h.dev>UINT32_MAX || q.h.dev==backing)return 8;
    m.dev=q.h.dev;
    if(!identity(q.h,m) || q.h.target_count || (q.h.flags&(tables|transient)))return 8;
    init(q,m);
    if(ioctl(m.control,DM_DEV_STATUS,&q)!=0 || !identity(q.h,m) ||
       q.h.target_count || (q.h.flags&(tables|transient)))return 8;

    init(q,m,DM_READONLY_FLAG);
    q.h.target_count=1;
    q.target.length=length/512;
    q.target.next=padded(sizeof(q.target)+size_t(n)+1);
    q.h.data_size=q.h.data_start+q.target.next;
    memcpy(q.target.target_type,"linear",sizeof("linear"));
    memcpy(q.text,linear,size_t(n)+1);
    if(ioctl(m.control,DM_TABLE_LOAD,&q)!=0)return 6;
    if(!identity(q.h,m) || (q.h.flags&tables)!=DM_INACTIVE_PRESENT_FLAG ||
       (q.h.flags&transient))return 8;
    if(!table(m,linear,length/512,true))return 9;

    // DM_DEV_SUSPEND with DM_SUSPEND_FLAG absent is resume. Only the
    // previously verified inactive table can become the active mapping.
    init(q,m,DM_READONLY_FLAG);
    if(ioctl(m.control,DM_DEV_SUSPEND,&q)!=0)return 7;
    if(!identity(q.h,m) || !ready(q.h,false))return 8;
    init(q,m);
    if(ioctl(m.control,DM_DEV_STATUS,&q)!=0 || !identity(q.h,m) || !ready(q.h,false))return 8;
    if(!table(m,linear,length/512,false))return 9;
    return 0;
}
bool mapEnd(Mapping& m) noexcept{
    if(m.created && m.control>=0 && m.dev){
        Request q{};
        init(q,m);
        if(ioctl(m.control,DM_DEV_STATUS,&q)==0 && identity(q.h,m) && !q.h.open_count){
            init(q,m);
            if(ioctl(m.control,DM_DEV_REMOVE,&q)==0){
                m.created=false;
                m.dev=0;
            }
        }
    }
    finish(m);
    return !m.created;
}
}
