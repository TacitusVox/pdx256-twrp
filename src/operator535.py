#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Xperia R5.35 | Persistent TeamWin recovery A and stock return, XQ-FS72 .265 A."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import re
import subprocess
import sys
import tempfile
import zipfile
import zlib

def require(ok,why):
    if not ok: raise ValueError(why)

def unpack(archive,dest):
    with zipfile.ZipFile(archive) as z:
        info=z.infolist()
        names=set(z.namelist())
        require(len(info)==len(names)<510 and sum(i.file_size for i in info)<178<<20
                and 'manifest.json' in names,'Unexpected ZIP contents')
        manifest=json.loads(z.read('manifest.json'))
        require(type(manifest) is dict and set(manifest)==names-{'manifest.json'},'Incomplete manifest')
        for name,digest in manifest.items():
            p=Path(name)
            require(not p.is_absolute() and p.as_posix()==name and
                    all(x and not x.startswith('.') and '\\' not in x for x in name.split('/'))
                    and stat.S_ISREG(z.getinfo(name).external_attr>>16),'Invalid member name or type')
            data=z.read(name)
            require(hashlib.sha256(data).hexdigest()==digest,'ZIP member mismatch '+name)
            target=dest/p
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as out: out.write(data)
        print('PASS |',len(manifest),'kit files verified',flush=True)



def say(*args):
    print(*args,flush=True)

def tests(code):
    say("Running offline checks. This can take about a minute. Leave the phone as it is.")
    test=subprocess.run([sys.executable,'-IB','-m','unittest','discover','-s','tests'],
                        cwd=code,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,timeout=240,text=True,errors='replace')
    count=re.search(r'Ran (\d+) tests?',test.stdout)
    if test.returncode or not count or not test.stdout.rstrip().endswith('OK') or 'skipped=' in test.stdout:
        say(test.stdout[-1900:])
        raise ValueError('Offline test failure')
    say('PASS |',count[1],'host tests | no phone used by tests')
    return int(count[1])

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cmd=p.add_subparsers(required=True,dest='action')
    archive=Path(sys.argv[0]).resolve()
    with tempfile.TemporaryDirectory(prefix='pdx256-kit-') as tmp:
        code=Path(tmp)
        if archive.is_dir():
            code=archive
        else:
            unpack(archive,code)
        sys.path.insert(0,str(code))
        sys.dont_write_bytecode=True
        cmd.add_parser('fox-download',help='Sync OrangeFox 14.1 separately on the PC. No phone or compile.')
        cmd.add_parser('fox-status',help='Read the OrangeFox download status without starting it.')
        cmd.add_parser('compare',help='Check the separate full R5.33a link against the original ramdisk. PC only.')
        fb=cmd.add_parser('full-build',help='PC only. Link full upstream startup and installer with Xperia graphics.')
        fb.add_argument('--jobs',type=int,choices=(1,2,3,4),default=4)
        scan=cmd.add_parser('inspect-zip',help='PC only. Identify a package type without extracting or installing it.')
        scan.add_argument('file',type=Path)
        cmd.add_parser('practice' ,help='Practise the prompts offline without a phone or project files')
        cmd.add_parser('test',help='Run offline fixture tests only')
        b=cmd.add_parser('build',help='PC only. Reuse or build the exact full link. Assemble and verify R5.35.')
        b.add_argument('--jobs',type=int,choices=(1,2,3,4),default=4)
        cmd.add_parser('prepare',help='PC only. Check an existing R5.35 link and prepare the private receipt')
        cmd.add_parser('restore',help='Stock-only rescue for the same open trial, already in idle native fastboot')
        for name,helptext in (('run','After R5.34 passed, replace recovery A and test the signed RAM ZIP'),
                              ('observe','Observe a verified R5.35 installation. No flash'),
                              ('check','Preflight checks only. No reboot or flash'),
                              ('verify','Read the state of an existing R5.35 trial or confirm Sony restoration')):
            c=cmd.add_parser(name,help=helptext,allow_abbrev=False)
            c.add_argument('--with-root',required=True,action='store_true',
                help='Use existing Sony Magisk access for device checks. No card test.')
        args=p.parse_args()
        say('XQ-FS72 .265 | R5.35 |',args.action)
        if args.action in ('fox-download','fox-status'):
            import fox527
            return fox527.run(Path.home()/'xperia-265',args.action)
        if args.action=='inspect-zip':
            import inspect533
            return inspect533.run(args.file)
        if args.action=='practice':
            import prompts535 as prompts
            return prompts.practice()
        if args.action in ('run','observe','restore'):
            say('Three wrong answers in a row stop the current session. STOP cancels at a prompt.')
            say('Write confirmations require the exact uppercase phrase shown.')
        root=Path.home()/'xperia-265'
        count=0 if args.action in ('restore','verify') else tests(code)
        if args.action=='test': return 0
        if args.action in ('run','check','verify','restore','observe'):
            require(os.geteuid()!=0,'Use your regular Arch account for USB')
        if args.action in ('run','restore','observe'):
            require(sys.stdin.isatty() and sys.stdout.isatty(),'Start this command directly in an interactive terminal')
        if args.action=='full-build':
            import full533
            return full533.run(root,jobs=args.jobs)
        if args.action in ('build','compare'):
            import launch535
            if args.action=='compare':
                from launch534 import audit
                result=audit(root)
                return 0 if result and result['status']=='compared' else 2
            return launch535.build_local(root,count,archive,args.jobs)
        import session535
        return session535.run(root,args.action,count,archive)

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError,KeyError,zipfile.BadZipFile,zlib.error,
            subprocess.SubprocessError,KeyboardInterrupt) as exc:
        print('STOP |',str(exc) or 'Interrupted',file=sys.stderr)
        sys.exit(2)
