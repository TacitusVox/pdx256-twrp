# SPDX-License-Identifier: GPL-3.0-or-later
"""PC-only reference build of ordinary TeamWin plus the Xperia display port.

Use a fresh output tree. Only the four KMS/minui rendering sources are overlaid.
The original main, startupArgs, GUI, TWPartitionManager and TWinstall_zip are
linked at their upstream entry points. Never assemble a recovery image from
these links. This specific build still includes automatic bootloader message
handling and script processing. It has no trial supervisor or device controls.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import combine526
import kms528
import pm529
import port526
from portbuild526 import (TREE, SOURCE, OUT, PRODUCT, LINK, TARGET, DRIVER, BWRAP,
                          LIB, BOARD, BOARD_SHA, PROFILE, WANT, OFF,
                          _need, _dir, _sha, _read, _json, _env, _locked, _profile)
from portbuild531 import (KMS, OLD_DISPLAY_SHA, _publish, _input, _tool, _jobs,
                          _progress, _PROGRESS_SECONDS)

WORK='pdx256-r533-full'
OWNER='.pdx256-r533-full-owner'
SUCCESS='linked.json'
R526_APP='f09eda421fe4f5c47f47bc512afbab1265b443f6f3ef65e85d01e8e09c4e6ca9'
# Measured in the user's installer source bundle. The files stay local.
UPSTREAM={'gui/checkbox.cpp': '486b4b18fa77f7d69f691996a147765a72314bc9b49de8f065251817b68a05bc',
 'gui/fileselector.cpp': '783b26ab91316ff6039a17d749771540a759996307c6e98003db24ded0c84846',
 'gui/objects.hpp': 'a135fb62e34eb7c5326025e189c004ae28312b40584b1a49ce2ad735015819d0',
 'gui/slider.cpp': 'd8fc6f6324c8872ca37e08ec356865b3ca3d3c0e47bc6dd02747aa5707aa1565',
 'install/Android.bp': '56140d530857114833c35e0c8cd21a94d4de8f39313a194d46556cb0f7895388',
 'install/ZipUtil.cpp': '92ffa2efffc8755fb4de563401ede4aa483551e2b7a1f7c7ef67a2584a625de0',
 'install/ZipUtil.h': '9d0ea87c75b78cf1c0468329fa0c7ffc4d39d9139ec2e95b39f497f19e0d8e07',
 'install/adb_install.cpp': '3904c86f7868aa6395f91791f0767477f1b461fc06c1dee04ac8b41a0de643df',
 'install/fuse_install.cpp': 'df1dd68b69bbaeae7dcefb7ae8710ab8b144a95ed6fc55090e945484cd3b85ed',
 'install/get_args.cpp': 'b849bfa5be7bd5ec652af9e85279121202532cdcfe2adcfe95d1412afbaad4a0',
 'install/include/install/adb_install.h': 'cfb4136320bf79360791b328de0e2e7e944fa295022440a22edb8a2476ce3322',
 'install/include/install/fuse_install.h': 'aa3133b5b6955af8337563373b6bbfe51797764b9a09a53c4e8d40ab14affa77',
 'install/include/install/install.h': '3c02ff3bc57c2254cb87540ba1903d514bc28d7e8254c192431646b4f9bc81eb',
 'install/include/install/snapshot_utils.h': '0f43e80a5e4d8a6152a79a032710fe72a85e6965e5423d92b8465d93de2d379a',
 'install/include/install/spl_check.h': 'd5627324994369dbb70510e464456f1a7d369c82a191d9a5d21af7b4d6372634',
 'install/include/install/wipe_data.h': '3256000ce4f98a2193466a5f4943b3522aeae676c407f40a2369e0fe36032684',
 'install/include/install/wipe_device.h': 'f5a03e835a4627c9d8de6a03ae3141ebb335aa156ac66417fd5a381fec606e70',
 'install/include/private/setup_commands.h': '4508bc7bac3347f5b77e3661e07545822f1d10dcc1ab587e5b00336b46585955',
 'install/include/set_metadata.h': '3d5df4df876fb07daa2756483919327cc42976443a44e172759c8028d79c2cc8',
 'install/install.cpp': '38c4bf20dd1246141f8be29aa3beaa779720a5ca85ec4140f02b58263e1b4c14',
 'install/set_metadata.cpp': 'a4c25d790f4fb217cec57b6a69f0f7f6632b91b67ecbd7a81e0e848b7242114c',
 'install/snapshot_utils.cpp': 'f9cd1ff1d25ebdc9f21a009db3550fb4f81a1ec22cede010137b38f25f5a55da',
 'install/spl_check.cpp': '4b84e46efd5968e1d6059d7aefd0dd21b31ac104cd126de6d337db2e79621bdf',
 'install/spl_check_unittests.cpp': 'dbeca231fe2fa37e998c63f779a024551ff5eaf8b5fb935d415bd0f2fef17293',
 'install/wipe_data.cpp': '58d41726f887d6b39a6d0564556a50c8ed81f510300cc72ceede367d3c7cd79d',
 'install/wipe_device.cpp': '8d3915dea922c81d3f650e8036e6619202e37df3774895773b065fb319c8b5df',
 'startupArgs.cpp': '1c03618ea64ee99e90438ad296b02f5e3106258e3495a02ece37b686b3a4851a',
 'startupArgs.hpp': '66cd4ee5838af512ee4c669bd254867a2dc342dec36dcff3f00a369bb63f2167',
 'twrpinstall/Android.bp': '895dd9013fa8e939ff5b5d15571234fd5fe46c02e744359711ce35701e8b0b4f',
 'twrpinstall/ZipUtil.cpp': '2f75ddb438dea63e2964072d8171e6f2d1dee6f1a5ee2f78a7d6fe6e15f9de9a',
 'twrpinstall/ZipUtil.h': '9d0ea87c75b78cf1c0468329fa0c7ffc4d39d9139ec2e95b39f497f19e0d8e07',
 'twrpinstall/adb_install.cpp': '6d083eedf0b3c803ee650b85d5c8d34f6d53a6143b44da5016fc52636b080977',
 'twrpinstall/asn1_decoder.cpp': '3d4f753d73cb646a3e3d7b48cb8c56c43f6e773bbbede59177f1c72663002b2c',
 'twrpinstall/include/common.h': 'ff034d1afeed1b4ff668e436c40e16006fac7a7752c097497202f4cbb0013beb',
 'twrpinstall/include/installcommand.h': 'a6d4b6e8c317e3511271a4297c513b5dd4a07575008f3fbcdf16ca572d61f53e',
 'twrpinstall/include/private/asn1_decoder.h': '5d714a60a18a42f876607bd272d6d2a24da5b2451521963f047b73c2cd10da58',
 'twrpinstall/include/private/setup_commands.h': 'a801fecea06cc0c5917b97cdbdca7b3bf17afa0b5265739661035fbaf59ddc54',
 'twrpinstall/include/set_metadata.h': '3d5df4df876fb07daa2756483919327cc42976443a44e172759c8028d79c2cc8',
 'twrpinstall/include/tw_atomic.hpp': '521fb5a3832e869f2e5659f5198a9574b43ce92e62d653c57c329a0447f13fcd',
 'twrpinstall/include/twinstall.h': '45c8130e3ce7dad71d79ddfffdd9cb2023fb3c4080c5b18dd7948a55e94c131f',
 'twrpinstall/include/twinstall/adb_install.h': 'c72da7aab7782dfbca7bb4977bbc8b0d91e7470b237aae5f3167bfbe1226dd82',
 'twrpinstall/include/twinstall/get_args.h': '4baaa486d49698f48499ddc1eed3742bd7ceae5c35eca8b6c16472d193548066',
 'twrpinstall/include/twinstall/install.h': '76cf95bb937d4200d3f538a9dc155dbdc913782f4a5f0b312d0a6f3f274a2d8b',
 'twrpinstall/include/twinstall/package.h': '4053534cdf7db5f69d26ba715bb61e9aad9c8578ee235a8a8079869b032c9bce',
 'twrpinstall/include/twinstall/verifier.h': '612b8112d52112199ff65cab01a36ce59bd4b07dd0014e8f6bbed3b3b11233a2',
 'twrpinstall/include/twinstall/wipe_data.h': '14f2a48a77db5bf683064fe8437502096b2d119ae0f841f2a3d8161c417ada5d',
 'twrpinstall/install.cpp': '447b31e8c6e4bc79ba3ce0ba8377f922b778750301b99f7d90072ee289f420c6',
 'twrpinstall/installcommand.cpp': 'a07d9f0a1e245e655d225332530b38145bb4b1ee3b75da7dd45609849fc4dbfd',
 'twrpinstall/package.cpp': '96c28972f784fc659bf63c76d7ee56be7872f68ac9816c308cbc347f523c82f6',
 'twrpinstall/tw_atomic.cpp': '3c8bbf804dbbedd06b73d01f05f9701427f2b411c604a971111fa4778508e38f',
 'twrpinstall/twinstall.cpp': '8906709869063589cefcb8ed615645e265ddf6d5dea391884f40dcd3811645ef',
 'twrpinstall/verifier.cpp': '6adfd163dc592946651f4412bf60a9df677b149f571409086e53090526100d24'}
SOURCE_HASHES={**port526.SOURCE_HASHES,**kms528.SOURCE_HASHES,**pm529.SOURCE_HASHES,
               **UPSTREAM,'Android.mk':'3b8266cb948576cf2c75699c3fa750e40550062aabbc89ab7161f22d658f6ef3'}
OVERLAY_HASHES=kms528.OVERLAY_HASHES
# Also checked against the original stripped TeamWin executable. Matching
# strings are smoke checks only, not proof of bootability or a successful install.
STARTUP=(b'Starting TWRP %s-%s',b'=> Processing %s',b'twrp.crash_counter',b'/recovery/openrecoveryscript')
INSTALLER=(b'installing_zip=Installing zip file',b'/tmp/updater',b'Extracting updater binary',
           b'verify_zip_sig=',b'flash_ab_inactive=',b'invalid_zip_format=')
PREVIEWS=(b'--pdx526-preview',b'R5.26 PREVIEW',b'R5.28 READ ONLY',b'R5.29 READ ONLY',
          b'R5.30 ZIP LAB',b'R5.31 SD LAB',b'R5.33 TEAMWIN',b'PDX529 TeamWin manager',
          b'PDX531 exFAT',b'PDX533 exFAT',b'PDX533 TeamWin startup')


def _stage(tree,work,*,create):
    src=tree/SOURCE
    _dir(src)
    for n,digest in SOURCE_HASHES.items():
        _need(_sha(_read(src,n))==digest,'Full TeamWin source differs at '+n)
    edits=kms528.build_overlay(src)
    _need(len(edits)==4 and all(n.startswith('minuitwrp/') and n in SOURCE_HASHES for n in edits)
          and {n:_sha(b) for n,b in edits.items()}==OVERLAY_HASHES,'Unexpected R5.33 full overlays')
    record=_json(dict(schema='pdx256-r533-full-v1',profile=PROFILE,original=SOURCE_HASHES,
                      overlay=OVERLAY_HASHES,kms_source=kms528.DONOR,display='cpu_renderer',
                      target=TARGET,pc_only=True,manager='upstream',installer='TWinstall_zip',
                      startup='upstream',image_created=False,hardware_tested=False))
    if create and not os.path.lexists(work):
        work.mkdir(mode=0o700)
        for name,blob in edits.items():
            target=work/'overlay'/name
            target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            _publish(target,blob)
        _publish(work/'report.json',record)
    _dir(work,private=True)
    _need(_read(work,'report.json')==record,'Different R5.33 full source record. Existing files preserved.')
    for name,blob in edits.items():
        _need(_read(work,'overlay/'+name)==blob,
              'Different staged file '+name+'. Existing files preserved.')
    return record


def _output(tree,work,record,*,create):
    owner=(_sha(record)+'\n').encode()
    out=work/'out'
    if create and not os.path.lexists(out):
        out.mkdir(mode=0o700)
        _publish(out/OWNER,owner)
    _dir(out,private=True)
    _need(not out.is_mount() and not out.samefile(tree/OUT), 'Expected separate R5.33 full output')
    _need(_read(out,OWNER)==owner,'Unrecognized R5.33 full output. Existing files preserved.')
    _need(not os.path.lexists(out/PRODUCT/'recovery.img'),'Unexpected image in R5.33 full link output')
    return out


def _cmd(tree,work,phase,jobs):
    # All source files are read-only. Only the private R5.33 full OUT_DIR is writable.
    _jobs(jobs)
    args=[BWRAP,'--die-with-parent','--new-session','--unshare-all',
          '--ro-bind','/','/','--dev','/dev','--proc','/proc',
          '--tmpfs','/tmp','--tmpfs','/run','--tmpfs','/home',
          '--ro-bind',str(tree),str(tree),'--bind',str(work/'out'),str(tree/OUT)]
    for name in sorted(OVERLAY_HASHES):
        args.extend(['--ro-bind',str(work/'overlay'/name),str(tree/SOURCE/name)])
    args.extend(['--chdir',str(tree),'--',DRIVER])
    if phase=='profile':
        return args+['--dumpvars-mode','--vars='+' '.join((*WANT,*OFF))]
    _need(phase=='link','Unexpected build phase')
    return args+['--make-mode',f'-j{jobs}',TARGET]


def _check(out):
    """Return the exact bytes inspected. Never execute an Android binary."""
    gui=_read(out,LINK,64<<20)
    mini=_read(out,KMS,16<<20)
    _need(_sha(mini)!=OLD_DISPLAY_SHA and b'PDX256 display commit stopped' in mini
          and b'PDX528 CPU renderer' in mini,'Expected the R5.28 CPU display adapter')
    _need(_sha(gui)!=R526_APP and not any(mark in gui for mark in PREVIEWS),
          'Preview app found in the full build')
    _need(all(mark in gui for mark in STARTUP),'Ordinary TeamWin startup markers missing')
    _need(all(mark in gui for mark in INSTALLER),'General TWinstall_zip markers missing')
    app,needed=combine526._inspect(gui,'/system/bin/linker64')
    display,_=combine526._inspect(mini)
    _need(all(needed.count(dep)==1 for dep in (LIB,'libziparchive.so','libbootloader_message.so','libtwrpdigest.so'))
          and all(obj['page_4096']==obj['page_16384']=='aligned'
          for obj in (app,display)),'Invalid R5.33 full ELF dependencies or alignment')
    _need(combine526._graphics(gui,False)==combine526._graphics(mini,True)==sorted(combine526.GRAPHICS),
          'R5.33 full graphics imports or exports do not match')
    return gui,mini


def _receipt(run,record,driver,profile,jobs,gui,mini):
    return dict(schema='pdx256-r533-full-build-v1',run_folder=run.name,pc_only=True,
                status='linked_full_pc_only',installable=False,image_created=False,hardware_tested=False,phase='inspect',profile_exit=0,link_exit=0,
                jobs=_jobs(jobs),target=TARGET,port_sha256=_sha(record),
                driver_sha256=driver,board_sha256=BOARD_SHA,profile_sha256=_sha(profile),
                executable=dict(path=LINK,sha256=_sha(gui),size=len(gui)),
                display=dict(path=KMS,sha256=_sha(mini),size=len(mini)))


def _recheck(root):
    tree,work=root/TREE,root/WORK
    _dir(root)
    _dir(tree)
    _need(os.path.lexists(work/SUCCESS),'Run the R5.33 full PC build first. No successful link recorded.')
    record=_stage(tree,work,create=False)
    driver=_input(tree)
    out=_output(tree,work,record,create=False)
    raw=_read(work,SUCCESS,16<<10)
    try:
        saved=json.loads(raw)
    except (ValueError,RecursionError):
        raise ValueError('Unreadable R5.33 full link receipt') from None
    _need(type(saved) is dict and type(saved.get('run_folder')) is str and
          re.fullmatch(r'run-[a-z0-9_]{8,30}',saved['run_folder']),'Unexpected R5.33 full run record')
    run=work/saved['run_folder']
    _dir(run,private=True)
    _need(_read(run,'review.json',16<<10)==raw,'R5.33 full receipt and build review differ')
    profile=_read(run,'profile.log',8<<20)
    _profile(profile)
    gui,mini=_check(out)
    expected=_receipt(run,record,driver,profile,saved.get('jobs'),gui,mini)
    _need(raw==_json(expected),'R5.33 full build or sources changed. Existing files preserved.')
    return gui,mini,expected


def linked_locked(root):
    """Read only. Caller must already hold _locked(root/TREE)."""
    gui,mini,_=_recheck(Path(root))
    return gui,mini


def linked(root):
    root=Path(root)
    _dir(root)
    _dir(root/TREE)
    with _locked(root/TREE):
        return linked_locked(root)


def _execute(tree,work,phase,jobs,log):
    argv=_cmd(tree,work,phase,jobs)
    start=time.monotonic()
    with subprocess.Popen(argv,env=_env(tree),cwd='/',stdin=subprocess.DEVNULL,
                          stdout=log,stderr=subprocess.STDOUT) as child:
        try:
            while True:
                try:
                    return child.wait(timeout=_PROGRESS_SECONDS)
                except subprocess.TimeoutExpired:
                    _progress(log,phase,start)
        except BaseException:
            # Preserve the existing interrupted-build behavior. Never leave
            # an unsupervised writer on a supposedly unlocked output.
            child.kill()
            child.wait()
            raise


def _build(tree,work,record,jobs,details):
    driver=_input(tree)
    _tool()
    out=_output(tree,work,record,create=True)
    run=Path(tempfile.mkdtemp(dir=work,prefix='run-'))
    report=run/'review.json'
    start=time.monotonic()
    info=dict(schema='pdx256-r533-full-build-v1',pc_only=True,status='incomplete',
              target=TARGET,jobs=jobs,run_folder=run.name)
    print('PC only |',PROFILE,'|',jobs,'jobs | private output',out,flush=True)
    print('Free GiB',round(shutil.disk_usage(work).free/(1<<30),1),'| logs',run,flush=True)
    try:
        for phase in ('profile','link'):
            info['phase']=phase
            name='profile.log' if phase=='profile' else 'build.log'
            print('Starting',phase,'|',run/name,flush=True)
            with (run/name).open('x+b') as log:
                os.fchmod(log.fileno(),0o600)
                status=_execute(tree,work,phase,jobs,log)
            info[phase+'_exit']=status
            _need(status==0,'Isolated '+phase+' failed. See '+str(run/name))
            if phase=='profile':
                profile=_read(run,name,8<<20)
                _profile(profile)
        info['phase']='inspect'
        _need(driver==_input(tree) and record==_stage(tree,work,create=False) and
              profile==_read(run,'profile.log',8<<20),'R5.33 full inputs changed during the build')
        _output(tree,work,record,create=False)
        gui,mini=_check(out)
        info=_receipt(run,record,driver,profile,jobs,gui,mini)
    finally:
        _publish(report,_json(info))
        print('Review before sharing |',report,flush=True)
        if details is not None: details.update(info)
    _publish(work/SUCCESS,_json(info))
    print('PC only | Full executable linked |',round(time.monotonic()-start,1),'s',flush=True)
    return 0



def _compare_prior(root,app,mini):
    """Compare available local references while leaving their contents alone."""
    app_sha,mini_sha=_sha(app),_sha(mini)
    for rev in ('526','531'):
        prior=root/('pdx256-r'+rev+'-port')
        if not os.path.lexists(prior):
            print('No previous R5.'+rev[1:]+' output available for comparison.',flush=True)
            continue
        _dir(prior)
        try:
            old=_read(prior,'out/'+LINK,64<<20)
            lib=_read(prior,'out/'+KMS,16<<20)
        except FileNotFoundError:
            print('R5.'+rev[1:]+' outputs incomplete. Skipping that comparison.',flush=True)
            continue
        _need(_sha(old)!=app_sha,'Full output matches the R5.'+rev[1:]+' preview app')
        same='same' if _sha(lib)==mini_sha else 'different'
        print('Compared with R5.'+rev[1:]+' | distinct recovery executable |',same,'display library',flush=True)


def run(root: Path, jobs=4, *, details=None, stage_only=False) -> int:
    """Inspect and link upstream recovery with only the KMS renderer changed."""
    _jobs(jobs)
    _need(type(stage_only) is bool,'Invalid full build option')
    _need(os.geteuid()!=0 and os.geteuid()==os.getuid(),'Use your regular Arch account without sudo')
    root=Path(root)
    tree,work=root/TREE,root/WORK
    _dir(root)
    _dir(tree)
    with _locked(tree):
        if not stage_only and os.path.lexists(work/SUCCESS):
            gui,mini,info=_recheck(root)
            print('Using previously verified full TeamWin link at',work/SUCCESS,flush=True)
        else:
            if not stage_only:
                _need(shutil.disk_usage(root).free>=18<<30,'Leave 18 GiB free for the full TeamWin link.')
            record=_stage(tree,work,create=True)
            print('PC only | 4 display overlays |',len(SOURCE_HASHES),'source hashes |',work/'report.json',flush=True)
            if stage_only: return 0
            _build(tree,work,record,jobs,details)
            gui,mini,info=_recheck(root)
        _compare_prior(root,gui,mini)
        if details is not None: details.update(info)
        print('FULL LINK | upstream startup, ZIP installer and Xperia display markers found.',flush=True)
        print('Report |',work/SUCCESS,flush=True)
        print('PC only. No recovery image. Hardware and install behavior untested. Do not flash.',flush=True)
        return 0
