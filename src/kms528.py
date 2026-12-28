# SPDX-License-Identifier: GPL-3.0-or-later
"""TeamWin's drawing for the Xperia 1 VII without pixelflinger.

Pixelflinger makes machine code while it draws. Here the processor draws with
ordinary code. The way to the display (kms526.py), the reading of PNG pictures
and fonts, and the pages of the recovery stay as they are.
"""
import hashlib
import kms526 as base

GR = base.GR
DRM = base.DRM
DONOR = base.DONOR
RES = "minuitwrp/resources.cpp"
TT = "minuitwrp/truetype.cpp"
SOURCE_HASHES = {**base.SOURCE_HASHES, TT: "d8be92fd41c922a6cbf5c1942fa45ec03dbc3de80ef2e61e1ab431ba8da62c40"}
OVERLAY_HASHES = {'minuitwrp/graphics.cpp': '6845b1df3e96b6e385e7016e504d56f7dbac6c97b5c3b9c6c46de66cdcf421a0',
 'minuitwrp/graphics_drm.cpp': '7471d044c62b21cecd541ed22108dca3e44a9042a1b95606b1b7ae7e7db1f00f',
 'minuitwrp/resources.cpp': '2f9476ef3b0295a5d95bce915d245e76741dfdf5adba2cc920eb3961f8dd8919',
 'minuitwrp/truetype.cpp': '7f924df9483c7dcc3fb53de7ba52320db251fda0633606300369bf770254d3d5'}
MARKER = 'PDX528 CPU renderer'

# Only the graphics-facing parts of the pinned translation units change.
# All coordinates are portrait pixels. Minui keeps one stable RGBA canvas.
_STATE = r"""
// PDX256 R5.28, 2026-12-20. CPU renderer for the portrait KMS adapter.
GRSurface* gr_draw = nullptr;
GGLSurface gr_mem_surface{};
unsigned int gr_rotation = 0;

namespace {
struct Ink { unsigned char r, g, b, a; };
static Ink ink{255,255,255,255};
static int leftEdge=0, topEdge=0, rightEdge=0, bottomEdge=0;

inline Ink colorOrder(unsigned char r,unsigned char g,unsigned char b,unsigned char a) {
#if defined(RECOVERY_ARGB) || defined(RECOVERY_BGRA) || defined(RECOVERY_ABGR)
    return {b,g,r,a};
#else
    return {r,g,b,a};
#endif
}

inline int bounded(int64_t x, int lo, int hi) {
    return x<=lo ? lo : x>=hi ? hi : static_cast<int>(x);
}
inline void paint(unsigned char* p, Ink c) {
    const unsigned a=c.a;
    if (!a) return;
    if (a==255) {
        memcpy(p,&c,4);
        return;
    }
    const unsigned inv=255u-a;
    p[0]=static_cast<unsigned char>((a*c.r+inv*p[0]+127u)/255u);
    p[1]=static_cast<unsigned char>((a*c.g+inv*p[1]+127u)/255u);
    p[2]=static_cast<unsigned char>((a*c.b+inv*p[2]+127u)/255u);
    p[3]=255;
}
static_assert(sizeof(Ink)==4, "RGBA layout");
inline unsigned char* pixelAt(int x,int y) {
    return gr_draw->data+size_t(y)*gr_draw->row_bytes+size_t(x)*4;
}
}
"""

_DRAW = r"""
void gr_clip(int x,int y,int w,int h) {
    if (!gr_draw) return;
    leftEdge=bounded(x,0,gr_draw->width);
    topEdge=bounded(y,0,gr_draw->height);
    rightEdge=bounded(int64_t(x)+w,leftEdge,gr_draw->width);
    bottomEdge=bounded(int64_t(y)+h,topEdge,gr_draw->height);
}
void gr_noclip() {
    if (gr_draw) gr_clip(0,0,gr_draw->width,gr_draw->height);
}
void gr_color(unsigned char r,unsigned char g,unsigned char b,unsigned char a) {
    ink=colorOrder(r,g,b,a);
}
void gr_fill(int x,int y,int w,int h) {
    if (!gr_draw || !ink.a || w<=0 || h<=0) return;
    const int x0=bounded(x,leftEdge,rightEdge), y0=bounded(y,topEdge,bottomEdge);
    const int x1=bounded(int64_t(x)+w,x0,rightEdge), y1=bounded(int64_t(y)+h,y0,bottomEdge);
    if (x1<=x0 || y1<=y0) return;
    if (ink.a==255) {
        unsigned char* first=pixelAt(x0,y0);
        for (int i=0;i<x1-x0;++i) memcpy(first+4*i,&ink,4);
        const size_t bytes=size_t(x1-x0)*4;
        for (int j=y0+1;j<y1;++j) memcpy(pixelAt(x0,j),first,bytes);
    } else {
        for (int j=y0;j<y1;++j) {
            unsigned char* dst=pixelAt(x0,j);
            for (int i=x0;i<x1;++i,dst+=4) paint(dst,ink);
        }
    }
}
void gr_clear() {
    if (gr_draw) gr_fill(0,0,gr_draw->width,gr_draw->height);
}
void gr_line(int x,int y,int x1,int y1,int width) {
    if (width<1 || width>512 || x< -8192 || x>8192 || y< -8192 || y>8192 ||
            x1< -8192 || x1>8192 || y1< -8192 || y1>8192) return;
    const int dx=abs(x1-x), dy=-abs(y1-y), xs=x<x1 ? 1:-1, ys=y<y1 ? 1:-1;
    int err=dx+dy;
    for (;;) {
        gr_fill(x-width/2,y-width/2,width,width);
        if (x==x1 && y==y1) break;
        const int e=2*err;
        if (e>=dy) { err+=dy; x+=xs; }
        if (e<=dx) { err+=dx; y+=ys; }
    }
}
gr_surface gr_render_circle(int radius,unsigned char r,unsigned char g,unsigned char b,unsigned char a) {
    if (radius<0 || radius>1024) return nullptr;
    const int w=2*radius+1;
    auto* s=static_cast<GGLSurface*>(calloc(1,sizeof(GGLSurface)));
    if (!s) return nullptr;
    s->data=static_cast<GGLubyte*>(calloc(size_t(w)*w,4));
    if (!s->data) { free(s); return nullptr; }
    s->version=sizeof(*s); s->stride=w; s->width=w; s->height=w;
    s->format=GGL_PIXEL_FORMAT_RGBA_8888;
    const Ink col=colorOrder(r,g,b,a);
    for (int y=-radius;y<=radius;++y) for (int x=-radius;x<=radius;++x) {
        if (x*x+y*y<=radius*radius) memcpy(s->data+4*((y+radius)*w+x+radius),&col,4);
    }
    return s;
}
void gr_blit(gr_surface source,int sx,int sy,int w,int h,int dx,int dy) {
    const auto* s=static_cast<const GGLSurface*>(source);
    if (!gr_draw || !s || !s->data || s->version!=sizeof(*s) || !s->width || !s->height ||
        s->width>16384 || s->height>4096 || s->stride<int(s->width) || s->stride>16384 ||
        w<=0 || h<=0) return;
    const bool mask=s->format==GGL_PIXEL_FORMAT_A_8;
    const bool rgbx=s->format==GGL_PIXEL_FORMAT_RGBX_8888;
    if (!mask && !rgbx && s->format!=GGL_PIXEL_FORMAT_RGBA_8888) return;
    const int64_t ux=int64_t(sx)-dx, uy=int64_t(sy)-dy;
    const int x0=bounded(std::max<int64_t>(dx,-ux),leftEdge,rightEdge);
    const int y0=bounded(std::max<int64_t>(dy,-uy),topEdge,bottomEdge);
    const int x1=bounded(std::min<int64_t>(int64_t(dx)+w,int64_t(s->width)-ux),x0,rightEdge);
    const int y1=bounded(std::min<int64_t>(int64_t(dy)+h,int64_t(s->height)-uy),y0,bottomEdge);
    if (x0>=x1 || y0>=y1) return;
    for (int y=y0;y<y1;++y) {
        const size_t index=size_t(uy+y)*s->stride+size_t(ux+x0);
        const unsigned char* src=s->data+index*(mask?1:4);
        unsigned char* dst=pixelAt(x0,y);
        if (rgbx) {
            memcpy(dst,src,size_t(x1-x0)*4);
        } else if (mask) {
            for (int x=x0;x<x1;++x,dst+=4,++src) {
                Ink c=ink;
                c.a=static_cast<unsigned char>((unsigned(*src)*ink.a+127u)/255u);
                paint(dst,c);
            }
        } else {
            for (int x=x0;x<x1;++x,dst+=4,src+=4) {
                Ink c;
                memcpy(&c,src,4);
                paint(dst,c);
            }
        }
    }
}
"""

_START = r"""
    if (gr_draw->width!=1080 || gr_draw->height!=2340 || gr_draw->pixel_bytes!=4 ||
        gr_draw->row_bytes!=4320 || !gr_draw->data || gr_draw->format!=GGL_PIXEL_FORMAT_RGBA_8888) {
        gr_backend->exit(gr_backend);
        return -1;
    }
    get_memory_surface(&gr_mem_surface);
    gr_noclip();
    fprintf(stderr,"PDX528 CPU renderer\n");
"""

_SCALE = r"""
// PDX256 R5.28, 2026-12-20. The image source is retained on failure.
// Sample around pixel centres and interpolate colour weighted by coverage.
int res_scale_surface(gr_surface source,gr_surface* destination,float scale_w,float scale_h) {
    if (!destination) return -1;
    *destination=nullptr;
    const auto* s=static_cast<const GGLSurface*>(source);
    if (!s || s->version!=sizeof(*s) || !s->data || !s->width || !s->height ||
        s->width>4096 || s->height>4096 || s->stride<int(s->width) || s->stride>4096 ||
        (s->format!=GGL_PIXEL_FORMAT_RGBA_8888 && s->format!=GGL_PIXEL_FORMAT_RGBX_8888)) return -1;
    const float fx=s->width*scale_w, fy=s->height*scale_h;
    if (!(fx>=1 && fx<=4096 && fy>=1 && fy<=4096)) return -1;
    const unsigned w=static_cast<unsigned>(fx), h=static_cast<unsigned>(fy);
    if (w==s->width && h==s->height) { *destination=source; return 0; }
    GGLSurface* d=init_display_surface(w,h);
    if (!d) return -1;
    d->format=s->format;
    auto position=[](unsigned i,unsigned from,unsigned to) {
        const int n=int(((2*i+1)*from*128u)/to)-128;
        const int hi=int((from-1)*256u);
        return unsigned(n<0?0:n>hi?hi:n);
    };
    for (unsigned y=0;y<h;++y) {
        const unsigned vy=position(y,s->height,h), y0=vy>>8, ty=vy&255;
        const unsigned y1=y0+unsigned(y0+1<s->height);
        const unsigned char* a=s->data+size_t(y0)*s->stride*4;
        const unsigned char* b=s->data+size_t(y1)*s->stride*4;
        for (unsigned x=0;x<w;++x) {
            const unsigned vx=position(x,s->width,w), x0=vx>>8, tx=vx&255;
            const unsigned x1=x0+unsigned(x0+1<s->width);
            const unsigned char* p[4]={a+x0*4,a+x1*4,b+x0*4,b+x1*4};
            unsigned weights[4]={(256-tx)*(256-ty),tx*(256-ty),(256-tx)*ty,tx*ty};
            unsigned alpha=0;
            for (unsigned i=0;i<4;++i) {
                weights[i]*=(s->format==GGL_PIXEL_FORMAT_RGBX_8888?255u:p[i][3]);
                alpha+=weights[i];
            }
            unsigned char* out=d->data+(size_t(y)*w+x)*4;
            for (unsigned c=0;c<3;++c) {
                unsigned sum=0;
                for (unsigned i=0;i<4;++i) sum+=weights[i]*p[i][c];
                out[c]=alpha ? static_cast<unsigned char>((sum+alpha/2)/alpha):0;
            }
            out[3]=static_cast<unsigned char>((alpha+32768u)>>16);
        }
    }
    *destination=d;
    res_free_surface(source);
    return 0;
}
"""

_GLYPH = r"""
    // Clip the glyph's actual bitmap including negative bearings and descenders.
    if (!dest || !dest->data || !glyph || dest->width>16384 || dest->height>4096 ||
        dest->stride<int(dest->width) || dest->stride>16384) return -1;
    const auto& bm=glyph->bitmap;
    if (bm.pixel_mode!=FT_PIXEL_MODE_GRAY || !bm.buffer || bm.width>16384 || bm.rows>4096 ||
        bm.pitch<int(bm.width) || bm.pitch>16384) return -1;
    const int64_t x=int64_t(offX)+glyph->left;
    const int64_t y=int64_t(offY)+base-glyph->top;
    const int64_t left=std::max<int64_t>(0,-x), top=std::max<int64_t>(0,-y);
    const int64_t right=std::min<int64_t>(bm.width,int64_t(dest->width)-x);
    const int64_t bottom=std::min<int64_t>(bm.rows,int64_t(dest->height)-y);
    if (left>=right || top>=bottom) return 0;
    for (int64_t row=top;row<bottom;++row)
        memcpy(dest->data+size_t(y+row)*dest->stride+size_t(x+left),
               bm.buffer+size_t(row)*bm.pitch+size_t(left),size_t(right-left));
    return 0;
"""

def replace(s, a, b):
    if s.count(a)!=1:
        raise ValueError('Unexpected CPU drawing anchor')
    return s.replace(a,b)


def compose(root):
    stage = base.build_overlay(root)
    text = stage[GR].decode()
    text = base._between(text, 'static unsigned char gr_current_r', 'int gr_textEx_scaleW(', _STATE+'\n')
    text = base._between(text, 'void gr_clip(', 'unsigned int gr_get_width(', _DRAW+'\n')
    text = replace(text, '    gr_context->colorBuffer(gr_context, &gr_mem_surface);', '')
    text = base._between(text, '    // Set up pixelflinger', '    gr_flip();\n    gr_flip();', _START)
    text = replace(text, '    GGLContext *gl = gr_context;', '    void* gl = nullptr;')
    text = replace(text,'    // On double buffered back ends, when we flip, we need to tell\n    // pixel flinger to draw to the other buffer\n','')
    text = replace(text,'    ms->data = (GGLubyte*)malloc(ms->stride * ms->height * gr_draw->pixel_bytes);',
                   '    ms->data = (GGLubyte*)malloc(ms->stride * ms->height * gr_draw->pixel_bytes);\n    if (!ms->data) { free(ms); return -1; }')
    text = replace(text,'    memcpy(ms->data, gr_mem_surface.data, gr_draw->width * gr_draw->height * gr_draw->pixel_bytes / 8);',
                   '    memcpy(ms->data, gr_mem_surface.data, size_t(gr_draw->row_bytes) * gr_draw->height);')
    text = replace(text,'    write(fd, gr_mem_surface.data, gr_draw->width * gr_draw->height * gr_draw->pixel_bytes / 8);',
                   '    (void)fd; // No frame export in this trial.')
    resource = base._pinned(root, RES, SOURCE_HASHES[RES])
    resource = resource[:resource.index('// Scale image function')] + _SCALE
    font = base._pinned(root, TT, SOURCE_HASHES[TT])
    font = replace(font, 'GGLContext *gl = (GGLContext *)context;', '(void)context; // PDX256 R5.28, 2026-12-20. Alpha masks use gr_blit.')
    font = base._between(font, '\tif (gr_rotation != 0) {\n\t\tgl->bindTexture', '\tif (gr_rotation != 0)\n\t\tfree(string_surface_rotated.data);',
                         '\tgr_blit(gr_rotation ? &string_surface_rotated : &e->surface, 0, 0, r_disp-l_disp, b_disp-t_disp, l_disp, t_disp);\n')
    i=font.index('\n',font.index('int twrpTruetype::gr_ttf_copy_glyph_to_surface('))
    font=font[:i]+_GLYPH+font[font.index('\n}',i):]
    font=replace(font,'data = (uint8_t *)malloc(total_w*height);\n    memset(data, 0, total_w*height);\tx = 0;',
        'if (total_w<0 || total_w>16384 || height<1 || height>4096) { delete [] char_idxs; return -1; }\n'
        '    data = (uint8_t *)calloc(total_w ? size_t(total_w) : 1u, size_t(height));\n'
        '    if (!data) { delete [] char_idxs; return -1; }\n    x = 0;')
    # Keep the map lookup key alive through erase and avoid a leaked strdup.
    font=replace(font, 'key->path = strdup(filename);', 'key->path = fontFileName;')
    font=replace(font, '\t\tdelete d->key;', '\t\tfont_data.fonts.erase(*d->key);\n\t\tdelete d->key;')
    font=replace(font, '\t\tTrueTypeFontMap::iterator trueTypeFontIt = font_data.fonts.find(*(d->key));\n', '')
    font=replace(font, '\t\tfont_data.fonts.erase(trueTypeFontIt);\n', '')
    stage.update({GR:text.encode(), RES:resource.encode(), TT:font.encode()})
    return stage


def build_overlay(root):
    edits=compose(root)
    if {name:hashlib.sha256(blob).hexdigest() for name,blob in edits.items()} != OVERLAY_HASHES:
        raise ValueError('Unexpected R5.28 CPU overlay')
    if any(token in blob for blob in edits.values() for token in (b'gglInit(',b'gglUninit(',b'gl->',b'PROT_EXEC')):
        raise ValueError('Unexpected drawing path')
    return edits
