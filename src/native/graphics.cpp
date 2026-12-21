// SPDX-License-Identifier: Apache-2.0
// R5.17 controlled updates on the same display worker. The initial selection,
// accepted format and internal display route are retained for the entire run.
#include "graphics.h"
#include "tacitus.h"
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <fcntl.h>
#include <linux/fb.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#if __has_include(<drm/drm.h>)
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <drm/drm_fourcc.h>
#else
#include <libdrm/drm.h>
#include <libdrm/drm_mode.h>
#include <libdrm/drm_fourcc.h>
#endif

namespace pdx {
namespace {

bool dimensions(uint32_t w, uint32_t h) {
    return w>=320 && w<=4096 && h>=320 && h<=4096;
}

int displayNode(const char* path, unsigned maj, unsigned min) {
    struct stat st{};
    if (lstat(path,&st) || !S_ISCHR(st.st_mode) ||
        unsigned(major(st.st_rdev))!=maj || unsigned(minor(st.st_rdev))!=min) return -1;
    const int fd = open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0) return -1;
    struct stat actual{};
    if (fstat(fd,&actual) || !S_ISCHR(actual.st_mode) || actual.st_rdev!=st.st_rdev ||
        actual.st_dev!=st.st_dev || actual.st_ino!=st.st_ino) {
        close(fd);
        return -1;
    }
    graphicsEvent("display_open");
    return fd;
}

bool internal(const drm_mode_get_connector& c) {
    return c.connection==1 && c.count_modes && c.count_modes<=256 && c.count_encoders<=32 &&
           (c.connector_type==DRM_MODE_CONNECTOR_DSI || c.connector_type==DRM_MODE_CONNECTOR_eDP);
}

// Keep the active internal route if present. Never reuse some other live CRTC.
bool findMode(int fd, drm_mode_crtc& scan, uint32_t& connector) {
    uint32_t crtcs[32]{}, connectors[32]{};
    drm_mode_card_res r{};
    r.count_crtcs=r.count_connectors=32;
    r.crtc_id_ptr=uintptr_t(crtcs);
    r.connector_id_ptr=uintptr_t(connectors);
    if (ioctl(fd,DRM_IOCTL_MODE_GETRESOURCES,&r) || !r.count_crtcs ||
        !r.count_connectors || r.count_crtcs>32 || r.count_connectors>32) return false;
    for (unsigned i=0; i<r.count_connectors; ++i) {
        drm_mode_get_connector c{};
        c.connector_id=connectors[i];
        if (!c.connector_id || ioctl(fd,DRM_IOCTL_MODE_GETCONNECTOR,&c) || !internal(c)) continue;
        drm_mode_modeinfo modes[256]{};
        uint32_t encoders[32]{};
        c.count_props=0;
        c.count_modes=256;
        c.count_encoders=32;
        c.modes_ptr=uintptr_t(modes);
        c.encoders_ptr=uintptr_t(encoders);
        if (ioctl(fd,DRM_IOCTL_MODE_GETCONNECTOR,&c) || !internal(c) ||
            c.connector_id!=connectors[i]) continue;
        const drm_mode_modeinfo* preferred=nullptr;
        for (unsigned j=0; j<c.count_modes; ++j) {
            if (!dimensions(modes[j].hdisplay,modes[j].vdisplay)) continue;
            if (!preferred) preferred=&modes[j];
            if (modes[j].type & DRM_MODE_TYPE_PREFERRED) { preferred=&modes[j]; break; }
        }
        for (unsigned j=0; j<=c.count_encoders; ++j) {
            drm_mode_get_encoder enc{};
            enc.encoder_id=j==0 ? c.encoder_id : encoders[j-1];
            if (!enc.encoder_id || (j && c.encoder_id==enc.encoder_id) ||
                ioctl(fd,DRM_IOCTL_MODE_GETENCODER,&enc)) continue;
            for (unsigned k=0; k<r.count_crtcs; ++k) {
                if (!crtcs[k] || !(enc.possible_crtcs & (1u<<k)) ||
                    (enc.crtc_id && enc.crtc_id!=crtcs[k])) continue;
                drm_mode_crtc chosen{};
                chosen.crtc_id=crtcs[k];
                if (ioctl(fd,DRM_IOCTL_MODE_GETCRTC,&chosen) || chosen.crtc_id!=crtcs[k]) continue;
                if (chosen.mode_valid) {
                    if (c.encoder_id!=enc.encoder_id || !enc.crtc_id ||
                        !dimensions(chosen.mode.hdisplay,chosen.mode.vdisplay)) continue;
                } else {
                    if (!preferred) continue;
                    chosen.mode=*preferred;
                }
                connector=c.connector_id;
                scan.crtc_id=chosen.crtc_id;
                scan.mode=chosen.mode;
                scan.mode_valid=scan.count_connectors=1;
                scan.set_connectors_ptr=uintptr_t(&connector);
                graphicsEvent("display_mode");
                return true;
            }
        }
    }
    return false;
}

struct Frame {
    void* pixels=MAP_FAILED;
    size_t bytes=0;
    uint32_t pitch=0, handle=0, id=0;
    off_t offset=0;

    bool map(int fd, size_t length, off_t where, uint32_t row) {
        pixels=mmap(nullptr,length,PROT_READ|PROT_WRITE,MAP_SHARED,fd,where);
        if (pixels==MAP_FAILED) return false;
        bytes=length;
        offset=where;
        pitch=row;
        return pixels!=nullptr;
    }

    bool draw(size_t start, unsigned w, unsigned h, bool swap) const {
        if (!pixels || pixels==MAP_FAILED || start>=bytes || start%4 || pitch%4 ||
            pitch<4*w || uint64_t(h-1)*pitch+4*w>bytes-start) return false;
        return paintTacitusVox(static_cast<uint32_t*>(pixels)+start/4,
                               (bytes-start)/4,int(w),int(h),int(pitch/4),swap);
    }
};

struct Display {
    int fd=-1;
    Frame frame[2]{};
    unsigned w=0, h=0, front=0;
    bool swap=false, triedSecond=false, alternate=false;
    uint32_t crtc=0, connector=0, format=0;
    drm_mode_modeinfo mode{};
    fb_var_screeninfo pan{};
    size_t fbStart=0;
    bool direct=false;

    bool allocate(unsigned index) {
        Frame& dest=frame[index];
        drm_mode_create_dumb b{};
        b.width=w;
        b.height=h;
        b.bpp=32;
        constexpr size_t limit=96u*1024*1024;
        if (ioctl(fd,DRM_IOCTL_MODE_CREATE_DUMB,&b) || !b.handle ||
            b.width!=w || b.height!=h || b.pitch<4*w || b.pitch%4 ||
            b.pitch>65536*4 || uint64_t(b.pitch)*h>b.size || b.size>limit ||
            (index && (b.handle==frame[0].handle || b.size>limit-frame[0].bytes)))
            return false;
        drm_mode_map_dumb mapping{};
        mapping.handle=b.handle;
        if (ioctl(fd,DRM_IOCTL_MODE_MAP_DUMB,&mapping) ||
            mapping.offset>uint64_t(INT64_MAX) ||
            (index && mapping.offset==uint64_t(frame[0].offset))) return false;
        dest.handle=b.handle;
        return dest.map(fd,size_t(b.size),off_t(mapping.offset),b.pitch);
    }

    int attach(Frame& dest, uint32_t fmt) {
        drm_mode_fb_cmd2 add{};
        add.width=w;
        add.height=h;
        add.handles[0]=dest.handle;
        add.pitches[0]=dest.pitch;
        add.pixel_format=fmt;
        if (ioctl(fd,DRM_IOCTL_MODE_ADDFB2,&add)) return errno ? errno : EIO;
        if (!add.fb_id) return EIO;
        dest.id=add.fb_id;
        return 0;
    }

    int commit(unsigned index) const {
        // Re-create the pointer each time. Never store the address of an old
        // stack variable or rely on the kernel leaving an ioctl input intact.
        uint32_t route=connector;
        drm_mode_crtc scan{};
        scan.crtc_id=crtc;
        scan.mode=mode;
        scan.mode_valid=scan.count_connectors=1;
        scan.set_connectors_ptr=uintptr_t(&route);
        scan.fb_id=frame[index].id;
        if (ioctl(fd,DRM_IOCTL_MODE_SETCRTC,&scan)) return errno ? errno : EIO;
        return 0;
    }

    bool drm() {
        drm_mode_crtc scan{};
        if (!findMode(fd,scan,connector)) return false;
        crtc=scan.crtc_id;
        mode=scan.mode;
        w=mode.hdisplay;
        h=mode.vdisplay;
        if (!allocate(0)) return false;
        graphicsEvent("display_map");

        // Preserve the R5.16 initial KMS format order and route.
        static constexpr uint32_t formats[]={DRM_FORMAT_XRGB8888, DRM_FORMAT_ABGR8888,
                                             DRM_FORMAT_ARGB8888, DRM_FORMAT_XBGR8888};
        for (auto fmt : formats) {
            const int added=attach(frame[0],fmt);
            if (added==EINVAL || added==EOPNOTSUPP) continue;
            if (added) return false;
            swap=fmt==DRM_FORMAT_ABGR8888 || fmt==DRM_FORMAT_XBGR8888;
            if (!frame[0].draw(0,w,h,swap)) return false;
            graphicsEvent("drawn");
            const int result=commit(0);
            if (!result) {
                format=fmt;
                graphicsEvent("kms_ok");
                return true;
            }
            if (result!=EINVAL && result!=EOPNOTSUPP) return false;
        }
        return false;
    }

    bool fb() {
        fb_var_screeninfo v{};
        fb_fix_screeninfo f{};
        if (ioctl(fd,FBIOGET_VSCREENINFO,&v) || ioctl(fd,FBIOGET_FSCREENINFO,&f) ||
            !dimensions(v.xres,v.yres) || v.bits_per_pixel!=32 || v.nonstd || v.grayscale ||
            f.type!=FB_TYPE_PACKED_PIXELS || f.visual!=FB_VISUAL_TRUECOLOR ||
            v.red.length!=8 || v.green.length!=8 || v.blue.length!=8 ||
            v.red.msb_right || v.green.msb_right || v.blue.msb_right || v.green.offset!=8 ||
            (v.transp.length && (v.transp.length!=8 || v.transp.offset!=24)) ||
            !((v.red.offset==16 && v.blue.offset==0) || (v.red.offset==0 && v.blue.offset==16)) ||
            f.line_length%4 || f.line_length>65536*4 || f.smem_len>128u*1024*1024 ||
            (uint64_t(v.xoffset)+v.xres)*4>f.line_length ||
            (uint64_t(v.yoffset)+v.yres)*f.line_length>f.smem_len) return false;
        graphicsEvent("display_mode");
        w=v.xres;
        h=v.yres;
        swap=v.red.offset==0;
        fbStart=size_t(v.yoffset)*f.line_length + v.xoffset*4;
        if (!frame[0].map(fd,f.smem_len,0,f.line_length)) return false;
        graphicsEvent("display_map");
        if (!frame[0].draw(fbStart,w,h,swap)) return false;
        graphicsEvent("drawn");
        v.activate=FB_ACTIVATE_VBL;
        pan=v;
        if (!ioctl(fd,FBIOPAN_DISPLAY,&v)) { graphicsEvent("fb_ok"); return true; }
        if (errno==ENOTTY || errno==EINVAL) {
            direct=true;
            graphicsEvent("fb_direct");
            return true;
        }
        return false;
    }

    bool refresh() {
        if (fd<0) return false;
        if (!format) {
            if (!frame[0].draw(fbStart,w,h,swap) || direct) return false;
            fb_var_screeninfo v=pan;
            return ioctl(fd,FBIOPAN_DISPLAY,&v)==0;
        }
        // Only on the first changed screen, try one more linear buffer. No
        // further buffer registrations or mappings regardless of the outcome.
        if (!triedSecond) {
            triedSecond=true;
            alternate=allocate(1) && attach(frame[1],format)==0 &&
                      frame[1].id!=frame[0].id;
        }
        if (alternate) {
            const unsigned back=front^1u;
            if (!frame[back].draw(0,w,h,swap)) return false;
            const int result=commit(back);
            if (!result) {
                front=back;
                return true;
            }
            if (result!=EINVAL && result!=EOPNOTSUPP) return false;
            alternate=false;
        }
        // Driver rejected the additional buffer. Redraw the last accepted
        // mapping and explicitly request a commit on the same internal route.
        return frame[front].draw(0,w,h,swap) && commit(front)==0;
    }

    void discardFailed() {
        for (auto& f : frame) {
            if (f.pixels!=MAP_FAILED) munmap(f.pixels,f.bytes);
        }
        if (fd>=0) close(fd);
        *this=Display{};
    }

    bool attempt() {
        if (fd>=0) return true;
        static constexpr const char* cards[]={"/dev/dri/card0","/dev/dri/card1","/dev/dri/card2"};
        for (unsigned i=0; i<3; ++i) {
            fd=displayNode(cards[i],226,i);
            if (fd<0) continue;
            if (drm()) return true;
            discardFailed();
        }
        static constexpr const char* aliases[]={"/dev/graphics/fb0","/dev/fb0"};
        for (auto path: aliases) {
            fd=displayNode(path,29,0);
            if (fd<0) continue;
            if (fb()) return true;
            discardFailed();
        }
        return false;
    }
};

// No teardown on worker return. The kernel reclaims the mapping and descriptor
// on process exit. Only failed attempts close their own resources here.
Display held;
} // namespace

bool attemptSplash() { return held.attempt(); }
bool refreshTouch() { return held.refresh(); }
} // namespace pdx
