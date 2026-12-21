// SPDX-License-Identifier: Apache-2.0
// Sony XQ-FS72 .265 built-in display touch only. No grabs, control commands,
// injection, key queries, raw logs, persistent data, or USB input.
#include "touch.h"
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

namespace pdx {
namespace {
constexpr int kWidth=1080, kHeight=2340, kMaxID=65535;
constexpr char kFinger[]="lxs_ts_finger";

int openEvent(unsigned index) noexcept {
    // Linux evdev's reserved range uses minor 64..95 for event0..31.
    char path[48];
    const int n=snprintf(path,sizeof(path),"/dev/input/event%u",index);
    if (n<1 || size_t(n)>=sizeof(path)) return -1;
    struct stat st{};
    if (lstat(path,&st) || !S_ISCHR(st.st_mode) || major(st.st_rdev)!=13 ||
            minor(st.st_rdev)!=64u+index) return -1;
    const int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return -1;
    struct stat now{};
    if (fstat(fd,&now) || !S_ISCHR(now.st_mode) || st.st_dev!=now.st_dev ||
            st.st_ino!=now.st_ino || st.st_rdev!=now.st_rdev) {
        close(fd);
        return -1;
    }
    return fd;
}

bool axis(int fd,unsigned code,int max) noexcept {
    input_absinfo a{};
    return ioctl(fd,EVIOCGABS(code),&a)==0 && a.minimum==0 && a.maximum==max;
}

bool matches(int fd) noexcept {
    // Discovery only asks the driver about identity and capabilities. No read()
    // calls on unrelated devices, including power buttons and external input.
    input_id id{};
    char name[64]{};
    uint64_t prop=0, abs=0;
    constexpr uint64_t required=(1ULL<<ABS_MT_SLOT)|(1ULL<<ABS_MT_TRACKING_ID)|
                               (1ULL<<ABS_MT_POSITION_X)|(1ULL<<ABS_MT_POSITION_Y);
    return ioctl(fd,EVIOCGID,&id)==0 && id.bustype==BUS_I2C &&
           ioctl(fd,EVIOCGNAME(sizeof(name)),name)>0 && !memcmp(name,kFinger,sizeof(kFinger)) &&
           ioctl(fd,EVIOCGPROP(sizeof(prop)),&prop)>0 && (prop&(1ULL<<INPUT_PROP_DIRECT)) &&
           !(prop&(1ULL<<INPUT_PROP_POINTER)) &&
           ioctl(fd,EVIOCGBIT(EV_ABS,sizeof(abs)),&abs)>0 && (abs&required)==required &&
           axis(fd,ABS_MT_SLOT,9) && axis(fd,ABS_MT_TRACKING_ID,kMaxID) &&
           axis(fd,ABS_MT_POSITION_X,kWidth) && axis(fd,ABS_MT_POSITION_Y,kHeight);
}

// A single-event read leaves later reports in the kernel queue when returning
// a tap. Short reads, device loss and other unexpected failures disconnect.
int next(int fd,input_event& e) noexcept {
    const ssize_t n=read(fd,&e,sizeof(e));
    if (n==ssize_t(sizeof(e))) return 1;
    if (n<0 && (errno==EAGAIN || errno==EWOULDBLOCK)) return 0;
    if (n<0 && errno==EINTR) return 2;
    return -1;
}

bool validID(int id) noexcept { return id>=-1 && id<=kMaxID; }
} // namespace

Touch::~Touch() noexcept { disconnect(); }

int Touch::disconnect() noexcept {
    if (fd_>=0) close(fd_);
    fd_=-1;
    current_=0;
    blocked_=true;
    dropped_=false;
    for (auto& s:slots_) s=Slot{};
    return -1;
}

bool Touch::snapshot() noexcept {
    // At open or after SYN_DROPPED, discard queued history. Synchronize the
    // selected slot and all retained axes. Even on a new contact, the kernel
    // can omit an unchanged X, Y or slot. A held finger must first lift.
    for (int budget=0;budget<512;++budget) {
        input_event ignored{};
        int r=next(fd_,ignored);
        if (r<0) return false;
        if (r!=0) continue;
        input_absinfo current{};
        int32_t ids[kSlots+1]={ABS_MT_TRACKING_ID};
        int32_t xs[kSlots+1]={ABS_MT_POSITION_X};
        int32_t ys[kSlots+1]={ABS_MT_POSITION_Y};
        if (ioctl(fd_,EVIOCGABS(ABS_MT_SLOT),&current) ||
            ioctl(fd_,EVIOCGMTSLOTS(sizeof(ids)),ids) ||
            ioctl(fd_,EVIOCGMTSLOTS(sizeof(xs)),xs) ||
            ioctl(fd_,EVIOCGMTSLOTS(sizeof(ys)),ys) ||
            current.value<0 || current.value>=kSlots) return false;
        // Reject a racy snapshot and resample if new input arrived.
        r=next(fd_,ignored);
        if (r<0) return false;
        if (r!=0) continue;
        current_=current.value;
        blocked_=false;
        for (int i=0;i<kSlots;++i) {
            const int id=ids[i+1];
            if (!validID(id)) return false;
            if (id!=-1) blocked_=true;
            slots_[i]={id,xs[i+1],ys[i+1]};
        }
        dropped_=false;
        return true;
    }
    return false;
}

bool Touch::connect() noexcept {
    if (connected()) return true;
    for (unsigned i=0;i<32;++i) {
        const int fd=openEvent(i);
        if (fd<0) continue;
        if (!matches(fd)) { close(fd); continue; }
        if (connected()) {
            close(fd);
            disconnect();
            return false;
        }
        fd_=fd;
    }
    if (!connected()) return false;
    if (snapshot()) return true;
    disconnect();
    return false;
}

bool Touch::report(int& x,int& y) noexcept {
    const Slot* finger=nullptr;
    for (const auto& s:slots_) if (s.id!=-1) {
        if (finger) { blocked_=true; return false; }
        finger=&s;
    }
    if (!finger) { blocked_=false; return false; }
    if (blocked_) return false;
    blocked_=true;
    if (finger->x<0 || finger->x>kWidth || finger->y<0 || finger->y>kHeight)
        return false;
    x=(finger->x*10000+kWidth/2)/kWidth;
    y=(finger->y*10000+kHeight/2)/kHeight;
    return true;
}

int Touch::pollTap(int& x,int& y) noexcept {
    if (!connected()) return -1;
    for (int budget=0;budget<256;++budget) {
        input_event e{};
        const int r=next(fd_,e);
        if (r<0) return disconnect();
        if (!r) return 0;
        if (r==2) continue;
        if (e.type==EV_SYN) {
            if (e.code==SYN_DROPPED) dropped_=true;
            if (e.code!=SYN_REPORT) continue;
            if (dropped_) {
                if (!snapshot()) return disconnect();
                return 0;
            }
            if (report(x,y)) return 1;
            continue;
        }
        if (dropped_ || e.type!=EV_ABS) continue;
        if (e.code==ABS_MT_SLOT) {
            if (e.value<0 || e.value>=kSlots) return disconnect();
            current_=e.value;
            continue;
        }
        auto& s=slots_[current_];
        switch (e.code) {
            case ABS_MT_TRACKING_ID:
                if (!validID(e.value)) return disconnect();
                s.id=e.value;
                break;
            case ABS_MT_POSITION_X: s.x=e.value; break;
            case ABS_MT_POSITION_Y: s.y=e.value; break;
            case ABS_MT_TOOL_TYPE:
                if (e.value!=MT_TOOL_FINGER) blocked_=true;
                break;
            default: break;
        }
    }
    return 0;
}
} // namespace pdx
