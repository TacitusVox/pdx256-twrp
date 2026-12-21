# SPDX-License-Identifier: GPL-2.0-only
"""Optional independent reproduction from the unpacked kit on Linux.

    python3 -IB policy/verify535.py
    python3 -IB policy/verify535.py /path/to/R5.24/recovery/sepolicy

The first form uses the existing PC viewer under ~/xperia-265. This developer
check requires cc, libsepol development headers and libsepol.a. The actual
image builder and its PC tests require none of these. No phone, host SELinux
interface or saved policy output. Only the two local C helpers are compiled,
run in separate processes and removed with their private temporary directory.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import sd535 as p


def require(ok, why):
    if not ok:
        raise SystemExit('FAIL | ' + why)


def command(args, data=b''):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE,
                          check=True, timeout=60).stdout


def rows(blob):
    # Exact v30 Android unconditional avtab in the SHA-256-pinned pair.
    n, = struct.unpack_from('<I', blob, 134366)
    require(n in (35948, 35950), 'unexpected count')
    i = 134370
    result = Counter()
    for _ in range(n):
        flags, = struct.unpack_from('<H', blob, i+6)
        length = 42 if flags & 0x700 else 12
        result[blob[i:i+length]] += 1
        i += length
    require(i == 583884 + 12*(n-35947), 'unexpected avtab end')
    return result


def render(checker, blob):
    first, text = command([checker], blob).split(b'\n',1)
    return tuple(int(a,16) for a in first.split()), text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', nargs='?', type=Path)
    parser.add_argument('--include', type=Path)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    if args.original:
        require(args.original.is_file() and args.original.stat().st_size == 688310,
                'expected R5.24 recovery sepolicy file')
        old = args.original.read_bytes()
    else:
        import image515
        import policy524
        old = policy524.apply(bytes(image515._base(Path.home()/'xperia-265')['sepolicy'][1]))
    new = p._policy(old)
    require(new[:134366] == old[:134366] and new[134370:583896] == old[134370:583896]
            and new[583920:] == old[583896:], 'unexpected bytes outside the count and rows')
    archive = args.archive or Path(command(['cc','-print-file-name=libsepol.a']).decode().strip())
    require(archive.is_file(), 'cc needs libsepol.a or --archive /path/to/libsepol.a')
    cc = ['cc','-std=gnu11','-O2','-Wall','-Wextra']
    if args.include:
        cc.extend(['-I',args.include])
    with tempfile.TemporaryDirectory(prefix='r535-audit-') as tmp:
        gen, check = Path(tmp)/'gen', Path(tmp)/'check'
        for name, out in [('rule535.c',gen),('check531.c',check)]:
            command([*cc,HERE/name,archive,'-o',out])
        # Desktop libsepol can change Android config bits and reorder table
        # entries during reserialization. Its output is a reference only.
        ref = command([gen], old)
        require(rows(ref) == rows(new) == rows(old) + Counter(p.ROWS), 'AV table mismatch')
        before, original_conf = render(check, old)
        after, result_conf = render(check, new)
        require(render(check, ref) == (after,result_conf), 'libsepol reference differs')
    require(b'genfscon exfat "/" u:object_r:exfat:s0' in original_conf,
            'unexpected exfat label')
    for rule in p.RULES:
        line = (rule+'\n').encode()
        require(result_conf.count(line) == 1, 'permission rule missing or duplicated')
        result_conf = result_conf.replace(line,b'',1)
    require(result_conf == original_conf, 'policy.conf changed outside the requested rules')
    require(before == (0x10,0,0,0x3df) and after == (0x10040012,0x40412,0,0x3df),
            'effective access mismatch')
    print('PASS | all other policy.conf lines and AV entries preserved')
    for rule in p.RULES:
        print('PASS |',rule)
    print('PASS | exfat directory and file permissions, read access only, mmap included')
    print('PASS | filesystem, symbolic link, block and extended ioctl rules unchanged')
    print('R5.24 SHA-256',sha256(old).hexdigest())
    print('R5.35 SHA-256',sha256(new).hexdigest())


if __name__ == '__main__':
    main()
