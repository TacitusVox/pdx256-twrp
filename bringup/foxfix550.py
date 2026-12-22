# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure edit from foxfix550.py. Other kit dependencies removed."""
from hashlib import sha256
def need(condition, label):
    if not condition:
        raise ValueError(label)
def sha(data):
    return sha256(data).hexdigest()

BASE = 'bootable/recovery/'
PM = 'partitionmanager.cpp'
PINS = {
    PM: 'b84a8750fa85c9ecfd34a7082735e48f169079dd334d852ab2253d5a51d0106c',
    'gui/nanosvg.cpp': 'dc3995ceda05ca9ef9c4c5a8491c65d063ff6605a71d1bef7d0800b56123112c',
    'gui/resources.cpp': 'd9877222084a0ffd18159da3f236984195095c6d7d4ea17e1e7f39fb88b0b3b7',
    'gui/scrolllist.cpp': '43902309f1c010325cff15db441c0cb1873b1e3e0ec33e620179c8ad2622cd54',
}
ANCHORS = {
    'gui/nanosvg.cpp': b'int res_create_svg_surface(',
    'gui/resources.cpp': b'ImageResource::ImageResource(xml_node<>* node) : Resource(node, NULL)',
    'gui/scrolllist.cpp': b'void GUIScrollList::RenderStdItem(',
}
MARKERS = {
    PM: b'PDX550 keeping block read-only flags unchanged',
    'gui/nanosvg.cpp': b'PDX550 SVG surface header 48',
    'gui/resources.cpp': b'PDX550 shape surface header 48',
    'gui/scrolllist.cpp': b'PDX550 list surface header 48',
}
START = b'void TWPartitionManager::Unlock_Block_Partitions() {\n'
END = b'\n}\n\nbool TWPartitionManager::Unmap_Super_Devices() {'
OLD = b'surface->version = sizeof(surface);'
NEW = b'surface->version = sizeof(*surface);'
STALE = b'Unable to unlock %s: %s'
ALLOC = b'surface = (GGLSurface *)malloc(sizeof(GGLSurface));'
ZERO = b'memset(surface, 0, sizeof(GGLSurface));'


def _edit(name, data):
    need(name in PINS and sha(data) == PINS[name], 'foxfix_input_digest')
    need(b'PDX550' not in data, 'foxfix_original')
    if name == PM:
        need(data.count(START) == data.count(END) == 1, 'foxfix_method')
        a = data.index(START) + len(START)
        b = data.index(END)
        method = data[a:b]
        need(method.count(b'ioctl(fd, BLKROSET, &OFF)') == 1
             and method.count(STALE) == 2 and b'"/dev/block/"' in method, 'foxfix_body')
        # Avoid changing other call sites or suppressing any unrelated errors.
        result = data[:a] + b'\tprintf("' + MARKERS[name] + b'\\n");' + data[b:]
        need(b'BLKROSET' not in result and STALE not in result, 'foxfix_unlock_readback')
    else:
        anchor = ANCHORS[name]
        need(data.count(anchor) == data.count(OLD) == 1, 'foxfix_surface_anchor')
        point = data.index(OLD)
        before = data[data.index(anchor):point]
        need(ALLOC in before and ZERO in before and before.index(ALLOC) < before.index(ZERO)
             and len(before[before.index(ZERO):]) < 64, 'foxfix_allocation')
        indent = data[data.rindex(b'\n',0,point)+1:point]
        need(indent in (b'\t', b'\t\t'), 'foxfix_indent')
        # Retained static strings avoid running a log operation on every frame.
        checks = [
            b'static_assert(sizeof(*surface) == 48, "Unexpected GGLSurface ABI");',
            b'static const char pdx550Surface[] __attribute__((used, retain)) = "'
            + MARKERS[name] + b'";',
            NEW,
        ]
        result = data.replace(OLD, (b'\n'+indent).join(checks))
        need(OLD not in result and result.count(NEW) == 1, 'foxfix_header_readback')
    need(result.count(MARKERS[name]) == 1, 'foxfix_marker')
    return result
