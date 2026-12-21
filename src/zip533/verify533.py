#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify both trial packages on a Linux host, without executing their ARM64 binaries.

python3 -IB zip533/verify533.py [path/to/bootable/recovery/twrpinstall]
Requires g++, OpenSSL 3, zlib headers, sanitizers and writable /dev/shm.
A supplied TeamWin source directory also exercises its original signature parser,
certificate loading and whole-file verifier using OpenSSL with host adapters.
"""
from pathlib import Path
import io,os,stat,subprocess,sys,tempfile,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import zip533 as z

PINS={
 'verifier.cpp':'6adfd163dc592946651f4412bf60a9df677b149f571409086e53090526100d24',
 'include/twinstall/verifier.h':'612b8112d52112199ff65cab01a36ce59bd4b07dd0014e8f6bbed3b3b11233a2',
 'asn1_decoder.cpp':'3d4f753d73cb646a3e3d7b48cb8c56c43f6e773bbbede59177f1c72663002b2c',
 'include/private/asn1_decoder.h':'5d714a60a18a42f876607bd272d6d2a24da5b2451521963f047b73c2cd10da58',
}

def check(ok,*details):
    if not ok:raise RuntimeError(details or 'R5.33 verification failed')

def certificate(work):
    with zipfile.ZipFile(io.BytesIO(z.certs())) as ar:
        p=work/z.CERT
        p.write_bytes(ar.read(z.CERT))
        return p

def verify_cms(raw,work,cert):
    text,signature=z.signed_parts(raw)
    (work/'payload').write_bytes(text)
    p=subprocess.run(['openssl','cms','-verify','-inform','DER','-binary','-nointern',
         '-certfile',cert,'-CAfile',cert,'-purpose','any','-content',work/'payload'],
         input=signature,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
    check(p.returncode==0 and p.stdout==text,p.stderr[:150])

def verify_teamwin(path,work,cert):
    # Use Android's original verify_file(), read_pkcs7(), asn1_context and
    # LoadCertificateFromBuffer(). The adapter supplies the single public PEM
    # from the verified ZIP and file I/O in place of Android libziparchive.
    files={n:(path/n).read_bytes() for n in PINS}
    check(all(z.digest(b)==PINS[n] for n,b in files.items()))
    for n,b in files.items():
        file=work/n
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_bytes(b)
    src=files['verifier.cpp'].decode()
    src=src[:src.index('static std::vector<Certificate> IterateZipEntries')] + src[src.index('bool CheckRSAKey('):]
    src=src.replace('#include <android-base/logging.h>','').replace('#include <ziparchive/zip_archive.h>','').replace('#include "otautil/print_sha1.h"','')
    (work/'include/openssl').mkdir()
    (work/'include/openssl/ec_key.h').write_text('#include <openssl/ec.h>\n')
    (work/'fixture.cpp').write_text(r"""
#include <string>
#include <iostream>
#include <fstream>
#include <cstdlib>
#include <iterator>
#define CHECK(x) do {if (!(x)) std::abort();} while(0)
#define LOG(x) std::cerr
static const char *print_hex(const unsigned char*,size_t){return "omitted";}
""" +src+ r"""
using Buffer=std::vector<uint8_t>;
static Buffer readFile(const char* path) {
    std::ifstream in(path, std::ios::binary);
    return Buffer(std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>());
}
struct File: public VerifierInterface {
    Buffer data;
    uint64_t GetPackageSize()const override{return data.size();}
    bool ReadFullyAtOffset(uint8_t* out,uint64_t n,uint64_t s)override {
        if(s>data.size() || n>data.size()-s) return false;
        memcpy(out,data.data()+s,n);return true;
    }
    bool UpdateHashAtOffset(const std::vector<HasherUpdateCallback>& h,uint64_t s,uint64_t n)override {
        if(s>data.size() || n>data.size()-s) return false;
        for(auto& fun:h)fun(data.data()+s,n);
        return true;
    }
    void SetProgress(float)override{}
};
int main(int argc,char**argv) {
    if(argc!=4)return 1;
    std::vector<Certificate> keys;
    keys.emplace_back(0,Certificate::KEY_TYPE_RSA,nullptr,nullptr);
    if(!LoadCertificateFromBuffer(readFile(argv[1]),&keys[0]))return 2;
    if(keys[0].hash_len!=32 || keys[0].key_type!=Certificate::KEY_TYPE_RSA)return 3;
    for(int i=2;i<4;++i){
        File f; f.data=readFile(argv[i]);
        if(f.data.empty() || verify_file(&f,keys)!=VERIFY_SUCCESS)return 4;
    }
}
""")
    subprocess.run(['g++','-std=gnu++17','-Iinclude','-Wno-deprecated-declarations','fixture.cpp','asn1_decoder.cpp',
                    '-lcrypto','-o','verifier'],cwd=work,check=True,timeout=90)
    p=subprocess.run([work/'verifier',cert,z.HERE/'first.zip',z.HERE/'second.zip'],capture_output=True,timeout=20)
    check(not p.returncode,p.returncode,p.stderr[:300])
    print('PASS | TeamWin verify_file and certificate loader on both packages with host I/O and OpenSSL.')

def exercise_updater(i,raw,work,ram):
    name=z.NAMES[i]
    root=ram/'pdx533'
    root.mkdir(mode=0o700)
    p=root/(name+'.zip')
    out=root/(name+'.txt')
    src=(z.HERE/'update533.cpp').read_text()
    check(src.count('/mnt/pdx533')==2)
    src=src.replace('/mnt/pdx533',str(root)).replace('constexpr uid_t owner=0;',f'constexpr uid_t owner={os.getuid()};')
    (work/'host.cpp').write_text(src)
    exe=work/'fixture'
    subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-O2','-no-pie','-D_FORTIFY_SOURCE=2',
                    '-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    f'-DPDX_PACKAGE={i+1}','host.cpp','-lz','-o',exe],cwd=work,check=True,timeout=60)
    total=0
    def snapshot():
        return {x.name:(x.lstat().st_mode,os.readlink(x) if x.is_symlink() else x.read_bytes() if x.is_file() else None)
                for x in root.iterdir()}
    def call(status,*args):
        nonlocal total
        total+=1
        before=snapshot()
        reader,writer=os.pipe()
        all_args=list(args or ['3','FD',str(p)])
        all_args=[str(writer) if x=='FD' else x for x in all_args]
        try:
            proc=subprocess.run([exe,*all_args],pass_fds=(writer,),capture_output=True,cwd=work,timeout=5,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
        finally:os.close(writer)
        msg=os.read(reader,2048)
        os.close(reader)
        check(proc.returncode==status and not proc.stdout and not proc.stderr,total,status,proc.returncode,proc.stderr[:200])
        started=f'ui_print PDX533 {name} begin\nprogress 1.0 0\n'.encode()
        ended=f'set_progress 1.0\nui_print PDX533 {name} verified\n'.encode()
        check(msg==(b'' if status==2 else started if status else started+ended))
        if status==0:before[out.name]=(stat.S_IFREG|0o600,z.RESULTS[i])
        check(before==snapshot(),total)
    def put(data):
        p.write_bytes(data);p.chmod(0o600)
    put(raw)
    call(0);call(7)
    out.unlink()
    for fd in ('1','2','0','-1','00','2147483648','01','1e2','999',''):
        call(2,'3',fd,str(p))
    call(2,'4','FD',str(p));call(2,'3','FD',str(p),'extra')
    call(2,'3','FD');call(2,'3','FD','/other.zip')
    root.chmod(0o750);call(4);root.chmod(0o700)
    p.chmod(0o644);call(5);p.chmod(0o600)
    out.symlink_to(p);call(7);out.unlink()
    out.mkdir();call(7);out.rmdir()
    for offset in (0,6,8,14,18,22,26,28,30,49):
        b=bytearray(raw)
        b[offset]^=1
        put(b);call(6)
    put(raw[:30]);call(6)
    put(z.packages()[1-i]);call(6)
    p.unlink();call(5)
    root.rmdir()
    return total

def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='pdx533-') as td,tempfile.TemporaryDirectory(dir='/dev/shm',prefix='pdx533-') as ram:
        work=Path(td)
        cert=certificate(work)
        packages=z.packages()
        for raw in packages:verify_cms(raw,work,cert)
        print('PASS | Both Android whole-file CMS signatures matched the test certificate.')
        if len(sys.argv)>1:verify_teamwin(Path(sys.argv[1]),work,cert)
        n=sum(exercise_updater(i,b,work,Path(ram)) for i,b in enumerate(packages))
        print('PASS |',n,'host updater cases, stored and DEFLATE. No phone or ARM64 execution.')
if __name__=='__main__':main()
