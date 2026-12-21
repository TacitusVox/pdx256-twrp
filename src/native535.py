# SPDX-License-Identifier: GPL-2.0-only
"""Attended Sony V36 native fastboot trial. Two images, one literal physical target."""
import contextlib
import fcntl
import hashlib
import os
import re
import signal
import subprocess
import time
import termios
import sys
import slot56 as slots
import media58 as media
import local535 as pc
import kit535
import prompts535 as prompts
from local535 import say,need
from transport56 import Stop,FB,env

def authorize(word):
    need(sys.stdin.isatty() and sys.stdout.isatty(),'interactive_terminal_required')
    need(word in ('WRITE TWRP A','RESTORE SONY A','SONY'),'unknown_confirmation')
    def fresh_line():
        # Each attempt must be interactive, including after help or a typo.
        termios.tcflush(sys.stdin.fileno(),termios.TCIFLUSH)
    title='Normal Sony restart' if word=='SONY' else 'Type the exact uppercase phrase to write recovery A.'
    try:
        answer=prompts.ask(title,(word,),exact=word!='SONY',before=fresh_line)
    except prompts.TooManyResponses:
        raise Stop('three_unexpected_responses') from None
    need(answer==word,'declined')
    return answer

def wait_usb(expected):
    deadline=time.monotonic()+75
    while time.monotonic()<deadline:
        try: target=slots._target(allow_empty=True)
        except Stop as exc:
            if str(exc)!='fastboot_permissions': raise
            time.sleep(1)
            target=slots._target(allow_empty=True)
        if target:
            need(expected is None or target[0]==expected,'different_fastboot_device')
            return target
        time.sleep(.65)
    raise Stop('native_fastboot_not_seen')

def enforce(d,restoring=False):
    need(d.get('profile_match') and d.get('mode')=='bootloader' and d.get('samples')==2,
         'native_profile_unconfirmed')
    v=d['values']
    required={'current-slot':'a','unlocked':'yes','slot-successful:a':'yes','slot-unbootable:a':'no',
              'partition-size:recovery_a':media.SIZE,'partition-size:recovery_b':media.SIZE,
              'snapshot-update-status':'none','has-slot:boot':'yes','slot-count':2}
    # A failed boot may clear the success flag. Only a stock rollback may
    # proceed then, and only with A still bootable and positive retries.
    cleared=(restoring and v.get('slot-successful:a')=='no' and
             (v.get('slot-retry-count:a') or 0)>0 and v.get('slot-unbootable:a')=='no')
    if cleared: required['slot-successful:a']='no'
    for key,want in required.items():
        need(v.get(key)==want,'native_check_'+key.replace(':','_'))
    need((v.get('max-download-size') or 0)>=media.SIZE,'insufficient_reported_transfer_limit')
    # Sony V36 did not expose has-slot:recovery on R5.6. The explicit full target
    # must not advertise a second level of slot selection to the fastboot client.
    need(v.get('has-slot:recovery') in ('yes',None) and v.get('has-slot:recovery_a') in ('no',None)
         and v.get('is-logical:recovery_a') in ('no',None) and not d['unrecognized'],'partition_or_reply_ambiguous')
    need(slots.blockers(d)==(['a_not_marked_successful'] if cleared else []),'native_return_blocked')

def survey(report,target,label):
    meta={}
    report.d.setdefault('native',{})[label]=meta
    slots.collect(target[0],target,meta)
    report.stage(label+'_survey')
    enforce(meta,restoring=label in ('stock','rescue'))
    say('Native V36 | unlocked | A successful',meta['values']['slot-successful:a'],'| no snapshot | recovery A/B 100 MiB each')
    return meta

@contextlib.contextmanager
def sealed(blob,expected,*,candidate=None):
    need(isinstance(blob,bytes) and len(blob)==media.SIZE and (expected==media.STOCK or (expected==candidate and expected!=media.VIEWER))
         and hashlib.sha256(blob).hexdigest()==expected,'image_identity_failed')
    fd=os.memfd_create('pdx256-image',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
    try:
        left=memoryview(blob)
        while left:
            n=os.write(fd,left)
            need(n>0,'short_pc_buffer')
            left=left[n:]
        # Linux UAPI <linux/fcntl.h>. Some Python builds omit the symbol names.
        need(sys.platform=='linux','linux_host_required')
        mask=0x000f  # SEAL | SHRINK | GROW | WRITE
        fcntl.fcntl(fd,getattr(fcntl,'F_ADD_SEALS',1033),mask)
        need(fcntl.fcntl(fd,getattr(fcntl,'F_GET_SEALS',1034))&mask==mask,'seal_failed')
        os.lseek(fd,0,os.SEEK_SET)
        with open('/proc/self/fd/'+str(fd),'rb') as f:
            need(hashlib.file_digest(f,'sha256').hexdigest()==expected,'sealed_readback_failed')
        yield fd
    finally: os.close(fd)

@contextlib.contextmanager
def finish_transfer():
    # Do not let a stray terminal Ctrl-C kill the writer halfway through a transfer.
    sigs=(signal.SIGINT,signal.SIGHUP,signal.SIGTERM,signal.SIGQUIT)
    old={x:signal.getsignal(x) for x in sigs}
    try:
        for x in sigs: signal.signal(x,signal.SIG_IGN)
        yield
    finally:
        for x in sigs: signal.signal(x,old[x])

def outcome(p):
    # Capture only categorical status. Device replies can contain identifiers.
    raw=p.stdout
    if len(raw)>32768: return 'uncertain'
    if p.returncode or re.search(rb'FAILED|error:|cannot |could not |not allowed',raw,re.I):
        if re.search(rb'not allowed|denied|not permitted|flashing is not',raw,re.I): return 'refused'
        if re.search(rb'No such file|cannot load|could not load',raw,re.I): return 'client_input_error'
        return 'failed_or_uncertain'
    send=re.findall(rb"(?m)^Sending\s+'([^']+)'[^\n]*OKAY",raw)
    write=re.findall(rb"(?m)^Writing\s+'([^']+)'[^\n]*OKAY",raw)
    if send==write==[b'recovery_a'] and raw.find(b'Sending')<raw.find(b'Writing'):
        return 'acknowledged'
    return 'uncertain'

def stock_source(root):
    # The rescue path must survive loss of one copy or removal of the development tree.
    try: return media.load_stock_raw(root),'verified_raw'
    except (OSError,ValueError):
        try: return media.load_stock_archive(root),'verified_archive'
        except (OSError,ValueError): raise Stop('no_verified_stock_copy') from None

def write_once(r,target,meta,kind,archive):
    root=r.root
    serial=target[0]
    need(kind in ('probe','stock'),'unsupported_request')
    install=kind=='probe'
    enforce(meta,restoring=not install)
    if install:
        need(r.d['action']=='run' and r.d.get('precheck')=='parent_and_idle','no_live_precheck')
        need(not r.d['writes'],'probe_already_attempted')
        pc.recheck_prior(r,serial)
        pc.recheck_history(r)
        need(pc.load(root) is None,'unfinished_trial')
        pc.backup_kit(root,archive)
        media.load_stock(root)
        blob=r.probe
        digest=kit535.validate(blob,r.d['assembly'])
        need(digest==r.d['pc']['probe_sha256']==kit535.receipt(root,r.d['assembly']),'wrong_staged_image')
        say('R5.35 | Full TeamWin startup and ZIP installer. No automatic restart or restoration.')
        word='WRITE TWRP A'
        say('WARNING | Replace',r.d['prior_probe'],'on recovery_a with R5.35. This is the only fastboot write for the trial.')
        say('Startup may clear the bootloader message in misc, run queued commands or try to')
        say('remove read-only flags on all block devices before you see the menu.')
        say('TWRP or an installer can change slots, write firmware or erase data.')
        say('Keep the microSD out. In TWRP only test /sdcard/pdx535.zip from the ramdisk.')
        say('R5.35 stays on A. A failed write or boot can cost recovery access or data.')
        say('Have current off-phone backups, alternate sign-in, a charged phone and stable PC power.')
        say('Use this phone and a stable USB connection. B is untested. No OTA or other USB tools.')
        say('Keep the saved rescue kit and both Sony files. A normal boot will be checked first.')
    else:
        need(pc.bound(root,serial) in ('probe_pending','sony_pending'),'no_open_write')
        need(kit535.candidate(pc.load(root)['probe_sha256']),'wrong_trial_image')
        need(not any(x['image']=='stock' for x in r.d['writes']),'stock_already_attempted')
        blob,src=stock_source(root)
        r.d['restore_source']=src
        digest=media.STOCK
        word='RESTORE SONY A'
        say('Replace recovery_a with the original Sony .265 recovery only. Same handset required.')
        say('Do not continue if you changed firmware, slots or other partitions since this trial.')
    with sealed(blob,digest,candidate=digest if install else None) as fd:
        r.stage('confirm_'+kind)
        need(authorize(word)==word,'consent_required')
        # Save a private checkpoint BEFORE dispatch. Losing the terminal leaves the
        # independent restore command available without an Android session.
        r.stage('recheck_'+kind)
        slots.recheck(serial,target,meta,restoring=not install)
        if install:
            pc.recheck_prior(r,serial)
            pc.recheck_history(r)
            need(pc.load(root) is None,'unfinished_trial')
            pc.backup_kit(root,archive)
            media.load_stock(root)
            need(kit535.receipt(root,r.d['assembly'])==digest,'r535_build_changed')
        else:
            need(pc.bound(root,serial) in ('probe_pending','sony_pending'),'no_open_write')
            need(kit535.candidate(pc.load(root)['probe_sha256']),'wrong_trial_image')
        record={'image':kind,'partition':'recovery_a','sha256':digest,'status':'dispatch_uncertain'}
        pc.mark(root,serial,'probe_pending' if install else 'sony_pending',digest if install else None)
        r.d['writes'].append(record)
        r.stage('writing_'+kind)
        with finish_transfer():
            # Retain a last moment device and state check after PC work.
            slots.recheck(serial,target,meta,restoring=not install)
            say('Writing recovery_a | 100 MiB | stay connected and wait for a result.')
            # Do not impose a kill timeout during a physical flash. This single
            # command never uses --force, a slot override, an erase or a reboot.
            try:
                proc=subprocess.run([FB,'flash','recovery_a','/proc/self/fd/'+str(fd)],
                        # Keep the workspace lock in the child if the PC terminal closes.
                        pass_fds=(fd,r.lock_fd),env=env(serial),cwd=pc.directory(root),
                        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        start_new_session=True)
            except (OSError,subprocess.SubprocessError):
                raise Stop('transfer_status_unknown') from None
            status=outcome(proc)
            record['status']=status
            if status=='acknowledged' and not install:
                pc.mark(root,serial,'sony_acknowledged')
            r.stage(kind+'_transfer_result')
    if install: r.probe=None
    say('Fastboot |',kind,status)
    need(status=='acknowledged','write_not_confirmed')

def restart(r,target,meta):
    serial=target[0]
    enforce(meta)
    say('Request an ordinary boot of Sony for readback. Release all buttons. Leave USB in.')
    r.stage('confirm_normal_restart')
    need(authorize('SONY')=='SONY','consent_required')
    slots.recheck(serial,target,meta)
    record={'status':'uncertain'}
    r.d['normal_restarts'].append(record)
    r.stage('normal_restart')
    try:
        p=subprocess.run([FB,'reboot'],env=env(serial),timeout=32,stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    except (OSError,subprocess.SubprocessError):
        raise Stop('normal_restart_uncertain') from None
    need(p.returncode==0 and b'OKAY' in p.stdout and b'FAILED' not in p.stdout,'normal_restart_uncertain')
    record['status']='acknowledged'
    r.stage('waiting_for_android')
