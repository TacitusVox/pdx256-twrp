# SPDX-License-Identifier: GPL-2.0-only
"""Optional R5.20 PC-only compatibility inventory for a future stock GUI build.
Read fixed local build inputs. Never run Ninja or compile, load or execute them.
The new JSON report contains fixed labels, aggregate results and hashes only.
"""
from pathlib import Path
import contextlib
import hashlib
import json
import os
import stat
import tempfile

M = 1 << 20
OUT = 'out-pdx256-twrp/'
PRODUCT = OUT+'target/product/pdx256/'
OBJ = PRODUCT+'obj/'
GUI = OBJ+'STATIC_LIBRARIES/libguitwrp_intermediates/libguitwrp.a'
EXE = OBJ+'EXECUTABLES/recovery_intermediates/'
LINK = EXE+'LINKED/recovery'
IMAGE = PRODUCT+'recovery.img'
BUILD = OUT+'build-twrp_pdx256.ninja'
SOURCE = 'bootable/recovery/'
REFERENCE = {
    GUI: '3f508f8d5105e64ae6aed6e9577bfe89d076fdf6930f82b479fdf059c8e05b03',
    IMAGE: '519652ac8795e98262f2fe22a3be04ff70d95673f415142b32829ab17a401eb3',
    SOURCE+'partitionmanager.cpp':'d50a547e2d88a49d6d40d13d4d40cc3a7c919af1c06707b2c70766669e5831bb',
    SOURCE+'twrp-functions.cpp':'784d79045db13cb503e944e58f2f34dc9e27a64ea880885da04a7b6f0a310466',
    SOURCE+'bootloader_message/bootloader_message.cpp':'d93d6e553482447b1aaf531787327f4e2c794b5f2bafc557a0f191a092f98046',
    SOURCE+'twrp.cpp':'c436589719d2880a37ec93a372aea69503aa3f606082572e769c80fc0ac3155f',
    SOURCE+'data.cpp':'8a7a418ff03beef7b30a59d93f8ee4f2da0f2330953ab01a8fb2311e916910e3',
    SOURCE+'startupArgs.cpp':'1c03618ea64ee99e90438ad296b02f5e3106258e3495a02ece37b686b3a4851a',
    SOURCE+'gui/Android.bp':'a418f6f704c851d23452b83cca507d3465890bcd159709c3b0c88fbd59a2a711',
    SOURCE+'gui/action.cpp':'d9bed1c1fe8ea2a2bcad895bcb83a108a74697146a184e395222e05a495bf223',
    SOURCE+'gui/button.cpp':'08f6c8dedeb29e60c729a81de6410a415f1cf4e21b6bd8c86ceb41c382ef1bed',
    SOURCE+'gui/image.cpp':'11d2b6fdd5d08b407db316cb014f6a3bc5b05baab948421697191cd724ba4448',
    SOURCE+'gui/pages.cpp':'97ffdbb403bdeeedb4162b917fe05fb5601d616c1d190588a71821145f71ae52',
    SOURCE+'gui/resources.cpp':'bbebbd3efaab14b5b16873a9f9585fab15434b49793b13151f468d8d75577659',
    SOURCE+'gui/text.cpp':'809e765bc876233eff69ca512152b4ba76046d81c8be33b7169eca014023919f',
    SOURCE+'gui/gui.hpp':'dd01d10ea24a1dff8838fd9cee84e119f2357dc8454837f65979eb507841c0f7',
    SOURCE+'gui/objects.hpp':'a135fb62e34eb7c5326025e189c004ae28312b40584b1a49ce2ad735015819d0',
    SOURCE+'gui/pages.hpp':'ed02c15af7d69c60bb00d46fc7a8610a21aada311b8f745bf1e6dc50397d2953',
    SOURCE+'gui/rapidxml.hpp':'3d86952b214d4052b718e82cb7bb4d7a917b5ad6542ce1b1d7e9dd402bdacc15',
    SOURCE+'gui/resources.hpp':'2dfe4b3a4a2f892f4f40b94833447342437a4f46df21b9ddfb1e356495a2f4f3',
    SOURCE+'gui/fill.cpp':'abc99a16847df6bb568813b40339e6871dd8859787737ce6f600bfa7297cf87c',
    SOURCE+'gui/gui.cpp':'e870ec3d3854669e28203597b2830a22c9f5977ddda7bb69193c1f6e8c199a9b',
    SOURCE+'gui/object.cpp':'afd5c5d4c158d20c190590e045342ee93e912b73d898c8a78c243170bc7ea657',
    SOURCE+'gui/include/gui/placement.h':'4c59ef53b2cfe0abae55da207ed5bdbc7515a97ad461f54271c53fb37d916997',
}
INSPECT = {
    **{p: 2*M for p in REFERENCE},
    GUI: 24*M, IMAGE: 100*M, LINK: 96*M,
    OUT+'combined-twrp_pdx256.ninja': M,
    **{EXE+p+'.o': 24*M for p in ('twrp','startupArgs','data','partitionmanager','twrp-functions','openrecoveryscript')},
    **{SOURCE+p: 2*M for p in ('Android.mk','partitions.hpp','data.hpp','tw_atomic.hpp','gui/blanktimer.hpp','gui/partitionlist.cpp',
                              'gui/fileselector.cpp','gui/terminal.cpp','gui/checkbox.cpp','gui/scrolllist.cpp',
                              'gui/listbox.cpp','gui/keyboard.cpp','gui/input.cpp','gui/textbox.cpp','gui/slidervalue.cpp')},
}
LINK_NAMES = ('libguitwrp.a','libminuitwrp.so','libaosprecovery.so','libbootloader_message.so','libziparchive.so',
              'libselinux.so','libc++.so','twrp.o','startupArgs.o','partitionmanager.o','openrecoveryscript.o','data.o')
FIXED = os.O_CLOEXEC | os.O_NOFOLLOW | os.O_RDONLY

@contextlib.contextmanager
def _file(tree, name, bound):
    """Never follow symlinks in either the tree or its fixed members."""
    with contextlib.ExitStack() as stack:
        fd = os.open(tree, FIXED | os.O_DIRECTORY)
        stack.callback(os.close, fd)
        parts = Path(name).parts
        if not parts or Path(name).is_absolute() or '..' in parts:
            raise ValueError('invalid_input')
        for segment in parts[:-1]:
            fd = os.open(segment, FIXED | os.O_DIRECTORY, dir_fd=fd)
            stack.callback(os.close, fd)
        file = stack.enter_context(os.fdopen(os.open(parts[-1], FIXED | os.O_NONBLOCK, dir_fd=fd), 'rb'))
        before = os.fstat(file.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= bound:
            raise ValueError('unexpected_input')
        yield file
        after = os.fstat(file.fileno())
        if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (before.st_size, before.st_mtime_ns, before.st_ctime_ns):
            raise ValueError('input_changed')

def _inspect(tree, name):
    try:
        with _file(tree, name, INSPECT[name]) as f:
            h = hashlib.sha256()
            count = 0
            while part := f.read(M):
                count += len(part)
                if count > INSPECT[name]:
                    raise ValueError('too_large')
                h.update(part)
            digest = h.hexdigest()
        result = 'uncompared' if name not in REFERENCE else ('matched' if REFERENCE[name]==digest else 'different')
        return dict(status=result, size=count, sha256=digest)
    except FileNotFoundError:
        return dict(status='missing')
    except (OSError, ValueError):
        return dict(status='unavailable')

def _edge(tree):
    # Read only enough of the build graph to find the exact output edge. The
    # operator's previously observed Ninja file uses unescaped paths for this edge.
    try:
        with _file(tree, BUILD, 768*M) as f:
            target = b'build '+LINK.encode()+b':'
            found = None
            used = 0
            while row := f.readline(8*M):
                used += len(row)
                if used > 768*M or len(row) == 8*M:
                    raise ValueError('ninja_line_limit')
                if not row.startswith(target):
                    continue
                if found is not None:
                    raise ValueError('ambiguous_link_edge')
                while row.rstrip().endswith(b'$'):
                    part = f.readline(M)
                    if not part or len(part)==M or len(row)+len(part)>8*M:
                        raise ValueError('continuation')
                    row = row.rstrip()[:-1]+part.lstrip()
                fields = row[len(target):].split()
                if len(fields)<2:
                    raise ValueError('malformed_link_edge')
                basenames = {p.rsplit(b'/',1)[-1] for p in fields[1:]}
                found = dict(status='seen',sha256=hashlib.sha256(row).hexdigest(),
                             inputs={n:n.encode() in basenames for n in LINK_NAMES},
                             objects=sum(n.endswith(b'.o') for n in basenames),
                             archives=sum(n.endswith(b'.a') for n in basenames))
        return found or dict(status='absent')
    except FileNotFoundError:
        return dict(status='missing')
    except (OSError,ValueError):
        return dict(status='unavailable')

def collect(tree):
    records={name:_inspect(tree,name) for name in sorted(INSPECT)}
    edge=_edge(tree)
    refs=all(records[name]['status']=='matched' for name in REFERENCE)
    critical=all(records[name]['status']=='uncompared' for name in (EXE+'twrp.o',LINK))
    linked=edge['status']=='seen' and edge['inputs']['libguitwrp.a'] and edge['inputs']['twrp.o']
    return dict(schema='r520-gui-inputs-v1', reference_count=len(REFERENCE),
                matched_count=sum(records[p]['status']=='matched' for p in REFERENCE),
                reference_match=refs, baseline_inputs_present=critical and linked and refs,
                archive=records[GUI]['status'],files=records,link_edge=edge)

def run(root):
    root=Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Expected the existing xperia-265 project directory')
    print('PC only | Reading fixed R5.1f build inputs. No build, phone or root needed.',flush=True)
    d=collect(root/'twrp-14.1')
    p=Path(tempfile.mkdtemp(dir=root,prefix='pdx256-r520-gui-'))/'gui-inputs.json'
    with p.open('x',encoding='ascii') as out:
        os.fchmod(out.fileno(),0o600)
        json.dump(d,out,sort_keys=True,indent=2)
        out.write('\n')
    print('GUI archive |',d['archive'],'| source and build reference matches',d['matched_count'],'/',d['reference_count'])
    print('Recovery link edge |',d['link_edge']['status'])
    print('Reference inputs present' if d['baseline_inputs_present'] else 'Input differences or missing files. Keep the current build intact.')
    print('This optional inventory cannot certify a build or authorize an install.')
    print('Review before sharing |',p)
    return 0 if d['baseline_inputs_present'] else 2

if __name__=='__main__':
    raise SystemExit(run(Path.home()/'xperia-265'))
