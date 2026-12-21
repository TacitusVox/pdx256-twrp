#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the two fixed ARM64 executables. Optional signing creates a new
temporary test identity on private tmpfs. A fresh signature set needs new pins.
No phone commands. Requires Linux, NDK r27c and OpenSSL 3 for signing.
"""
from pathlib import Path
import argparse,hashlib,io,os,struct,subprocess,tempfile,zipfile

HERE=Path(__file__).resolve().parent
NAMES=('first','second')
RESULTS=(b'PDX256 R5.33\npackage=first.zip\nmethod=stored\napi=3\n',b'PDX256 R5.33\npackage=second.zip\nmethod=deflated\napi=3\n')
BIN='META-INF/com/google/android/update-binary'
SCRIPT='META-INF/com/google/android/updater-script'
COMMENT=b'# PDX256 R5.33 API 3. Native updater only. No edify commands.\n'
CERT='pdx533.x509.pem'
FLAGS='-std=c++17 -Wall -Wextra -Werror -Oz -static -nostdlib++ -fno-exceptions -fno-rtti -fstack-protector-strong -D_FORTIFY_SOURCE=2 -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,-z,max-page-size=16384 -Wl,--build-id=sha1 -s'.split()
def digest(b): return hashlib.sha256(b).hexdigest()
def require(ok):
    if not ok: raise ValueError('Unexpected R5.33 package profile')
def archive(entries,method):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',allowZip64=False) as z:
        for name,data in entries:
            e=zipfile.ZipInfo(name,(2026,12,20,0,0,0))
            e.create_system=3
            e.create_version=e.extract_version=20
            e.external_attr=(0o100755 if name==BIN else 0o100644)<<16
            z.writestr(e,data,compress_type=method,compresslevel=9)
    return out.getvalue()
def package(i,binary):
    return archive([(f'pdx256/{NAMES[i]}.txt',RESULTS[i]),(BIN,binary),(SCRIPT,COMMENT)],(0,8)[i])
def binaries(ndk):
    cc=ndk.resolve()/'toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang++'
    out=[]
    with tempfile.TemporaryDirectory(prefix='pdx533build-') as td:
        p=Path(td)/'updater'
        for i in (0,1):
            subprocess.run([cc,*FLAGS,f'-DPDX_PACKAGE={i+1}','update533.cpp','-lz','-o',p],check=True,cwd=HERE)
            out.append(p.read_bytes())
    return tuple(out)
def sign(unsigned,folder):
    require(unsigned[-22:-18]==b'PK\x05\x06' and unsigned[-2:]==b'\0\0')
    payload=unsigned[:-2]
    signature=subprocess.run(['openssl','cms','-sign','-binary','-md','sha256','-noattr',
        '-signer','cert','-inkey','secret','-outform','DER'],cwd=folder,input=payload,stdout=subprocess.PIPE,check=True).stdout
    count=len(signature)+6
    comment=signature+struct.pack('<H2sH',count,b'\xff\xff',count)
    result=payload+struct.pack('<H',count)+comment
    require(b'PK\x05\x06' not in result[-count-18:] and len(result)<768*1024)
    return result
def generate(bins,dest):
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='pdx533-identity-',dir='/dev/shm') as tmp:
        d=Path(tmp)
        subprocess.run(['openssl','req','-new','-x509','-nodes','-sha256','-newkey','rsa:2048',
            '-days','3650','-keyout','secret','-out','cert','-subj','/CN=PDX256 R533 disposable recovery test'],
            cwd=d,check=True,stderr=subprocess.PIPE)
        files=[sign(package(i,b),d) for i,b in enumerate(bins)]
        cert=archive([(CERT,(d/'cert').read_bytes())],0)
    for name,data in zip(('first.zip','second.zip','otacerts.zip'),[*files,cert]):
        with (dest/name).open('xb') as out:out.write(data)
        print(name,len(data),digest(data))
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('ndk',type=Path)
    p.add_argument('--new-fixtures',type=Path,help='Create a distinct unsigned-by-the-original-key test set in a new directory')
    a=p.parse_args()
    bins=binaries(a.ndk)
    for name,b in zip(NAMES,bins):
        print(name,'binary',len(b),digest(b))
    if a.new_fixtures: generate(bins,a.new_fixtures)
    else:
        for name,b in zip(NAMES,bins):
            with zipfile.ZipFile(HERE/(name+'.zip')) as z:
                require(z.read(BIN)==b)
        print('PASS | Two reproducible ARM64 executables')
if __name__=='__main__': main()
