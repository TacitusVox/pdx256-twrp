#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild the R5.35 static updater. Signing creates a separate fixture using
a disposable key on tmpfs. Only that fixture's public certificate survives.
"""
from pathlib import Path
import argparse, io, os, subprocess, sys, tempfile, zipfile
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zip533.build533 import BIN, SCRIPT, FLAGS, archive, digest, sign

HERE = Path(__file__).resolve().parent
NAME = 'pdx256/ram.txt'
PAYLOAD = b'PDX256 R5.35\napi=3\nmode=ram\n'
COMMENT = b'# PDX256 R5.35 API 3. Native in-memory check only.\n'
CERT = 'pdx535.x509.pem'

def unsigned(binary):
    return archive([(NAME, PAYLOAD), (BIN, binary), (SCRIPT, COMMENT)], 0)

def compile_binary(ndk):
    cc = ndk.resolve()/'toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang++'
    with tempfile.TemporaryDirectory(prefix='pdx535build-') as td:
        out = Path(td)/'updater'
        subprocess.run([cc, *FLAGS, 'update535.cpp', '-lz', '-o', out], check=True, cwd=HERE)
        return out.read_bytes()

def generate(binary, dest):
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='pdx535-cert-', dir='/dev/shm') as tmp:
        d = Path(tmp)
        subprocess.run(['openssl', 'req', '-new', '-x509', '-nodes', '-sha256', '-newkey', 'rsa:2048',
                        '-days', '3650', '-keyout', 'secret', '-out', 'cert',
                        '-subj', '/CN=PDX256 R535 disposable RAM test'],
                       cwd=d, check=True, stderr=subprocess.PIPE)
        signed = sign(unsigned(binary), d)
        certs = archive([(CERT, (d/'cert').read_bytes())], 0)
    for name, data in [('pdx535.zip', signed), ('otacerts.zip', certs)]:
        with (dest/name).open('xb') as out:
            out.write(data)
        print(name, len(data), digest(data))

def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('ndk', type=Path)
    cli.add_argument('--new-fixtures', type=Path, help='Create a new test set with a different key, signature and file hashes.')
    args = cli.parse_args()
    binary = compile_binary(args.ndk)
    print('update-binary', len(binary), digest(binary))
    if args.new_fixtures:
        generate(binary, args.new_fixtures)
    else:
        from zip535 import package
        raw, _ = package()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.read(BIN) != binary:
                raise ValueError('Updater binary differs')
        print('PASS | R5.35 ARM64 updater reproduced byte for byte')

if __name__ == '__main__':
    main()
