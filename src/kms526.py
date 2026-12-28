# SPDX-License-Identifier: Apache-2.0
"""TeamWin's graphics.cpp and graphics_drm.cpp for the display of the Xperia 1 VII.

TeamWin's drawing functions stay. They draw on one surface in memory, and
graphics_drm.cpp shows that surface through two KMS buffers on /dev/dri/card0.
Everything happens in memory, no source file is changed here. kms528.py goes on
from this result; export_kms535.py writes the files.
"""
import hashlib
import re
from pathlib import Path

GR = 'minuitwrp/graphics.cpp'
DRM = 'minuitwrp/graphics_drm.cpp'
SOURCE_HASHES = {
    GR: 'fc2c1444aa11c4b81fa94b53133d2257bd24e5dbf338716f16bb6e01b3ac00a9',
    DRM: 'c6cfe03470b9b141bfc7659b4e119921878a18c0b59759be96b465bbee272b73',
    'minuitwrp/graphics.h': 'f2239afec92ee7384f78918f9d413684310a9a7672100468649d7a58e3cbc38d',
    'minuitwrp/include/minuitwrp/minui.h': '25f3cc71181089d575e6aa457a092bacc8a92439ea6e6e13ff69febbb97d412d',
    'minuitwrp/resources.cpp': '9feeda2468cd57834d1072a36aaada74eaaf808b39f71894b1d2a1a23caeccff',
}
OVERLAY_HASHES = {
    GR: '7e4e9d701db1287a5307430169bc65bc4a4c218f1f21fc3910640cf0f655ba85',
    DRM: '7471d044c62b21cecd541ed22108dca3e44a9042a1b95606b1b7ae7e7db1f00f',
}
DONOR = '7794e97ac77980fe897a8916b645b009278db05dbfa70209570b0424e5c26898'

_INIT = '''    // PDX256 PC lab. No overlay, fbdev, brightness or rotation property.
#ifndef HAS_DRM
#error "PDX256 requires the DRM backend"
#endif
    gr_rotation = 0;
    gr_backend = open_drm();
    gr_draw = gr_backend ? gr_backend->init(gr_backend) : nullptr;
    if (!gr_draw) return -1;

'''

_SURFACE = '''
constexpr unsigned Width=1080, Height=2340;
alignas(64) unsigned char canvas[Height*Width*4]{};
GRSurface surface{Width, Height, Width*4, 4, canvas, GGL_PIXEL_FORMAT_RGBA_8888};

bool dimensions(uint32_t w, uint32_t h) {
    return w==Width && h==Height;
}

// Match gr_color() and PNG decoding in this exact TeamWin revision. The
// destination is little-endian DRM, with either BGRX or RGBX memory order.
void transfer(unsigned char* out, uint32_t pitch, bool rgb) {
#if defined(RECOVERY_ARGB) || defined(RECOVERY_BGRA) || defined(RECOVERY_ABGR)
    constexpr bool sourceRGB=false;
#else
    constexpr bool sourceRGB=true;
#endif
    const unsigned first = (rgb==sourceRGB) ? 0 : 2;
    for (unsigned y=0; y<Height; ++y) {
        const unsigned char* src=canvas+y*Width*4;
        unsigned char* dst=out+size_t(y)*pitch;
        for (unsigned x=0; x<Width; ++x, src+=4, dst+=4) {
            dst[0]=src[first];
            dst[1]=src[1];
            dst[2]=src[2-first];
            dst[3]=255;
        }
    }
}
'''

_ENTRY = '''};

Display held;
bool fault=false;
GRSurface* bridgeInit(minui_backend*) {
    if (held.fd>=0) return fault ? nullptr : &surface;
    held.fd=displayNode("/dev/dri/card0",226,0);
    if (held.fd<0 || !held.drm()) {
        held.discardFailed();
        return nullptr;
    }
    fault=false;
    return &surface;
}

GRSurface* bridgeFlip(minui_backend*) {
    // gr_flip() always dereferences the returned surface. Stop issuing
    // commits after a fault, keeping the previously allocated canvas valid.
    if (!fault && !held.refresh()) {
        fault=true;
        fprintf(stderr,"PDX256 display commit stopped\\n");
    }
    return &surface;
}

void bridgeBlank(minui_backend*, bool) {}
void bridgeExit(minui_backend*) { held.discardFailed(); }
minui_backend backend{bridgeInit,bridgeFlip,bridgeBlank,bridgeExit};
} // namespace

minui_backend* open_drm() { return &backend; }
'''


def _pinned(base, name, digest):
    blob = (Path(base) / name).read_bytes()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError(f'{name} is not the version that these changes were written for')
    return blob.decode('utf-8')


def _between(s, begin, end, replacement):
    if s.count(begin) != 1 or s.count(end) != 1:
        raise ValueError('Unexpected KMS adapter anchors')
    start = s.index(begin)
    return s[:start] + replacement + s[s.index(end, start+len(begin)):]


def _driver():
    src = _pinned(Path(__file__).resolve().parent, 'native/graphics.cpp', DONOR)
    src = _between(src, '// R5.17', '#include <cerrno>',
                   '// PDX256 lab, adapted from the R5.25 KMS path.\n'
                   '#include <cstdio>\n#include <linux/types.h>\n')
    src = src.replace('#include <linux/fb.h>\n','')
    src = src.replace('#else\n#include <libdrm/drm.h>',
                      '#elif __has_include(<drm.h>)\n#include <drm.h>\n'
                      '#include <drm_mode.h>\n#include <drm_fourcc.h>\n'
                      '#else\n#include <libdrm/drm.h>')
    src = _between(src, 'namespace pdx {', 'int displayNode(',
                   '#include <pixelflinger/pixelflinger.h>\n#include "graphics.h"\n'
                   'namespace {\n'+_SURFACE+'\n')
    src = src.replace(' || c.connector_type==DRM_MODE_CONNECTOR_eDP', '')
    src = _between(src, '        return paintTacitusVox(', '\n    }\n};\n\nstruct Display',
                   '        if (!dimensions(w,h)) return false;\n'
                   '        transfer(static_cast<unsigned char*>(pixels)+start,pitch,swap);\n'
                   '        return true;')
    src = _between(src, '    fb_var_screeninfo pan{};', '    bool allocate(', '\n')
    src = _between(src, '    bool fb() {', '        // Only on the first changed screen,',
                   '    bool refresh() {\n        if (fd<0 || !format) return false;\n')
    src = src[:src.index('    bool attempt() {')] + _ENTRY
    return re.sub(r'^ +graphicsEvent\("[a-z_]+"\);\n','',src,flags=re.M).encode()


def _compose(source):
    origins = {name:_pinned(source, name, digest) for name,digest in SOURCE_HASHES.items()}
    front = _between(origins[GR], '    char gr_rotation_string[', '    overscan_offset_x = ', _INIT)
    front = front.replace('    gglInit(&gr_context);', '''    if (gglInit(&gr_context) != 0 || !gr_context) {
        gr_backend->exit(gr_backend);
        return -1;
    }''')
    return {GR: front.encode(), DRM: _driver()}


def build_overlay(source: Path) -> dict[str,bytes]:
    """source is the unmodified bootable/recovery directory, not an OUT_DIR."""
    result = _compose(source)
    if {name:hashlib.sha256(data).hexdigest() for name,data in result.items()} != OVERLAY_HASHES:
        raise ValueError('Unexpected KMS overlay')
    return result
