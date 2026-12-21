# SPDX-License-Identifier: GPL-2.0-only
"""Private PC checkpoint. The persistent, salted USB comparison is not a secret or an authenticator."""
import datetime
import fcntl
import contextlib
import json
import os
import re
import secrets
import stat
import hashlib
import tempfile
from pathlib import Path
from transport56 import Stop,valid
import stock56
import samples521

import local511 as previous

import local534 as installed
import local528 as android_schema
import kit534
import media58
import native534

RETURN='pdx256-r535-return'
KIT='pdx256-r535.zip'
BIND='local.json'
STATES=('probe_pending','sony_pending','sony_acknowledged','stock_verified')

def say(*a): print(*a,flush=True)
def need(test,why):
    if not test: raise Stop(why)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def sync(folder):
    fd=os.open(folder,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def publish(file,data):
    folder=file.parent
    with tempfile.NamedTemporaryFile('w',dir=folder,delete=False,encoding='ascii') as t:
        json.dump(data,t,sort_keys=True,indent=2)
        t.write('\n')
        t.flush()
        os.fsync(t.fileno())
    os.replace(t.name,file)
    sync(folder)

def read(folder,name,bound):
    parts=[]
    with stock56._directory(folder) as fd:
        st=os.stat(name,dir_fd=fd,follow_symlinks=False)
        need(st.st_uid==os.getuid() and st.st_nlink==1 and stat.S_ISREG(st.st_mode)
             and not st.st_mode&0o077,'local_file_mode')
        stock56._read(fd,name,bound,parts.append)
    return b''.join(parts)

def directory(root,create=False):
    folder=root/RETURN
    if create:
        try: folder.mkdir(mode=0o700)
        except FileExistsError: pass
        sync(root)
    st=folder.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.getuid() and stat.S_IMODE(st.st_mode)==0o700,
         'return_directory_untrusted')
    return folder

def backup_kit(root,archive):
    folder=directory(root,True)
    dest=folder/KIT
    data=archive.read_bytes()
    need(0<len(data)<=20<<20,'unexpected_package_size')
    if not os.path.lexists(dest):
        with tempfile.NamedTemporaryFile(dir=folder) as t:
            t.write(data)
            t.flush()
            os.fchmod(t.fileno(),0o400)
            os.fsync(t.fileno())
            os.link(t.name,dest)
        sync(folder)
    need(read(folder,KIT,20<<20)==data,'different_saved_kit')
    return dest

def load(root):
    path=root/RETURN/BIND
    if not os.path.lexists(root/RETURN): return None
    directory(root)
    if not os.path.lexists(path): return None
    try:
        d=json.loads(read(path.parent,BIND,1024),object_pairs_hook=android_schema._unique)
        if (type(d)!=dict or set(d)!={'salt','usb','phase','probe_sha256'} or d['phase'] not in STATES
            or not isinstance(d['probe_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',d['probe_sha256'])
            or any(type(d[k])!=str or len(d[k])!=64 or len(bytes.fromhex(d[k]))!=32 for k in ('salt','usb'))):
            raise ValueError()
    except (ValueError,KeyError,TypeError,RecursionError):
        raise Stop('local_checkpoint_invalid') from None
    return d

def match(d,serial):
    need(valid(serial),'invalid_usb_id')
    return hashlib.sha256(bytes.fromhex(d['salt'])+serial.encode('ascii')).hexdigest()

def bound(root,serial):
    d=load(root)
    need(d is not None and match(d,serial)==d['usb'],'no_matching_trial')
    return d['phase']


def _prepared(root):
    # R5.34 linked on this PC. Compare its private image receipt byte-for-byte
    # with the complete profile derived from the R5.34 sources and result.
    # Rescue of R5.35 remains independent of this validation.
    try:
        pin=kit534.prepared(root)
        raw=installed.read(installed.directory(root),kit534.RECEIPT,32768)
        d=json.loads(raw,object_pairs_hook=android_schema._unique)
        abi=d['abi']
        hashes=[d[k] for k in ('cpio_sha256','ramdisk_sha256','preview_sha256','minui_sha256')]
        n=d['ramdisk_bytes']
        _require(all(type(v) is str and re.fullmatch('[a-f0-9]{64}',v) and len(set(v))>1 for v in hashes)
                 and len(set(hashes+[pin]))==5
                 and d['preview_sha256']!=kit534.prev.UI_SHA and d['minui_sha256']!=kit534.prev.DISPLAY_SHA
                 and type(n) is int and 0<n<min(32<<20,media58.SIZE))
        _require(set(abi)=={'objects','libraries','strong_imports','versioned_strong_imports',
                            'weak_without_provider','loads_4096_and_16384','runtime_tested'}
                 and all(type(abi[k]) is int for k in ('objects','libraries','strong_imports',
                                                       'versioned_strong_imports','weak_without_provider'))
                 and 49<=abi['libraries']<=62 and abi['objects']==abi['libraries']+2
                 and 0<abi['versioned_strong_imports']<=abi['strong_imports']
                 and abi['weak_without_provider']>=0
                 and abi['loads_4096_and_16384'] is True and abi['runtime_tested'] is False)
        expected=kit534.describe(pin,hashes[0],n,*hashes[1:],abi)
        _require(kit534.lab._same(d,expected) and kit534.build._json(expected)==raw)
        return pin,expected
    except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError,Stop):
        raise Stop('r534_checkpoint_changed') from None

def prior(root,serial):
    older=installed.prior(root,serial)
    d=installed.load(root)
    need(d is not None and installed.match(d,serial)==d['usb'],'r534_identity_or_checkpoint')
    pin,_=_prepared(root)
    need(d['phase']=='probe_pending' and d['probe_sha256']==pin and pin!=older[1],'r534_checkpoint_changed')
    return 'R5.34',pin

def recheck_prior(r,serial):
    need(prior(r.root,serial)==(r.d['prior_probe'],r.d['previous_sha256']),
         'prior_checkpoint_changed')
    need(r.d['previous_sha256']==r.d['r534_review']['probe_sha256']
         and r.d['previous_sha256']!=r.d['pc']['probe_sha256'],'wrong_build_pair')

def _require(ok):
    if not ok: raise ValueError('r534_evidence')

def _history(d,root):
    # A successful R5.34 trial reported both screens, a return home from
    # each, then a normal Sony boot. A completed PC build is insufficient.
    same=kit534.lab._same
    op=d['action']
    _require(op in ('run','observe') and d['release']==d['pc_release']=='R5.34'
             and d['trial_passed'] is True and d['result']=='recorded' and d['stage']=='complete'
             and d['reason']=='observed_return' and d['response']=='HOME' and d['forced_return'] is False
             and d['observations']==[] and d['slot_change_requested'] is False
             and d['recovery_restoration']=='r534_retained'
             and d['full_twrp_booted'] is False and d['storage_controls'] is False
             and d['full_twrp_decision']=='hold' and d['zip_trial_scope']=='none'
             and d['accepts_external_zip'] is False and d['persistent_storage_install'] is False
             and d['arbitrary_zip'] is False and d['sony_storage_writable'] is False
             and d['splash']=='MENU' and d['startup_result']=='reported_menu_and_navigation'
             and d['ui_error_code'] is None and 'last_stage_before_abort' not in d
             and all(k not in d for k in ('card','zip_trial','expected_zip_code','after_card'))
             and d['explicit_exit_supported'] is True and d['system_button_requests_restart'] is False
             and same(d['timer'],dict(primary_seconds=120,fallback_seconds=150,
                                      activation_confirmed=False,restores_recovery=False))
             and same(d['usb'],dict(status='not_used_during_recovery')))
    # R5.34 UI PASS permits timer or button return. Preserve exactly what
    # the operator saw without claiming that the timer or button caused it.
    tapped=d['preview']['restart_now_tapped']
    _require(tapped in ('YES','NO','?'))
    _require(same(d['preview'],dict(source='operator',startup_visible=True,main_menu_seen=True,
                  timer_confirmed=False,independently_verified=False,general_installer_tested=False,
                  settings_and_advanced='YES',restart_now_tapped=tapped))
             and d['timing']['forced'] is False and d['timing']['reported_stall'] is False
             and d['timing']['timer_confirmed'] is False)
    pin,receipt=_prepared(root)
    baseline=installed.history(root)
    digest=baseline['sample_sha256']
    _require(same(d['r533_review'],baseline) and baseline['route']=='7500'
             and baseline['vs_r531']=='matched' and baseline['teamwin_signed_queue_reported'] is True and baseline['outputs_verified'] is True
             and pin!=baseline['probe_sha256']
             and re.fullmatch('[0-9a-f]{64}',digest))
    labels=('before','probe_installed','after_probe')
    vs={k:'matched' for k in labels}
    if op=='run':
        _require(d['precheck']=='parent_and_idle' and d['r533_sample_before']=='matched'
                 and d['prior_probe']=='R5.33' and d['previous_sha256']==baseline['probe_sha256']
                 and d['assembly_match']=='matched_pc_build' and same(d['assembly'],receipt))
        _require(same(d['pc'],dict(probe_sha256=pin,sony_sha256=media58.STOCK,bytes_each=media58.SIZE,
                                    sealed_buffers_checked=True,local_rescue_kit='matched',probe_key_matches_sony=False))
                 and same(d['writes'],[dict(image='probe',partition='recovery_a',sha256=pin,status='acknowledged')])
                 and d['normal_restarts']==[dict(status='acknowledged')])
        install=d['native']['install']
        _require(install['profile_match'] is True and set(d['native'])=={'install'})
        native534.enforce(install)
    else:
        _require(d['writes']==[] and d['normal_restarts']==[] and d['pc']=={'probe_sha256':pin}
                 and all(k not in d for k in ('before','assembly','assembly_match','native','previous_sha256','precheck',
                                               'prior_probe','r533_sample_before')))
        labels=labels[1:]
        vs['before']='unavailable'
    _require(same(d['storage'],dict(sony_hashes='matched',reads=len(labels),full_partition_check=False,vs_r533=vs)))
    records=[android_schema._readback(d[k],digest) for k in labels]
    start,identity=records[0]
    _require(baseline['boot_count']<=start and
             all(pair==(start+i,identity) for i,pair in enumerate(records)))
    _require(tuple(baseline['android_identity'])==identity)
    return dict(action=op,boot_count=records[-1][0],android_reads=len(labels),sample_sha256=digest,
                route='MENU',route_source='operator',probe_sha256=pin,vs_r533='matched',
                navigation_passed=True,settings_and_advanced='YES',
                android_identity=list(identity),restart_now_tapped=tapped,
                assembly_sha256=hashlib.sha256(kit534.build._json(receipt)).hexdigest())

def history(root):
    # Use the latest trial, without falling back to a stale successful run
    # when the latest attempt is incomplete, malformed or stopped.
    candidates=[]
    for folder in root.glob('pdx256-r534-*'):
        if folder.name in (installed.RETURN,kit534.build.WORK): continue
        try:
            info=folder.lstat()
            if not stat.S_ISDIR(info.st_mode): continue
            path=folder/'review.json'
            if not os.path.lexists(path): continue
            mtime=path.lstat().st_mtime_ns
        except OSError:
            continue
        try:
            _require(info.st_uid==os.getuid() and not info.st_mode&0o077)
            raw=read(folder,'review.json',512<<10)
            d=json.loads(raw,object_pairs_hook=android_schema._unique)
            if type(d) is dict and d.get('action') in ('prepare','check','verify','restore'):
                continue
            if (type(d) is dict and d.get('action')=='run' and d.get('writes')==[] and
                    d.get('result') in ('incomplete','stopped') and not any(
                        k in d for k in ('probe_installed','after_probe','watching_utc','preview','response'))):
                continue
            digest=hashlib.sha256(raw).hexdigest()
        except (OSError,ValueError,RecursionError,Stop):
            d=digest=None
        candidates.append((mtime,folder.name,d,digest))
    need(candidates,'r534_completed_review_required')
    _,_,d,digest=max(candidates,key=lambda x:x[:2])
    try:
        return dict(_history(d,root),report_sha256=digest)
    except (OSError,Stop,KeyError,ValueError,TypeError,AttributeError,RecursionError):
        raise Stop('r534_completed_review_mismatch') from None

def recheck_history(r):
    evidence=history(r.root)
    need(kit534.lab._same(evidence,r.d.get('r534_review')),'r534_review_changed')
    sample=r.d['before'].get('samples',{})
    need(sample.get('status')=='complete' and type(sample.get('blocks')) is int and sample['blocks']==14
         and sample.get('sha256')==evidence['sample_sha256']
         and sample.get('code')==samples521._code(evidence['sample_sha256']),'r534_live_sample_mismatch')
    boot=r.d['before'].get('boot_count')
    need(type(boot) is int and evidence['boot_count']<=boot,'r534_report_boot_mismatch')
    try:
        _require(android_schema._readback(r.d['before'],evidence['sample_sha256'])
                 ==(boot,tuple(evidence['android_identity'])))
    except (TypeError,KeyError,AttributeError,ValueError):
        raise Stop('r534_live_readback_mismatch') from None

def mark(root,serial,phase,image=None):
    need(phase in STATES,'bad_phase')
    d=load(root)
    if phase=='probe_pending':
        need(not d or d['phase']=='stock_verified','unfinished_trial')
        need(isinstance(image,str) and re.fullmatch('[0-9a-f]{64}',image),'missing_probe_digest')
        d={'salt':secrets.token_hex(32),'probe_sha256':image}
        d['usb']=match(d,serial)
    else:
        old=bound(root,serial)
        need((phase=='stock_verified' or phase=='sony_pending' and old in ('probe_pending','sony_pending')
              or phase=='sony_acknowledged' and old=='sony_pending'),'bad_transition')
    d['phase']=phase
    publish(directory(root)/BIND,d)
    need(bound(root,serial)==phase,'checkpoint_readback')

class Report:
    def __init__(self,root,action,count):
        self.root=root
        self.path=Path(tempfile.mkdtemp(prefix='pdx256-r535-',dir=root))/'review.json'
        self.d=dict(release='R5.35',pc_release='R5.35',action=action,host_tests=count,
             result='incomplete',started_utc=now(),writes=[],normal_restarts=[],
             slot_change_requested=False,full_twrp_booted=None,startup='upstream',
             comparison='R5.34 TeamWin navigation and R5.35 recovery startup',
             device_label='graphics_device',target_node='/dev/dri/card0',
             graphics_backend='Xperia KMS in libminuitwrp.so',
             gui_subset='upstream portrait',storage_controls=True,
             inventory_mode='Sony edge samples',zip_trial_scope='one signed API 3 RAM test via TWinstall_zip',
             accepts_external_zip=True,persistent_storage_install=False,
             arbitrary_zip=True,sony_storage_writable='not_assumed',
             explicit_exit_supported=True,system_button_requests_restart=True,
             timer=None,
             recovery_restoration='unconfirmed',full_twrp_decision='experimental')
        say('Private report |',self.path)
        self.stage('start')
    def stage(self,label):
        self.d.update(stage=label,updated_utc=now())
        publish(self.path,self.d)

@contextlib.contextmanager
def workspace(root):
    need(root.is_absolute() and root.resolve(strict=True)==root and root.is_dir()
            and root.stat().st_uid==os.getuid(),'Use the existing, unlinked Xperia project directory')
    fd=os.open(root,os.O_NOFOLLOW|os.O_DIRECTORY|os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another Xperia job is running. Wait for the PC workspace.') from None
        yield fd
    finally:
        os.close(fd)
