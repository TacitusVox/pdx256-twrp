# SPDX-License-Identifier: GPL-2.0-only
"""Attended TeamWin trial. Fastboot targets only recovery A. Recovery itself can write other partitions."""
import time
import shutil
import kit535
import prompts535 as prompts
import shlex
import markers515
import samples521
import subprocess
import local535 as pc
import media58 as media
import native535 as native
import phone526 as android
import slot56 as slots
import sony56 as sony
import transport56 as usb
from transport56 import Stop
from local535 import need,say

RESCUE='python3 -I "$HOME/xperia-265/pdx256-r535-return/pdx256-r535.zip"'
RESTORE=RESCUE+' restore'
VERIFY=RESCUE+' verify --with-root'
OBSERVE=RESCUE+' observe --with-root'

def continuation(r,cmd):
    # When the incremental launcher assembles the operator in a temporary
    # directory, its path disappears at exit. Prefer the persistent copy
    # after asserting that the saved and running archives match exactly.
    if getattr(r,'use_running_kit',False):
        try:
            saved=pc.read(pc.directory(r.root),pc.KIT,20<<20)
            if saved and saved==r.running_kit.read_bytes():
                return cmd
        except (OSError,ValueError,Stop):
            pass
        # An independent verified rescue copy may be running elsewhere.
        return 'python3 -I '+shlex.quote(str(r.running_kit))+cmd[len(RESCUE):]
    return cmd

def choose(prompt,*words):
    try:
        answer=prompts.ask(prompt,words)
    except prompts.TooManyResponses:
        raise Stop('three_unexpected_responses') from None
    if answer is None:
        raise Stop('operator_stop')
    return answer

def pc_check(r,archive):
    need(archive.is_file(),'use_the_zip')
    say('PC only | Checking both Sony backups and the R5.35 TeamWin startup and ZIP installer.')
    say('R5.1f source |', r.root.joinpath(*kit535.TEAMWIN_PATH))
    say('Keep this original recovery.img intact. The PC checks it before creating the R5.35 image.')
    say('Full TeamWin menus are live. Use only /sdcard/pdx535.zip from recovery RAM.')
    say('No automatic restart. The PC installation replaces recovery A until restored.')
    say('TWRP may act before showing a menu. Keep off-device backups and avoid pending updates.')
    if r.d['action'] in ('check','run'):
        say('Use a direct USB cable to the PC. No dock or external display.')
    if r.d['action']=='run':
        say('Keep USB in and Android unlocked. Wait for INSTALL before powering off.')
    need(shutil.disk_usage(r.root).free>=2<<30,'pc_space_low')
    try:
        stock=media.load_stock(r.root)
        with native.sealed(stock,media.STOCK): pass
        del stock
    except (OSError,ValueError): raise Stop('check_r55_archive_and_r57_sony_file') from None
    try:
        first=r.d['action']=='prepare'
        if not first: kit535.prepared(r.root)
        r.probe,details=kit535.create(r.root,r.path.parent)
        digest=kit535.validate(r.probe,details)
        with native.sealed(r.probe,digest,candidate=digest): pass
        need(kit535.receipt(r.root,details,publish=first)==digest,'r535_build_changed')
    except FileNotFoundError:
        if not r.root.joinpath(*kit535.TEAMWIN_PATH).is_file():
            raise Stop('need_original_r51f_recovery_image') from None
        raise Stop('need_original_r54_and_twrp_avb_files_or_full_link') from None
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        code=str(exc)
        if code=='r51f_original_recovery_image_required':
            raise Stop('need_original_r51f_recovery_image') from None
        if not (code and code.isascii() and code.replace('_','').isalnum() and len(code)<=64):
            code='check_r54_image_and_twrp_avb_files'
        raise Stop('assembly_'+code) from None
    r.d['assembly']=details
    r.d['saved_prefix']=samples521.saved(r.root)
    say('Optional saved Sony super prefix |',r.d['saved_prefix']['status'],
        '| The live Sony check still runs for installation.')
    pc.backup_kit(r.root,archive)
    r.d['pc']={'probe_sha256':digest,'sony_sha256':media.STOCK,'bytes_each':media.SIZE,
               'sealed_buffers_checked':True,'local_rescue_kit':'matched','probe_key_matches_sony':False}
    r.d['assembly_match']='recorded_on_pc' if first else 'matched_pc_build'
    if 'abi' in details:
        say('PASS |',details['parsed_pages'],'page definitions,',
            details['entries'],'ramdisk entries and',details['abi']['strong_imports'],'required imports checked offline.')
    say('Verified the development image | SHA-256',digest)
    say('PASS | Local candidate recorded.' if first else 'PASS | Local build reproduced byte for byte.')
    say('PASS | Stock copies and R5.35 rescue ZIP checked.')
    say('This image has a development signature. Sony acceptance is unproven.')
    say('Saved the R5.35 rescue ZIP in',pc.directory(r.root))

def fault(d):
    return d['reason']=='panic_or_watchdog' or 'fault' in d.get('reason_hints',{}).values()


def settling(b):
    # The exact boot 150 transition. Other skipped hashes or errors do not qualify.
    c=b['checks']
    parts={'recovery_a','recovery_b','boot_a','init_boot_a','vendor_boot_a','vbmeta_a'}
    return (not fault(b) and c.get('inflight_before')=='review' and
            c.get('inflight_after')=='clear' and
            set(b['review'])==parts|{'inflight_before'} and
            all(c.get(k)=='skipped' for k in parts))

def read_phone(r,serial,pin,label):
    prior=None
    for attempt in range(2):
        actual,b=android.sample(serial,pin)
        need(actual==serial,'different_android_device')
        timing=b.pop('_anchor',({}, {}, None))
        r.d[label]=b
        r.stage(label+'_readback')
        if prior is not None:
            need(all(prior[k]==b[k] for k in ('boot_count','dsu','android_color','android_flash','android_lock')),
                 'android_changed_during_recheck')
        if (attempt==0 and label in ('probe_installed','after_probe') and
                pin==r.d['pc']['probe_sha256'] and settling(b)):
            check_binding(r,serial)
            prior=b
            r.d.setdefault('read_only_rechecks',{})[label]=b
            r.stage(label+'_settling')
            say('The modem helper cleared during the check. The first read skipped the hashes.')
            say('Stay in Android with USB in. Rechecking once in 12 seconds. No new write or reboot.')
            time.sleep(12)
            check_binding(r,serial)
            continue
        if any(b['checks'].get('inflight_'+k)!='clear' for k in ('before','after')):
            if b['checks'].get('recovery_a')=='skipped':
                say('Partition hashes were skipped. That does not establish an image mismatch.')
            raise Stop('r2_outstanding_or_unknown')
        return b,timing
    raise Stop('readback_incomplete')

def require_pair(b,reason):
    c=b['checks']
    need(not b['review'] and c['recovery_a']=='probe' and c['recovery_b']=='stock',reason)

def fresh(r):
    need(pc.load(r.root) is None,'unfinished_trial')
    need(r.d['pc']['probe_sha256']==kit535.prepared(r.root),'wrong_build_pair')
    r.d['r534_review']=pc.history(r.root)
    evidence=r.d['r534_review']
    say('R5.34 report |',evidence['route'],'| checking the live Sony return before any write.')
    need(evidence['route']=='MENU' and evidence['navigation_passed'] is True and evidence['probe_sha256']!=r.d['pc']['probe_sha256'],'wrong_build_pair')
    say('R5.34 TeamWin navigation and Sony return matched the prior build.')
    usb.tools()
    slots.idle()
    serial=sony.identity()
    sony.single_device(serial)
    r.d['prior_probe'],r.d['previous_sha256']=pc.prior(r.root,serial)
    r.d['previous_return']=pc.previous.prior_510(r.root,serial)
    r.d['earlier_return']=pc.previous.prior_return(r.root,serial)
    a,_=read_phone(r,serial,r.d['previous_sha256'],'before')
    require_pair(a,'parent_or_companion_mismatch')
    pc.recheck_prior(r,serial)
    need(not fault(a),'unexpected_panic_before_trial')
    r.d['r534_sample_before']=prior_sample(r.d,a.get('samples',{}))
    say('Sony samples vs R5.34 |',r.d['r534_sample_before'])
    pc.recheck_history(r)
    r.d.update(precheck='parent_and_idle')
    say('PASS |',r.d['prior_probe'],'on recovery A, Sony on B. R2, Magisk and idle checks matched.')
    return serial

def install(r,serial,archive):
    r.stage('power_off_install')
    say()
    say('1 / INSTALL   |   FIRST power-off. Fastboot takes Volume UP alone.')
    say('Use the same phone. Have current backups, a charged phone and steady PC power.')
    say('Hold off on updates. Stop if a transfer or system update is in progress.')
    say('Unplug USB. Choose Power off in Android. Wait until fully off. Do not press keys yet.')
    say('Once fully off, remove the microSD if present and reinsert the tray. Leave the card out.')
    choose('PC | Confirm fully off, unplugged and microSD removed.','OFF')
    sony.disconnected()
    slots.idle()
    r.stage('waiting_native_install')
    say('FASTBOOT | Hold Volume UP alone and connect USB directly to the PC. Release Volume UP.')
    say('Leave it connected. Wait for the PC to find the phone. Do not press Power.')
    target=native.wait_usb(serial)
    meta=native.survey(r,target,'install')
    native.write_once(r,target,meta,'probe',archive)
    native.restart(r,target,meta)
    say()
    say('2 / NORMAL BOOT   |   Keep USB in. Release all buttons and let Sony Android start.')
    say('Unlock to the home screen. Give Sony about 30 seconds to settle. Do not power off yet.')
    say('After HOME the PC must verify the image and start its monitor. Keep USB in.')
    choose('PC | At the unlocked Sony home screen? Type HOME and leave Android running.','HOME')
    r.stage('post_home_readback')
    say('WAIT | Keep Android on and connected. Checking the new recovery.')
    b,_=read_phone(r,serial,r.d['pc']['probe_sha256'],'probe_installed')
    check_binding(r,serial)
    require_pair(b,'probe_or_companion_mismatch')
    compare(r,'before','probe_installed')
    need(prior_sample(r.d,b.get('samples',{}))=='matched','r534_sample_after_install_mismatch')
    need(not r.d['observations'],'unusual_android_return')
    native.stock_source(r.root)
    r.d['recovery_restoration']='r535_retained'
    r.stage('probe_installed_checked')
    say('Readback matched R5.35 on A and Sony on B. Leave the phone connected.')

def check_binding(r,serial):
    need(pc.bound(r.root,serial)=='probe_pending' and
         pc.load(r.root)['probe_sha256']==r.d['pc']['probe_sha256']==kit535.prepared(r.root),
         'r535_checkpoint_changed')

def compare(r,x,y):
    issues=r.d.setdefault('observations',[])
    a,b=r.d[x],r.d[y]
    if b['boot_count']-a['boot_count']!=1: issues.append(y+'_boot_count')
    if fault(b): issues.append(y+'_panic_or_watchdog')
    for k in ['dsu','android_lock','android_flash','android_color']:
        if a[k]!=b[k]: issues.append(y+'_'+k+'_changed')

def close_if_stock(r,serial,data):
    need(pc.bound(r.root,serial) in pc.STATES,'wrong_session')
    c=data['checks']
    need(c['recovery_a']=='stock' and c['recovery_b']=='stock','stock_readback_missing')
    r.d['recovery_restoration']='stock_a_b_readback_matched'
    need(not data['review'],'sony_readback_needs_review')
    pc.mark(r.root,serial,'stock_verified')
    say('VERIFIED | Sony .265 A running. Both recovery partitions match their original SHA-256.')
    say('Sampled boot files and idle checks match. No test of a full firmware restore is implied.')
    if fault(data): raise Stop('sony_panic_needs_review')

def recover(r,target,meta,archive):
    serial=target[0]
    phase=pc.bound(r.root,serial)
    need(phase!='stock_verified','stock_already_verified')
    if phase=='sony_acknowledged':
        say('A prior stock transfer was acknowledged. No second write. Request normal Sony boot for readback.')
    else:
        native.write_once(r,target,meta,'stock',archive)
    native.restart(r,target,meta)
    if r.d['action']=='restore':
        say('After Sony starts, unlock, check a local file, then run the separate readback')
        say(continuation(r,VERIFY))
        r.d['recovery_restoration']='stock_acknowledged_verify_on_sony'
        return
def restore_only(r,archive):
    # No adb, prior Android session, test runner, probe file or Git tree required.
    d=pc.load(r.root)
    need(d is not None and d['phase']!='stock_verified','no_unfinished_trial')
    need(kit535.candidate(d['probe_sha256']),'wrong_trial_image')
    say('Stock recovery A return only. Use the same phone already in idle native fastboot.')
    say('If a transfer may still be active, end this command with STOP. Never run a second writer.')
    choose('Confirm idle native fastboot with no other transfer.','IDLE')
    target=slots._target()
    pc.bound(r.root,target[0])
    meta=native.survey(r,target,'rescue')
    recover(r,target,meta,archive)

def elapsed(started):
    return max(0,int(time.monotonic()-started))

GUIDE="""\a
3 / MONITOR READY   |   Now unplug. Leave USB out until Sony Android returns.

  1. Power off normally. Keep the microSD out. Once fully off, hold Volume DOWN
     and press Power. Release BOTH at SONY. No second OFF, START or AUTO.
  2. TeamWin has live controls. Choose Keep Read Only if offered.
     Tap Install. Find /sdcard/pdx535.zip. Use Up A Level then sdcard if needed.
     This ZIP is in recovery RAM. A 0 MB storage label can appear.
  3. Check folder /sdcard, file pdx535.zip, queue of ONE. Enable Zip signature
     verification. Leave automatic reboot, reflash and injection OFF.
     Swipe to confirm Flash only for this one package. Never interrupt a write.
  4. Look for 'Zip signature verified successfully.', 'PDX535 PASS' and
     'Successful'. If it fails, note the message. Do not retry or wipe.
     When idle, tap Reboot System or Home > Reboot > System. Decline the TWRP app.
     No automatic return. Leave slot buttons alone.
  5. After Sony Android returns, unlock, reconnect USB and wait 30 seconds.
     Type HOME. Use MANUAL instead if you forced the restart.

  Wrong file, update, wipe, format, No OS warning or unexpected prompt?
  Do not swipe or interrupt any activity. Enter STOP here for review.
  Only for an idle, unchanged SONY logo for FIVE full minutes, use STUCK.
MONITOR READY   |   Unplug now.
"""

def prior_sample(d,sample):
    old=d.get('r534_review',{}).get('sample_sha256')
    if not old or sample.get('status')!='complete':
        return 'unavailable'
    return 'matched' if sample.get('sha256')==old else 'different'

def record_result(d,answer):
    # The cable stays disconnected. Android can verify its own return and
    # recovery image, but a RAM-only package leaves no persistent install log.
    d['splash']='LOGO' if answer=='SONY' else answer
    d['trial_passed']=False
    d['full_twrp_booted']=True if answer=='MENU' else None
    d['startup_result']={'MENU':'reported_menu','PAGE':'reported_other_page',
                         'ERROR':'reported_error'}.get(answer,'inconclusive')
    d['zip_trial']=dict(source='operator',independently_verified=False,
        main_menu_seen=answer=='MENU',path='/sdcard/pdx535.zip',api=3,
        signature_verified=None,pass_and_successful=None,reboot_system=None,
        ab_install_tested=False,firmware_install_tested=False)

def storage(d):
    stages=('before','probe_installed','after_probe')
    prior={k:prior_sample(d,d.get(k,{}).get('samples',{})) for k in stages}
    reads=[d[k].get('samples',{}) for k in stages if k in d]
    seen={item.get('sha256') for item in reads if item.get('status')=='complete'}
    status=('different' if len(seen)>1 else
            'matched' if len(seen)==1 and all(item.get('status')=='complete' for item in reads)
            else 'unavailable')
    return dict(vs_r534=prior,sony_hashes=status,reads=len(reads),full_partition_check=False)

def stuck():
    say('Only for an idle, unchanged SONY logo for FIVE full minutes after button release.')
    say('If Android started, let it finish. If an install, update or transfer may be active,')
    say('or you saw anything beyond the logo, type STOP and do not interrupt the phone.')
    choose('PC | Confirm only the frozen SONY logo for five minutes with no activity.','IDLE')
    say('Only if still frozen on that logo, with USB out, hold Power and Volume UP.')
    say('After THREE vibrations release both. Once off, use Power ALONE for Android.')
    say('If Android also stalls, type STOP. Do not repeat the test.')
    choose('PC | Unlock Sony Android, reconnect USB, wait 30 seconds, then type HOME or STOP','HOME')

def observe(r,serial):
    d=r.d
    check_binding(r,serial)
    say('WAIT | Starting the monitor. Keep USB connected and Android running.')
    r.stage('arming')
    started=time.monotonic()
    d.update(watching_utc=pc.now(),usb=dict(status='not_used_during_recovery'))
    r.stage('watching')
    say(GUIDE)
    while True:
        report=choose('PC | After unlocking Sony Android, or a five-minute idle SONY stall',
                      *prompts.RETURN_CHOICES)
        sec=elapsed(started)
        if report!='STUCK' or sec>=300: break
        say('Too early. Wait five full minutes from releasing the buttons. Never interrupt activity.')
    d.update(response=report,seconds_from_pc_watch=sec,forced_return=report=='MANUAL')
    r.stage('return_answer')
    if report=='STUCK':
        stuck()
        d['forced_return']=True
    say('MENU = TeamWin main menu seen, even if installation failed. PAGE = another page only.')
    say('LOGO = only SONY. BLACK = a dark screen. ERROR = an error before the main menu.')
    answer=choose('PC | What did you see?',*prompts.SCREEN_CHOICES)
    record_result(d,answer)
    r.stage('recorded_screen')
    if answer=='MENU':
        t=d['zip_trial']
        t['signature_verified']=choose(
            'PC | Did only /sdcard/pdx535.zip run and show Zip signature verified successfully?', 'YES','NO','?')
        t['pass_and_successful']=choose(
            'PC | Did you see both PDX535 PASS and Successful?', 'YES','NO','?')
        t['reboot_system']=choose(
            'PC | Did you choose Reboot System?', 'YES','NO','?')
    r.stage('checking_android')
    check_binding(r,serial)
    b,_=read_phone(r,serial,d['pc']['probe_sha256'],'after_probe')
    check_binding(r,serial)
    require_pair(b,'unexpected_readback_after_probe')
    compare(r,'probe_installed','after_probe')
    d['marker_review']={'after_probe':markers515.compare(d['probe_installed']['markers'],b['markers'])}
    d['timing']=dict(status='operator_elapsed',reported_stall=report=='STUCK',
                     forced=d['forced_return'],watch_to_first_answer_s=sec)
    d['storage']=storage(d)
    say('TeamWin |',d['startup_result'],'| Sony edge samples',d['storage']['sony_hashes'])
    if d['storage']['sony_hashes']!='matched' or any(
           d['storage']['vs_r534'][k]!='matched' for k in ('probe_installed','after_probe')):
        d['observations'].append('sony_edge_samples_'+d['storage']['sony_hashes'])
    need(not d['observations'],'unusual_android_return')
    d.update(recovery_restoration='r535_retained',reason={'HOME':'observed_return','MANUAL':'forced_return','STUCK':'reported_stall'}[report])
    d['trial_passed']=(report=='HOME' and answer=='MENU' and all(
        d['zip_trial'][key]=='YES' for key in ('signature_verified','pass_and_successful','reboot_system')))
    if d['trial_passed']:
        d['startup_result']='reported_menu_and_signed_zip'
        say('TWRP PASS | You reported the menu and the signed RAM package result. Sony return checks matched.')
        say('Other ZIPs, A/B updates, Lineage installation and data decryption remain unverified.')
    else:
        say('TWRP REVIEW | Keep the report. Do not repeat the write or the phone test.')
    say('DONE | Stay in Android. TWRP remains installed on recovery A. No reinstall needed.')
    say('Keep the return folder and stock recovery copies. Avoid OTA or slot changes.')

def resume(r,action):
    d=pc.load(r.root)
    need(d is not None,'no_trial_checkpoint')
    serial=sony.identity()
    phase=pc.bound(r.root,serial)
    if action=='observe':
        say('Resume only BEFORE the recovery button test. If it already started, type STOP.')
        say('This trial has no automatic return. Do not leave a microSD in the phone.')
        say('WAIT | Keep USB in. The monitor starts after verification.')
        need(phase=='probe_pending','no_observable_install')
        native.stock_source(r.root)
        label='probe_installed'
        r.stage('post_home_readback')
    else:
        label='verification'
    pin=d['probe_sha256']
    need(kit535.candidate(pin),'wrong_trial_image')
    if action=='observe':
        need(pin==kit535.prepared(r.root),'r535_build_changed')
        r.d['r534_review']=pc.history(r.root)
    r.d['pc']={'probe_sha256':pin}
    data,_=read_phone(r,serial,pin,label)
    if phase=='probe_pending' and data['checks']['recovery_a']=='probe':
        if action=='observe': check_binding(r,serial)
        require_pair(data,'probe_or_companion_mismatch')
        need(not fault(data),'unexpected_panic_before_trial')
        r.d.update(reason='probe_verified',recovery_restoration='r535_retained')
        say('VERIFIED | TWRP R5.35 on recovery A, Sony on B. No reinstall needed.')
        say('Keep the return folder and both Sony copies. Stock recovery A restore remains separate.')
        if action=='observe':
            need(prior_sample(r.d,data.get('samples',{}))=='matched','r534_sample_after_install_mismatch')
            observe(r,serial)
    else:
        need(action=='verify','unexpected_observation_state')
        close_if_stock(r,serial,data)
        r.d['reason']='stock_verified'

def guidance(r,why):
    say('STOP |',why)
    if r.d['stage']=='watching':
        say('If still in recovery, leave USB out. Do not swipe, reflash or interrupt any activity.')
        say('If an unexpected prompt appeared, leave it untouched and note its exact wording.')
        say('Keep the return kit and report. Once back in Sony Android, use the read-only check')
        say(continuation(r,VERIFY))
        return
    if why=='pc_space_low':
        say('Make at least 2 GiB available under ~/xperia-265 before preparing the image.')
    if why in ('assembly_r535_build_required','r535_build_changed','assembly_r535_build_changed'):
        say('Keep the existing output. Use the PC build command first. Never edit the build records.')
    if why in ('r534_live_sample_mismatch','r534_live_readback_mismatch','r534_report_boot_mismatch'):
        say('The Sony readback does not match the earlier trial. Stay in Android. No new write.')
    if why=='r534_sample_after_install_mismatch':
        say('Sony samples could not be matched after installation. Stay in Android.')
        say('Do not start the button test or repeat the write. Keep the report for review.')
    if why in ('r534_completed_review_required','r534_completed_review_mismatch','r534_review_changed'):
        say('Keep the R5.34 review with UI PASS, the earlier reports and the R5.34 return folder.')
        say('Do not edit the report or repeat a test. Review the latest report.')
    if why in ('r534_checkpoint_changed','r534_identity_or_checkpoint','parent_or_companion_mismatch','r526_identity_or_checkpoint','r526_checkpoint_changed','prior_checkpoint_changed'):
        say('R5.35 needs the original R5.34 checkpoint and the same phone. Do not repeat a write.')
    if why=='unexpected_panic_before_trial':
        say('The last startup indicates a fault. Keep Sony running for diagnosis and save the report.')
    if why=='need_original_r51f_recovery_image' or why.startswith(('assembly_', 'need_original_r54')):
        say('Keep the successful full TeamWin link and its build report.')
        say('Keep the original R5.1f recovery.img at',r.root.joinpath(*kit535.TEAMWIN_PATH))
        say('Also keep the R5.4 lab image and TWRP AVB files. Never flash the R5.1f image.')
    if why=='r2_outstanding_or_unknown':
        say('Stay in Sony. R2 has a pending or unreadable operation. Never delete its record.')
        say('Read its state with python3 -I "$HOME/Downloads/Xperia-MSS-v15-R2-Trial.zip" auto-status')
    try: d=pc.load(r.root)
    except (Stop,OSError,ValueError):
        say('Keep all files. The checkpoint needs review. Do not start another transfer.')
        return
    if not d or d['phase']=='stock_verified':
        say('No open R5.35 transfer. Keep the phone as it is and review the result.')
        if r.d['stage']=='confirm_probe' and why in ('declined','three_unexpected_responses','interrupted'):
            say('No write was sent. If still in the same idle fastboot with just this phone,')
            say('return to normal Android using env -u ANDROID_SERIAL -u FASTBOOT_DEVICE /usr/bin/fastboot reboot')
        return
    if why=='r2_outstanding_or_unknown':
        say('A trial is open. Do not flash again. After resolving R2, check the current image with')
        say(continuation(r,VERIFY))
        if r.d['stage']=='probe_installed_readback' and d['phase']=='probe_pending':
            say('Only if verification confirms R5.35 and the button test has not started, continue with')
            say(continuation(r,OBSERVE))
        elif r.d['stage']=='after_probe_readback':
            say('The button test already happened. Keep this report. Do not repeat the test.')
        return
    # The image write has ended and the first Sony startup was requested.
    # An Android transport loss here predates the recovery monitor. No
    # retry, flash, forced restart or automatic interpretation of the test.
    if (r.d['stage'] in ('post_home_readback','probe_installed_settling')
            and d['phase']=='probe_pending' and kit535.candidate(d['probe_sha256'])
            and r.d['action'] in ('run','observe')
            and why in ('one_authorized_usb_phone_required','usb_read_interrupted',
                        'sony_read_failed','invalid_sony_readback','adb_unavailable',
                        'magisk_read_incomplete','interrupted','pc_or_transport_error')):
        say('The Sony check stopped before the monitor was ready. Do not flash again.')
        say('1. If powered off, press Power alone to start Sony. If already booting, let it finish.')
        say('2. Unlock this phone in Sony Android. Reconnect USB. Leave Android running.')
        say('3. Verify the current recovery without writing anything.')
        say(continuation(r,VERIFY))
        say('4. Only if R5.35 is verified and you never started the recovery button test, resume with')
        say(continuation(r,OBSERVE))
        say('Keep USB in until the monitor says you can unplug.')
        say('If recovery already started, keep the reports. Do not repeat the test.')
        return
    if why=='unfinished_trial' and d['phase']=='probe_pending':
        say('An R5.35 installation was already attempted. Do not run the installer again.')
        say('If normal Sony Android is running, unlock it and use the read-only command')
        say(continuation(r,VERIFY))
        say('If verified and you have not done the button test yet, resume with')
        say(continuation(r,OBSERVE))
        return
    if d['phase']=='sony_acknowledged':
        if why=='native_check_slot-successful_a':
            say('The stock write was acknowledged. The slot success flag is clear. Restart blocked.')
            say('Leave idle fastboot connected for review. Do not repeat the write.')
            return
        say('Stock transfer acknowledged. Do not reflash. Once back in Android, unlock and run')
        say(continuation(r,VERIFY))
        if why in ('declined','interrupted','three_unexpected_responses') and r.d['stage']!='normal_restart':
            say('Still in the same idle native fastboot? The return command can offer just the restart.')
            say(continuation(r,RESTORE))
        return
    if r.d['stage']=='confirm_normal_restart' and d['phase']=='probe_pending':
        say('R5.35 write acknowledged. Do not flash again. An ordinary boot is still needed.')
        say('Only if the same phone is alone in idle native fastboot with no transfer, run')
        say('env -u ANDROID_SERIAL -u FASTBOOT_DEVICE /usr/bin/fastboot reboot')
        say('Once unlocked in Android, run the read-only check')
        say(continuation(r,VERIFY))
        return
    if r.d['stage'] in ('writing_probe','writing_stock','probe_transfer_result','stock_transfer_result'):
        say('Write state needs review. Never interrupt a transfer. Do not retry, unplug or change slots.')
        say('Use the emergency instructions only after confirming the transfer has ended.')
    elif r.d.get('recovery_restoration')=='r535_retained' and r.d['stage'] not in ('confirm_stock','normal_restart'):
        say('R5.35 was verified on A. No install retry. If back in Android, stay there for review.')
        if r.d['stage'] in ('arming','probe_installed_checked'):
            say('If the recovery test never started, keep USB in and confirm the installed image with')
            say(continuation(r,VERIFY))
            say('Only if verified, resume from Sony Android using')
            say(continuation(r,OBSERVE))
    elif r.d['stage']=='waiting_for_android' and d['phase']=='probe_pending':
        say('The write was acknowledged. Do not repeat it. If Sony starts, unlock and verify with')
        say(continuation(r,VERIFY))
        say('Only after successful verification and before the button test, continue with')
        say(continuation(r,OBSERVE))
    else:
        say('Do not repeat the install. If back in Sony Android, unlock and check with')
        say(continuation(r,VERIFY))
    say('Keep the R5.35 return folder. Emergency stock return is separate and requires idle native fastboot.')

def run(root,action,count,archive):
    with pc.workspace(root) as fd:
        r=pc.Report(root,action,count)
        r.lock_fd=fd
        r.running_kit=archive
        r.use_running_kit=action in ('observe','restore','verify')
        try:
            if action=='restore': restore_only(r,archive)
            elif action in ('verify','observe'): resume(r,action)
            elif action in ('prepare','check','run'):
                pc_check(r,archive)
                if action!='prepare':
                    serial=fresh(r)
                    if action=='run':
                        install(r,serial,archive)
                        observe(r,serial)
                    else: say('CHECK complete. Remain on Sony. No changes requested.')
            else: raise Stop('bad_action')
            r.d['result']='recorded'
            r.stage('complete')
            rc=0
        except (OSError,ValueError,Stop,KeyboardInterrupt,EOFError,subprocess.SubprocessError,RuntimeError) as e:
            reason=str(e) if isinstance(e,Stop) else ('interrupted' if isinstance(e,(KeyboardInterrupt,EOFError)) else 'pc_or_transport_error')
            r.d.update(result='stopped',reason=reason)
            guidance(r,reason)
            r.stage(r.d['stage'])
            rc=2
        say('Report |',r.path)
        say('Share only that review.json after checking it. Keep local.json private.')
        return rc
