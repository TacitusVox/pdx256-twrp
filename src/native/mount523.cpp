// SPDX-License-Identifier: Apache-2.0
// One closed RO transaction at a time, in the display worker's own mount
// namespace. No remount, journal replay, alternate paths or writable modes.
#include "mount523.h"
#include "dm523.h"
#include "twmanager.h"
#include "trace515.h"
#include <sched.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/mount.h>
#include <sys/vfs.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <dirent.h>
namespace pdx {
namespace {
constexpr char parent[]="/mnt", point[]="/mnt/pdx523";
constexpr int dirFlags=O_DIRECTORY|O_RDONLY|O_CLOEXEC|O_NOFOLLOW;
constexpr unsigned long locks=MS_RDONLY|MS_NODEV|MS_NOSUID|MS_NOEXEC;
constexpr long ramMagic=0x01021994,extMagic=0xef53;
unsigned group(int e) noexcept {
    switch(e){
        case 0:return 0;
        case EPERM:case EACCES:return 1;
        case ENOENT:case ENODEV:case ENXIO:return 2;
        case EOPNOTSUPP:case ENOSYS:case ENOTTY:return 3;
        case EINVAL:return 4;
        case EBUSY:case EEXIST:return 5;
        case EIO:return 6;
        case ETIMEDOUT:case EAGAIN:return 7;
        case EROFS:return 8;
        default:return 9;
    }
}
struct Err {
    unsigned stage=0,detail=0;
    bool fail(unsigned s,int e=0) noexcept { stage=s; detail=group(e); return false; }
};
struct File {
    int fd=-1;
    File()=default;
    File(const File&)=delete;
    void reset() noexcept { if(fd>=0)close(fd); fd=-1; }
    ~File(){reset();}
};
bool scratch(const char* where,struct stat& id) noexcept {
    struct statfs fs{};
    return !lstat(where,&id) && S_ISDIR(id.st_mode) && id.st_uid==0 &&
           !statfs(where,&fs) && fs.f_type==ramMagic;
}
struct Space {
    struct stat id{};
    bool created=false,confirmed=false;
    bool fresh(Err& err){
        struct stat p{};
        errno=0;
        if(!scratch(parent,p))return err.fail(12,errno);
        // Propagation change is local to this new namespace. Only /mnt.
        if(unshare(CLONE_NEWNS)||mount(nullptr,parent,nullptr,MS_PRIVATE,nullptr))
            return err.fail(3,errno);
        if(mkdir(point,0700))return err.fail(12,errno);
        created=true;
        errno=0;
        if(!scratch(point,id) || id.st_dev!=p.st_dev || (id.st_mode&0777)!=0700)
            return err.fail(12,errno);
        confirmed=true;
        return true;
    }
    bool bare() const {
        struct stat a{};
        return confirmed && scratch(point,a) && a.st_dev==id.st_dev && a.st_ino==id.st_ino &&
               (a.st_mode&0777)==0700;
    }
    bool drop() const {return !created || (bare()&&!rmdir(point));}
};
bool checkListing(int fd,const Listing& expected,uint64_t select,char* child,Err& err,unsigned stage) {
    // Iterate a duplicate. Neither entry names nor symlink paths are logged.
    int copy=fcntl(fd,F_DUPFD_CLOEXEC,3);
    if(copy<0)return err.fail(stage,errno);
    DIR* stream=fdopendir(copy);
    if(!stream){int e=errno;close(copy);return err.fail(stage,e);}
    Listing got{};
    bool matched=false,complete=false;
    int e=0;
    for(unsigned count=0;count<8195;count++){
        errno=0; auto* d=readdir(stream);
        if(!d){e=errno;complete=!e;break;}
        size_t n=strnlen(d->d_name,256);
        if(!n||n>=256||!d->d_ino||memchr(d->d_name,'/',n))break;
        if(!strcmp(d->d_name,".")||!strcmp(d->d_name,".."))continue;
        got.add(d->d_name,n,d->d_ino);
        if(select && select==d->d_ino){
            if(matched||!child||d->d_type!=DT_DIR)break;
            matched=true;
            memcpy(child,d->d_name,n+1);
        }
    }
    if(closedir(stream)||!complete)return err.fail(stage,e);
    if(!(got==expected) || (select&&!matched))return err.fail(18);
    return true;
}
struct Step {
    unsigned index;
    const Layout& map;
    dev_t backing;
    const DirectoryView& raw;
    const Space& space;
    Err& err;
    File block;
    Mapping dm;
    char node[64]{};
    bool live=false,attempted=false,checked=false,removed=false;
    Step(unsigned i,const Layout& l,dev_t b,const DirectoryView& d,const Space& s,Err& e)
        :index(i),map(l),backing(b),raw(d),space(s),err(e){}
    bool acquire(){
        errno=0;
        int status=mapStart(dm,index,backing,map.offset[index],map.bytes[index]);
        if(status)return err.fail(unsigned(status),errno);
        const int n=snprintf(node,sizeof(node),"/dev/block/dm-%u",unsigned(minor(dm.dev)));
        if(n<=0||size_t(n)>=sizeof(node))return err.fail(10);
        for(unsigned i=0;i<35;i++){
            block.fd=open(node,O_RDONLY|O_NOCTTY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW);
            if(block.fd>=0)break;
            if(errno!=ENOENT && errno!=ENXIO)return err.fail(10,errno);
            usleep(40000);
        }
        if(block.fd<0)return err.fail(10,ETIMEDOUT);
        struct stat b{},link{};
        int ro=0;
        uint64_t size=0;
        errno=0;
        if(fstat(block.fd,&b)||!S_ISBLK(b.st_mode)||b.st_rdev!=dm.dev||
           ioctl(block.fd,BLKROGET,&ro)||ro!=1||
           ioctl(block.fd,BLKGETSIZE64,&size)||size!=map.bytes[index]||
           lstat(node,&link)||!S_ISBLK(link.st_mode)||link.st_ino!=b.st_ino||
           link.st_rdev!=dm.dev||link.st_dev!=b.st_dev)return err.fail(11,errno);
        return true;
    }
    bool attach(unsigned i){
        if(i!=index||attempted||live)return err.fail(21);
        attempted=true;
        if(!mountWindow())return err.fail(23);
        if(!acquire())return false;
        if(!space.bare())return err.fail(12);
        if(!mountWindow())return err.fail(23);
        if(mount(node,point,"ext4",locks|MS_NOATIME,"noload"))
            return err.fail(errno==EPERM||errno==EACCES?13:14,errno);
        live=true;
        return true;
    }
    bool examine(unsigned i){
        if(!live||checked||i!=index)return err.fail(21);
        checked=true;
        struct stat st{};struct statfs fs{};
        File root,child;
        root.fd=open(point,dirFlags);
        if(root.fd<0)return err.fail(16,errno);
        errno=0;
        if(fstat(root.fd,&st)||!S_ISDIR(st.st_mode)||st.st_dev!=dm.dev||st.st_ino!=2||
           fstatfs(root.fd,&fs)||fs.f_type!=extMagic||(fs.f_flags&locks)!=locks)
            return err.fail(15,errno);
        char selected[256]{};
        if(!checkListing(root.fd,raw.rootProof,raw.childId,selected,err,16))return false;
        // The only lookup is one verified, slash-free directory entry under
        // the already-open root. Never use UI text or follow symlinks.
        child.fd=openat(root.fd,selected,dirFlags);
        if(child.fd<0)return err.fail(17,errno);
        errno=0;
        if(fstat(child.fd,&st)||!S_ISDIR(st.st_mode)||st.st_dev!=dm.dev||
           st.st_ino!=raw.childId)return err.fail(17,errno);
        return checkListing(child.fd,raw.childProof,0,nullptr,err,17);
    }
    bool detach(unsigned i){
        if(i!=index||!live||removed)return err.fail(21);
        removed=true;
        if(umount2(point,UMOUNT_NOFOLLOW))return err.fail(19,errno);
        live=false;
        if(!space.bare())return err.fail(19);
        return true;
    }
    bool run(){
        TwOps ops{this,
            [](void* p,unsigned i){return static_cast<Step*>(p)->attach(i);},
            [](void* p,unsigned i){return static_cast<Step*>(p)->examine(i);},
            [](void* p,unsigned i){return static_cast<Step*>(p)->detach(i);}};
        const auto result=twTrial(index,ops);
        if(!result.listed)err.fail(1);
        if(live&&!removed){err.fail(21);detach(index);}
        block.reset();
        if(live)return false; // never remove a still mounted mapping
        errno=0;
        if(!mapEnd(dm))return err.fail(20,errno);
        if(err.stage)return false;
        if(!result.dispatched||!result.mounted||!result.released||!attempted||!checked||!removed)
            return err.fail(21);
        return true;
    }
};
}
void mountSequence(Readout& out,dev_t backing,const Layout& map,CurrentMap current,void* ctx) noexcept {
    Err err{};
    out.passed=out.stopped=out.detail=out.code=0;
    if(!twCatalog())err.fail(1);
    else note("pm_list");
    if(!err.stage && (!backing||out.error||out.roots!=7||out.children!=7))err.fail(2);
    for(unsigned i=0;!err.stage&&i<7;i++){
        const auto& v=out.dirs[i];
        if(out.fs[i]!=2||v.level!=2||v.childId<=2||v.rootProof.count!=v.rootCount||
           v.childProof.count!=v.childCount||!v.rootCount||out.bytes[i]!=map.bytes[i])err.fail(2);
    }
    Space space{};
    bool live=false;
    for(unsigned i=0;!err.stage&&i<7;i++){
        if(!current||!current(ctx)){err.fail(22);break;}
        if(!mountWindow()){err.fail(23);break;}
        if(!i&&!space.fresh(err))break;
        Step step(i,map,backing,out.dirs[i],space,err);
        const bool ok=step.run();
        if(ok&&!current(ctx))err.fail(22);
        live=step.live;
        if(!ok&&!err.stage)err.fail(21);
        if(!err.stage)++out.passed;
    }
    errno=0;
    if(!live && !space.drop() && err.stage!=19 && err.stage!=20){
        if(out.passed==7)--out.passed;
        err.fail(24,errno);
    }
    out.stopped=err.stage;out.detail=err.detail;
    out.code=out.passed*1000+err.stage*10+err.detail;
    note(err.stage==19||err.stage==20||err.stage==24?"pm_cleanup":err.stage?"pm_stop":"pm_pass");
}
}
