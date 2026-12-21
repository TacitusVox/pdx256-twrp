#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""R5.35 PC launcher for the XQ-FS72 .265 project. Never flash this ZIP.

public-test and inspect-zip work without any previous kit. The operator
commands reconstruct a private, self-contained kit on this PC. No downloads.
"""
import sys
# Keep sibling code out of the import search path until its files are checked.
if __name__=='__main__' and sys.path and sys.path[0]==sys.argv[0]:
    sys.path.pop(0)
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import stat
import tempfile
import unittest
import zipfile
import zlib

BASE_SHA='43c89ed116cce21a8ffff709eb09d6fe4f9c17b53053857c06fbbbba29dcc0d0'
BASE=Path('xperia-265/pdx256-r534-return/pdx256-r534.zip')
MANIFEST='manifest.json'
MAIN='__main__.py'
ENTRY='operator535.py'
MAX_ZIP=20<<20
MAX_RAW=178<<20
MAX_COUNT=510

def _need(ok,why):
    if not ok:
        raise ValueError(why)

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def _read(path,private=False):
    p=Path(path).absolute()
    _need(p.anchor=='/' and len(p.parts)>1 and '..' not in p.parts,'Use an absolute local path without ..')
    flags=os.O_CLOEXEC|os.O_NOFOLLOW|os.O_RDONLY
    parent=os.open('/',flags|os.O_DIRECTORY)
    try:
        for step in p.parts[1:-1]:
            child=os.open(step,flags|os.O_DIRECTORY,dir_fd=parent)
            os.close(parent)
            parent=child
        fd=os.open(p.name,flags|os.O_NONBLOCK,dir_fd=parent)
    finally:
        os.close(parent)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(fd)
        _need(stat.S_ISREG(info.st_mode) and 0<info.st_size<MAX_ZIP and
              (not private or info.st_nlink==1),'Expected a regular, unlinked ZIP under 20 MiB.')
        data=stream.read(MAX_ZIP)
        _need(len(data)==info.st_size,'ZIP changed while reading.')
    return data

def _unique(pairs):
    result=dict(pairs)
    _need(len(result)==len(pairs),'Duplicate manifest entry.')
    return result

def _limits(names,size):
    _need(1<len(names)<MAX_COUNT and 0<size<MAX_RAW,'Unexpected kit size or file count.')
    for n in names:
        _need(n and n.isprintable() and len(n)<=512 and '\\' not in n and
              all(x and not x.startswith('.') for x in n.split('/')) and
              not any(p.as_posix() in names for p in Path(n).parents),
              'Unsafe or conflicting kit path.')

def _members(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries=z.infolist()
        names=set(z.namelist())
        _limits(names,sum(e.file_size for e in entries))
        _need(len(names)==len(entries) and {MANIFEST,MAIN}<=names,'Missing or duplicate kit files.')
        for e in entries:
            _need(e.filename==e.orig_filename and not (e.flag_bits&1) and
                  e.compress_type in (0,8) and stat.S_ISREG(e.external_attr>>16),
                  'Unsupported kit member type.')
        _need(z.getinfo(MANIFEST).file_size<1<<20,'Oversized manifest.')
        pins=json.loads(z.read(MANIFEST),object_pairs_hook=_unique)
        _need(type(pins) is dict and set(pins)==names-{MANIFEST},'Incomplete kit manifest.')
        result={}
        for name,pin in pins.items():
            blob=z.read(name)
            _need(len(blob)==z.getinfo(name).file_size and _sha(blob)==pin,'Changed kit file '+name)
            result[name]=blob
        return result

def _public(path):
    entries=_members(_read(path))
    _need(ENTRY in entries,'Expected the incremental R5.35 PC kit.')
    return entries

def _write(members):
    pins={n:_sha(b) for n,b in members.items()}
    manifest=(json.dumps(pins,sort_keys=True,indent=2)+'\n').encode()
    _limits(set(members)|{MANIFEST},len(manifest)+sum(map(len,members.values())))
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',allowZip64=False) as z:
        def put(n,blob):
            info=zipfile.ZipInfo(n,(2026,12,20,18,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            z.writestr(info,blob,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
        for name in sorted(members):
            put(name,members[name])
        put(MANIFEST,manifest)
    data=out.getvalue()
    _need(0<len(data)<MAX_ZIP,'Combined operator ZIP exceeds 20 MiB.')
    _need(_members(data)==members,'Private kit readback failed.')
    return data

def compose(public_path,base_path,target_path):
    """Create one NEW private operator ZIP. Never modify either input."""
    public=_public(public_path)
    try:
        raw=_read(base_path,private=True)
    except (OSError,ValueError) as ex:
        raise ValueError('Need the original R5.34 return ZIP at '+str(base_path)+
                         ' without links. No phone operation started.') from ex
    _need(_sha(raw)==BASE_SHA,'R5.34 return ZIP does not match the original release. Keep it for review.')
    prior=_members(raw)
    _need(ENTRY not in prior,'Unexpected base kit layout.')
    del public[MAIN]
    public[MAIN]=public.pop(ENTRY)
    prior.update(public)
    data=_write(prior)
    p=Path(target_path)
    fd=os.open(p,os.O_CREAT|os.O_WRONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    with os.fdopen(fd,'wb') as f:
        _need(f.write(data)==len(data),'Could not write the complete private kit.')
        f.flush()
        os.fsync(f.fileno())
    _need(_read(p,private=True)==data,'Private operator ZIP changed.')
    return p

def _standalone(members,where,args):
    tests=args[0]=='public-test'
    _need(len(args)==(1 if tests else 2),'Choose public-test or inspect-zip PATH.')
    required={'inspect533.py'}
    if tests:
        required.update(('zip533/__init__.py','zip533/build533.py','tests/test_zip535.py'))
        required.update(n for n in members if n.startswith('zip535/'))
        _need('zip535/__init__.py' in required,'Missing R5.35 test package.')
    _need(required<=members.keys(),'Missing standalone modules.')
    for name in sorted(required):
        path=where/name
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with path.open('xb') as f:
            f.write(members[name])
    sys.path.insert(0,str(where))
    if not tests:
        import inspect533
        return inspect533.run(Path(args[1]))
    suite=unittest.defaultTestLoader.discover(str(where/'tests'),pattern='test_zip535.py')
    result=unittest.TextTestRunner().run(suite)
    _need(result.wasSuccessful() and result.testsRun==5 and not result.skipped,
          'Standalone R5.35 tests did not all pass.')
    print('PASS | 5 R5.35 RAM package checks. No phone access or Android build.')
    return 0

def main():
    os.umask(0o077)
    sys.dont_write_bytecode=True
    public=Path(sys.argv[0]).absolute()
    with tempfile.TemporaryDirectory(prefix='pdx256-r535-') as d:
        root=Path(d)
        if sys.argv[1:2] in (['public-test'],['inspect-zip']):
            return _standalone(_public(public),root,sys.argv[1:])
        private=compose(public,Path.home()/BASE,root/'pdx256-r535.zip')
        print('PASS | R5.35 files and original R5.34 return ZIP verified locally.',flush=True)
        # One process owns the terminal and the workspace lock. The operator
        # sees its own archive via argv[0] and saves that archive for rescue.
        runpy.run_path(str(private),run_name='__main__')
        return 0

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError,KeyError,zipfile.BadZipFile,
            zipfile.LargeZipFile,zlib.error,EOFError,KeyboardInterrupt) as exc:
        print('STOP |',str(exc) or 'Interrupted',file=sys.stderr)
        sys.exit(2)
