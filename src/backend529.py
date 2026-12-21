# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate R5.29's one-shot read-only path for the TeamWin GUI process.

Prepend this unit to twrp.cpp. It uses the same verified maps, read-only
mount code and bounded snapshots as R5.25. The separate TeamWin overlay
implements twCatalog and twTrial. No substitute dispatcher is included.
"""
from hashlib import sha256
from pathlib import Path
import re

_NATIVE = Path(__file__).resolve().parent / "native"
_PINS = {
    "directory.h": "876950a39a895cf08635d06c48a90bc92f67562e040518e3b5ce09b396e83d1f",
    "browse.h": "51f6ed576c73741ebf81f48ca0fad4d7008a84c6cf56a697102cb17896984713",
    "inventory.h": "8f1dd0bbded1dd2063c733562116a68fcdfddb17075e7f5c0d3335df81b7a26c",
    "lp.h": "c846fc663c285c3484c6609623ce7340d373af47321cf216e7af70ddb40c7884",
    "dm523.h": "cd9db8b878aec84f068787c6e018006d4f5ee1ed310f028cd548f9f399930388",
    "mount523.h": "f7f442f913f3212986d2df15f4d3a166d17534707531761deb244f3176a15edb",
    "twmanager.h": "909a42fada1f681a5b7805f520e3347ac4851e308a82fc0bc3e2693bbc2ad48d",
    "twfiles.h": "bfc63eb0ed8381f8aefc780acf813de6e63e2dd46ae8df4c3fe3942949fc0b6f",
    "sha-256.h": "c2173d83813a0c29fcc3345ce489766efeadee6a52ca927ecd0f917a120df9fb",
    "lp_sha.inc": "7a74437adc78576b8faff060f9573ba88a6da798914f45d263c75b149add3d27",
    "lp.cpp": "249c56cd9e9bec6aaee15a2926d5b4f8718045fd961de60a4584f6bdb591a164",
    "twfiles.cpp": "ab8d51658d3e789f9e3f8f606b61fac341326a533d2f4a5c03fd26256b62582d",
    "ext4.cpp": "1b9f58efe5b8568407e1132f563c196cbdcacd818e407294e068ec284638cfa0",
    "erofs.cpp": "1fbd0e38c6b09aafe07cd9991a57fe0a07c55e4918f4853824218262c65caa8a",
    "browse.cpp": "6a82440fb5807e479a4771ec78ba46f04907d27235c34779d0fbf38e28ed7644",
    "dm523.cpp": "63e624097c228af4ee03af00d4cfe4c9151ba25678532c32a0e8b00ff1d82748",
    "mount523.cpp": "5c02561b36d901ebf5882e3451d5b3ac2fea468896fdc41a4de070ba450503cc",
    "inventory.cpp": "c428d7432bb1c48b1aa31c79aca9b50473dac0be78a8a915265c651ffaa10537",
}

_API = r'''
// R5.29 controls expose labels and counts only after every filesystem has
// been compared and released. There are no mount device or path arguments.
unsigned pdx529_run() noexcept;
unsigned pdx529_count(unsigned part, bool child) noexcept;
bool pdx529_clipped(unsigned part, bool child) noexcept;
const char* pdx529_name(unsigned part, bool child, unsigned row) noexcept;
const char* pdx529_folder(unsigned part) noexcept;
'''

_START = r'''
// SPDX-License-Identifier: GPL-3.0-or-later
// Integrated read-only manager and bounded directory snapshots, 2026-12-20.
// Embedded components retain their original notices and licenses.
#include <atomic>
#include <time.h>
#include <stdint.h>
#include <string.h>
'''

_END = r'''
namespace pdx {
namespace pdx529_detail {
constexpr unsigned waiting = 0, busy = 1, ok = 7000;
static_assert(std::atomic<unsigned>::is_always_lock_free);
std::atomic<unsigned> state{waiting};
char directories[7][23]{};
bool inTime(const timespec& now) noexcept {
    // Device boot precedes both service timers. Never start an additional
    // mapping later than 45s of uptime. A cleanup is never time-gated.
    return now.tv_sec >= 0 && now.tv_sec < 45 && now.tv_nsec >= 0 &&
           now.tv_nsec < 1000000000L;
}
bool eligible() noexcept {
    constexpr char exe[] = "/system/bin/pdx526-preview";
    char path[sizeof(exe)]{};
    return getuid()==0 && geteuid()==0 && getppid()>1 &&
           readlink("/proc/self/exe",path,sizeof(path))==ssize_t(sizeof(exe)-1) &&
           !memcmp(exe,path,sizeof(exe));
}
bool exposed(unsigned part) noexcept {
    if (part>=7 || state.load(std::memory_order_acquire)!=ok) return false;
    static std::atomic_flag sent = ATOMIC_FLAG_INIT;
    if (!sent.test_and_set(std::memory_order_relaxed)) {
        const int old=errno;
        (void)!write(STDERR_FILENO, "\nPDX52A5\n", 9);
        errno=old;
    }
    return true;
}
unsigned finishScan(const Readout& r) noexcept {
    if (r.error) return r.error<=19 ? 10000U+r.error : 210U;
    if (r.stopped) {
        if (r.passed>=7 || r.stopped>24 || r.detail>9 ||
            r.code!=1000*r.passed+10*r.stopped+r.detail) return 210U;
        return r.code;
    }
    if (r.code!=ok || r.passed!=7 || r.detail || r.roots!=7 || r.children!=7)
        return 210U;
    for (unsigned i=0; i<7; ++i) {
        auto& d=r.dirs[i];
        if (r.fs[i]!=2 || d.level!=2 || !d.child[0] ||
            !memchr(d.child,0,sizeof(d.child))) return 210U;
        static_assert(sizeof(directories[i])==sizeof(d.child));
        memcpy(directories[i],d.child,sizeof(d.child));
    }
    if (!twSealFiles()) return 210U;
    for (unsigned i=0; i<7; ++i) {
        for (unsigned dir=0; dir<2; ++dir) {
            const unsigned n=dir ? r.dirs[i].childCount : r.dirs[i].rootCount;
            if (twCount(i,bool(dir))!=(n>128 ? 128U : n) ||
                twClipped(i,bool(dir))!=(n>128)) return 210U;
        }
    }
    return ok;
}
} // namespace pdx529_detail
bool mountWindow() noexcept {
    timespec now{};
    return clock_gettime(CLOCK_BOOTTIME,&now)==0 && pdx529_detail::inTime(now);
}
} // namespace pdx

unsigned pdx529_run() noexcept {
    namespace m=pdx::pdx529_detail;
    unsigned prev=m::waiting;
    if (!m::state.compare_exchange_strong(prev,m::busy))
        return prev==m::busy ? 210U : prev;
    unsigned result=210U;
    if (m::eligible()) {
        result=230U;
        if (pdx::mountWindow()) {
            pdx::twResetFiles();
            int old=errno;
            (void)!write(STDERR_FILENO, "\nPDX52A1\n", 9);
            errno=old;
            const auto snapshot=pdx::survey();
            old=errno;
            (void)!write(STDERR_FILENO, "\nPDX52A4\n", 9);
            errno=old;
            result=m::finishScan(snapshot);
            if (result!=m::ok) pdx::twResetFiles();
        }
    }
    m::state.store(result,std::memory_order_release);
    return result;
}
unsigned pdx529_count(unsigned part, bool child) noexcept {
    return pdx::pdx529_detail::exposed(part) ? pdx::twCount(part,child) : 0U;
}
bool pdx529_clipped(unsigned part, bool child) noexcept {
    return pdx::pdx529_detail::exposed(part) && pdx::twClipped(part,child);
}
const char* pdx529_name(unsigned part, bool child, unsigned row) noexcept {
    return row<pdx529_count(part,child) ? pdx::twName(part,child,row) : nullptr;
}
const char* pdx529_folder(unsigned part) noexcept {
    namespace m=pdx::pdx529_detail;
    return m::exposed(part) ? m::directories[part] : nullptr;
}
'''

# Only internal identifiers shared by different files in this translation
# unit need disambiguation. Isolate the SHA implementation's C symbol names.
_RENAME = {
    "dm523.cpp": ("allowed",),
    "inventory.cpp": ("block",),
    "erofs.cpp": ("le16", "le32", "block"),
}
_SHA = ("calc_sha_256", "sha_256_init", "sha_256_write", "sha_256_close", "Sha_256",
        "right_rot", "consume_chunk", "SHA_256_H", "SIZE_OF_SHA_256_CHUNK",
        "SIZE_OF_SHA_256_HASH", "TOTAL_LEN_LEN")


_TOKENS = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\]|\\.)*"|[a-zA-Z_]\w*', re.S)


def _part(name):
    source = _NATIVE / name
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 1 << 17:
        raise ValueError("R5.29 missing native input " + name)
    data = source.read_bytes()
    if sha256(data).hexdigest() != _PINS[name]:
        raise ValueError("R5.29 changed native input " + name)
    s = data.decode("utf-8").replace("#pragma once\n","")
    rename = {token:'pdx529_'+name.split('.')[0]+'_'+token
              for token in _RENAME.get(name, ())}
    if name in ("sha-256.h", "lp_sha.inc", "lp.cpp"):
        rename.update({token:'pdx529_'+token for token in _SHA})
    # Match comments and literals as whole tokens before looking up names.
    # In particular, the path /dev/block/by-name/super contains "block".
    if rename:
        s = _TOKENS.sub(lambda m: rename.get(m[0],m[0]), s)
    return s


def generate():
    ready = set()
    parts = [_START, _API]
    for name in _PINS:
        s = _part(name)
        if name == 'mount523.cpp':
            # The new readout is carried in memory only. No kmsg writer.
            s = s.replace('#include "trace515.h"', '')
            s = s.replace('    else note("pm_list");', '')
            s = s.replace('    note(err.stage==19||err.stage==20||err.stage==24?"pm_cleanup":err.stage?"pm_stop":"pm_pass");','')
            for target, number in (("if(!twCatalog())", 2), ("const bool ok=step.run();", 3)):
                if s.count(target)!=1:
                    raise ValueError('R5.29 unexpected mount instrument point')
                probe = r'{ const int old=errno; (void)!write(STDERR_FILENO, "\nPDX52A%d\n", 9); errno=old; }' % number
                s = s.replace(target,probe+'\n    '+target)
            if 'note(' in s:
                raise ValueError('R5.29 unexpected mount diagnostics')
        def header(match):
            if match[1] not in ready:
                raise ValueError('R5.29 native dependency order')
            return ''
        s = re.sub(r'^#include "([^"]+)"[^\n]*', header, s, flags=re.M)
        parts.append('// native/'+name+'\n'+s)
        ready.add(name)
    parts.append(_END)
    body = '\n'.join(parts)
    if body.count('"/dev/block/by-name/super"') != 1:
        raise ValueError('R5.29 source device mismatch')
    return body
