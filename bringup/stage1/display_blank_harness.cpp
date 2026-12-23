// SPDX-License-Identifier: Apache-2.0
// Runs the display driver of the recovery against a stand-in for the kernel's
// display interface and checks what reaches the panel around screen off and
// on. Built and run by test_recovery_stage1.py. Nothing here goes on a phone.
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <mutex>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <drm/drm_fourcc.h>

namespace fake {
constexpr unsigned W=1080, H=2340;
struct Buffer { unsigned char* data=nullptr; size_t bytes=0; uint32_t fb=0; };
Buffer buffers[4];
unsigned made=0, commits=0, failAt=0;
bool oneBufferOnly=false;
char shown='?';            // 'B' black, 'P' picture, '?' anything else
unsigned char shownValue=0;

int lstat(const char*, struct stat* st) {
    memset(st,0,sizeof *st);
    st->st_mode=S_IFCHR; st->st_rdev=makedev(226,0); st->st_dev=1; st->st_ino=2;
    return 0;
}
int fstat(int, struct stat* st) { return fake::lstat("",st); }
int open(const char*, int) { return 100; }
int close(int) { return 0; }
void* mmap(void*, size_t length, int, int, int, off_t where) {
    Buffer& b=buffers[where>>28];
    b.data=static_cast<unsigned char*>(calloc(1,length));
    b.bytes=length;
    return b.data;
}
int munmap(void* p, size_t) { free(p); return 0; }
void mode(drm_mode_modeinfo& m) { m.hdisplay=W; m.vdisplay=H; m.type=DRM_MODE_TYPE_PREFERRED; }

int ioctl(int, unsigned long request, void* arg) {
    switch (request) {
    case DRM_IOCTL_MODE_GETRESOURCES: {
        auto* r=static_cast<drm_mode_card_res*>(arg);
        if (r->crtc_id_ptr) *reinterpret_cast<uint32_t*>(uintptr_t(r->crtc_id_ptr))=50;
        if (r->connector_id_ptr) *reinterpret_cast<uint32_t*>(uintptr_t(r->connector_id_ptr))=60;
        r->count_crtcs=r->count_connectors=1;
        return 0; }
    case DRM_IOCTL_MODE_GETCONNECTOR: {
        auto* c=static_cast<drm_mode_get_connector*>(arg);
        if (c->modes_ptr && c->count_modes) mode(*reinterpret_cast<drm_mode_modeinfo*>(uintptr_t(c->modes_ptr)));
        if (c->encoders_ptr && c->count_encoders) *reinterpret_cast<uint32_t*>(uintptr_t(c->encoders_ptr))=70;
        c->connection=1; c->count_modes=1; c->count_encoders=1; c->encoder_id=70;
        c->connector_type=DRM_MODE_CONNECTOR_DSI;
        return 0; }
    case DRM_IOCTL_MODE_GETENCODER: {
        auto* e=static_cast<drm_mode_get_encoder*>(arg);
        e->crtc_id=50; e->possible_crtcs=1;
        return 0; }
    case DRM_IOCTL_MODE_GETCRTC: {
        auto* c=static_cast<drm_mode_crtc*>(arg);
        c->mode_valid=1; mode(c->mode);
        return 0; }
    case DRM_IOCTL_MODE_CREATE_DUMB: {
        auto* b=static_cast<drm_mode_create_dumb*>(arg);
        if (oneBufferOnly && made) { errno=ENOMEM; return -1; }
        b->handle=++made; b->pitch=b->width*4; b->size=uint64_t(b->pitch)*b->height;
        return 0; }
    case DRM_IOCTL_MODE_MAP_DUMB: {
        auto* m=static_cast<drm_mode_map_dumb*>(arg);
        m->offset=uint64_t(m->handle)<<28;
        return 0; }
    case DRM_IOCTL_MODE_ADDFB2: {
        auto* f=static_cast<drm_mode_fb_cmd2*>(arg);
        f->fb_id=f->handles[0]+100;
        buffers[f->handles[0]].fb=f->fb_id;
        return 0; }
    case DRM_IOCTL_MODE_SETCRTC: {
        auto* c=static_cast<drm_mode_crtc*>(arg);
        if (++commits==failAt) { errno=EIO; return -1; }
        // A commit must always carry a picture, the mode and the route.
        if (!c->fb_id || !c->mode_valid || c->count_connectors!=1) { shown='?'; return 0; }
        for (auto& b : buffers) if (b.fb==c->fb_id) {
            const unsigned char first=b.data[0];
            bool same=true, opaque=true;
            for (size_t i=0;i<b.bytes;i+=4) {
                same = same && b.data[i]==first && b.data[i+1]==first && b.data[i+2]==first;
                opaque = opaque && b.data[i+3]==255;
            }
            shown = !same || !opaque ? '?' : first==0 ? 'B' : 'P';
            shownValue=first;
        }
        return 0; }
    }
    errno=ENOTTY;
    return -1;
}
}

// What the recovery's own headers give the driver.
struct GRSurface { int width; int height; int row_bytes; int pixel_bytes; unsigned char* data; uint32_t format; };
struct minui_backend {
    GRSurface* (*init)(minui_backend*);
    GRSurface* (*flip)(minui_backend*);
    void (*blank)(minui_backend*, bool);
    void (*exit)(minui_backend*);
};
minui_backend* open_drm();
#define GGL_PIXEL_FORMAT_RGBA_8888 1

#define lstat fake::lstat
#define fstat fake::fstat
#define open fake::open
#define close fake::close
#define mmap fake::mmap
#define munmap fake::munmap
#define ioctl fake::ioctl
#include "graphics_drm.cpp"
#undef lstat
#undef fstat
#undef open
#undef close
#undef mmap
#undef munmap
#undef ioctl

static int failures=0;
static void expect(bool ok, const char* what) {
    if (!ok) { ++failures; printf("FAILED: %s (commits %u, shown %c %u)\n",what,fake::commits,fake::shown,fake::shownValue); }
}
static void picture(unsigned char value) { memset(canvas,value,sizeof canvas); }

static void run(bool oneBuffer) {
    fake::oneBufferOnly=oneBuffer;
    fake::made=fake::commits=fake::failAt=0;
    minui_backend* b=open_drm();
    picture(0x40);
    GRSurface* s=b->init(b);
    expect(s && s->data==canvas, "start");
    expect(fake::commits==1 && fake::shown=='P' && fake::shownValue==0x40, "first picture shown");
    picture(0x50);
    b->flip(b);
    expect(fake::commits==2 && fake::shown=='P' && fake::shownValue==0x50, "next picture shown");

    b->blank(b,true);
    expect(fake::commits==3 && fake::shown=='B', "screen off shows black");
    picture(0x60);                      // the lock page is drawn meanwhile
    expect(b->flip(b)==s, "the canvas stays usable while off");
    b->flip(b);
    expect(fake::commits==3 && fake::shown=='B', "nothing is shown while off");
    b->blank(b,true);
    expect(fake::commits==3, "a second screen off does nothing");

    b->blank(b,false);
    expect(fake::commits==4 && fake::shown=='P' && fake::shownValue==0x60, "screen on shows the current picture");
    b->blank(b,false);
    expect(fake::commits==4, "a second screen on does nothing");
    picture(0x70);
    b->flip(b);
    expect(fake::commits==5 && fake::shown=='P' && fake::shownValue==0x70, "pictures go on after screen on");

    // Off and on many times.
    for (int i=0;i<20;++i) {
        b->blank(b,true);
        expect(fake::shown=='B', "black on every screen off");
        b->blank(b,false);
        expect(fake::shown=='P' && fake::shownValue==0x70, "picture on every screen on");
    }
    expect(fake::commits==45, "one commit per change");
    expect(fake::made==(oneBuffer ? 1u : 2u), "no further buffers");

    // A refused commit at screen off stops all further commits, as before.
    fake::failAt=fake::commits+1;
    b->blank(b,true);
    const unsigned after=fake::commits;
    b->blank(b,false);
    expect(b->flip(b)==s && fake::commits==after, "no commits after a refused one");
    b->exit(b);
}

int main() {
    run(false);
    run(true);
    printf(failures ? "HARNESS FAILED\n" : "HARNESS PASSED\n");
    return failures ? 1 : 0;
}
