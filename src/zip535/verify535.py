#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the signed RAM package, the native updater and optionally TeamWin.

The verifier uses the host adapters in zip533/verify533.py. The host C++
program is compiled from the actual updater source. ARM64 code never runs.
"""
from pathlib import Path
import io, os, subprocess, sys, tempfile, zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zip533 import verify533 as baseline
import zip535 as z

def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)

def signature(work, raw, certs, source):
    with zipfile.ZipFile(io.BytesIO(certs)) as archive:
        pem = work/z.CERT
        pem.write_bytes(archive.read(z.CERT))
    baseline.verify_cms(raw, work, pem)
    print('PASS | Android whole-file CMS verification against the R5.35 certificate')
    if source is None:
        return
    # Build the original verifier and exercise its previous baseline first.
    # Its existing runner takes exactly two input archives per call.
    old = baseline.certificate(work)
    baseline.verify_teamwin(source, work, old)
    demo = work/'pdx535.zip'
    demo.write_bytes(raw)
    def verify(key):
        proc = subprocess.run([work/'verifier', key, demo, demo], capture_output=True, timeout=20)
        return proc.returncode
    check(verify(pem) == 0, 'TeamWin verification did not pass')
    check(verify(old) == 4, 'Unexpected result for an unrelated certificate')
    offset = 30 + len(z.NAME)
    demo.write_bytes(raw[:offset] + bytes([raw[offset] ^ 1]) + raw[offset+1:])
    check(verify(pem) == 4, 'Unexpected result for an altered package')
    print('PASS | TeamWin accepted R5.35 and rejected an unrelated certificate and a changed package')

def host(work, raw):
    exe = work/'hostcheck'
    subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2', '-no-pie',
                    '-D_FORTIFY_SOURCE=2', '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    z.HERE/'update535.cpp', '-lz', '-o', exe], check=True, timeout=60)
    case = work/'input'
    case.mkdir()
    file = case/'demo zip with spaces.zip'
    count = 0
    def snapshot():
        return {p.name:(p.read_bytes(), p.stat().st_mtime_ns) for p in case.iterdir()}
    def invoke(status, *argv):
        nonlocal count
        count += 1
        before = snapshot()
        reader, writer = os.pipe()
        args = argv or ('3','FD',str(file))
        args = [str(writer) if x=='FD' else x for x in args]
        try:
            try:
                proc = subprocess.run([exe,*args], cwd=case, pass_fds=(writer,), capture_output=True,
                                      timeout=5, env={**os.environ, 'ASAN_OPTIONS':'detect_leaks=0'})
            finally:
                os.close(writer)
            message = os.read(reader, 4096)
        finally:
            os.close(reader)
        check(proc.returncode==status and not proc.stdout and not proc.stderr,
              (count, status, proc.returncode, proc.stderr[:200]))
        check(message == (b'ui_print PDX535 PASS\nui_print\n' if not status else b''), (count, message))
        check(before == snapshot(), ('file change', count))
    file.write_bytes(raw)
    invoke(0)
    invoke(0)
    invoke(2, '4', 'FD', str(file))
    invoke(2, '3', 'FD', file.name)
    invoke(2, '3', 'FD')
    invoke(2, '3', 'FD', str(file), 'retry')
    for fd in ('1', '2', '0', '-1', '00', '2147483648', '01', '1e2', '999', ''):
        invoke(2, '3', fd, str(file))
    with (case/'no_pipe').open('wb') as out:
        proc = subprocess.run([exe,'3',str(out.fileno()),file], pass_fds=(out.fileno(),), timeout=5,
                              env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
    check(proc.returncode == 2 and (case/'no_pipe').read_bytes() == b'', 'Regular file used as pipe')
    count += 1
    for offset in (0,4,6,8,14,18,22,26,28,30,30+len(z.NAME),30+len(z.NAME)+len(z.PAYLOAD)):
        file.write_bytes(raw[:offset] + bytes([raw[offset] ^ 1]) + raw[offset+1:])
        invoke(4)
    file.write_bytes(raw[:40])
    invoke(4)
    file.unlink()
    invoke(3)
    print('PASS |',count,'host updater cases including status channel, path, payload and no file changes')

def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='pdx535-') as td:
        work = Path(td)
        raw,certs = z.package()
        signature(work, raw, certs, Path(sys.argv[1]) if len(sys.argv) > 1 else None)
        host(work, raw)

if __name__ == '__main__':
    main()
