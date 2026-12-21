# SPDX-License-Identifier: GPL-2.0-only
"""R5.34 -> R5.35. Only temporary synthetic reports. No live transports."""
from pathlib import Path
import copy
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import kit534
import local534
import local535 as pc
import media58
import test_gate534 as previous
from test_gate528 import readback,report as bootloader_report
import test_trial534 as trial
from transport56 import Stop

ID=previous.ID
SAMPLE=previous.SAMPLE
def checksum(label): return hashlib.sha256(('fixture-535:'+label).encode('ascii')).hexdigest()
PIN=checksum('image')

def info(pin=PIN):
    abi=dict(objects=54,libraries=52,strong_imports=1400,versioned_strong_imports=900,weak_without_provider=0,
             loads_4096_and_16384=True,runtime_tested=False)
    return kit534.describe(pin,checksum('raw'),min(10800,media58.SIZE-1),checksum('packed'),
                           checksum('preview'),checksum('display'),abi)

def report(root,action='run',start=167,source=None):
    def data(boot):
        if source is None: return readback(boot)
        return dict(copy.deepcopy(source),boot_count=boot)
    parent=local534.history(root)
    status='matched' if action=='run' else 'unavailable'
    d=dict(release='R5.34',pc_release='R5.34',action=action,stage='complete',result='recorded',
           reason='observed_return',response='HOME',forced_return=False,observations=[],
           splash='MENU',startup_result='reported_menu_and_navigation',ui_error_code=None,
           accepts_external_zip=False,persistent_storage_install=False,zip_trial_scope='none',full_twrp_decision='hold',
           recovery_restoration='r534_retained',slot_change_requested=False,storage_controls=False,
           full_twrp_booted=False,trial_passed=True,arbitrary_zip=False,sony_storage_writable=False,
           pc=dict(probe_sha256=PIN),normal_restarts=[],writes=[],r533_review=parent,
           explicit_exit_supported=True,system_button_requests_restart=False,
           timer=dict(primary_seconds=120,fallback_seconds=150,activation_confirmed=False,restores_recovery=False),
           usb=dict(status='not_used_during_recovery'),
           preview=dict(source='operator',startup_visible=True,main_menu_seen=True,
                        timer_confirmed=False,independently_verified=False,general_installer_tested=False,
                        settings_and_advanced='YES',restart_now_tapped='YES'),
           timing=dict(reported_stall=False,forced=False,timer_confirmed=False),
           probe_installed=data(start+1),after_probe=data(start+2),
           storage=dict(sony_hashes='matched',reads=3 if action=='run' else 2,full_partition_check=False,
                        vs_r533=dict(before=status,probe_installed='matched',after_probe='matched')))
    if action=='run':
        d.update(before=data(start),r533_sample_before='matched',assembly=info(),assembly_match='matched_pc_build',
                 prior_probe='R5.33',previous_sha256=parent["probe_sha256"],precheck='parent_and_idle',
                 writes=[dict(image='probe',partition='recovery_a',sha256=PIN,status='acknowledged')],
                 normal_restarts=[dict(status='acknowledged')],
                 native=bootloader_report(root)['native'])
        d['pc'].update(sony_sha256=media58.STOCK,bytes_each=media58.SIZE,sealed_buffers_checked=True,
                       local_rescue_kit='matched',probe_key_matches_sony=False)
    elif action!='observe': raise ValueError('unsupported test action')
    return d

def seed(root,serial,action='run'):
    """Build the R5.25/R5.27/R5.28/R5.29/R5.30/R5.31/R5.33/R5.34 chain in an empty test directory only."""
    previous.seed(root,serial)
    path=root/'pdx256-r534-synthetic'/'review.json'
    path.parent.mkdir(mode=0o700)
    if local534.load(root) is not None: raise AssertionError('seed requires an empty fixture')
    kit534.receipt(root,info(),publish=True)
    local534.mark(root,serial,'probe_pending',PIN)
    local534.publish(path,report(root,action))
    return path

class Gate(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.path=seed(self.root,ID)
        self.raw=self.path.read_bytes()
        self.guard=types.SimpleNamespace(root=self.root,d={
            'r534_review':pc.history(self.root),'before':readback(169),
            'pc':{'probe_sha256':checksum('next')},'prior_probe':'R5.34','previous_sha256':PIN})
        self.receipt=local534.directory(self.root)/kit534.RECEIPT
    def test_parent_pin_is_local(self):
        self.assertEqual(pc.prior(self.root,ID),('R5.34',PIN))
        with self.assertRaisesRegex(Stop,'identity_or_checkpoint'): pc.prior(self.root,'OTHER-HANDSET')
        pc.recheck_prior(self.guard,ID)
        self.guard.d['pc']['probe_sha256']=PIN
        with self.assertRaisesRegex(Stop,'wrong_build_pair'): pc.recheck_prior(self.guard,ID)
    def test_pinned_overlay(self):
        d=json.loads(self.raw)
        self.assertEqual(d['assembly']['overlay_sha256'],'55cbfcee51e56095e9d9aad2a574009ec94da4bfb30497f48b288860cf318429')
        d['assembly']['overlay_sha256']=previous.info()['overlay_sha256']
        local534.publish(self.path,d)
        local534.publish(self.receipt,d['assembly'])
        with self.assertRaisesRegex(Stop,'r534_checkpoint_changed'): pc.prior(self.root,ID)
        with self.assertRaisesRegex(Stop,'r534_completed_review_mismatch'): pc.history(self.root)
    def test_completed_menu(self):
        result=pc.history(self.root)
        self.assertEqual(result['report_sha256'],hashlib.sha256(self.raw).hexdigest())
        self.assertEqual((result['route'],result['boot_count'],result['sample_sha256']),('MENU',169,SAMPLE))
        self.assertTrue(result['navigation_passed'])
        self.assertEqual((result['settings_and_advanced'],result['android_reads']),('YES',3))
        pc.recheck_history(self.guard)
        for value in ('YES','NO','?'):
            d=json.loads(self.raw)
            d['preview']['restart_now_tapped']=value
            local534.publish(self.path,d)
            self.assertEqual(pc.history(self.root)['restart_now_tapped'],value)
            if value!='YES':
                with self.assertRaisesRegex(Stop,'review_changed'): pc.recheck_history(self.guard)
    def test_binding_must_match_parent_image(self):
        checkpoint=self.root/local534.RETURN/local534.BIND
        d=json.loads(checkpoint.read_bytes())
        for key,value in (('phase','stock_verified'),('phase','sony_pending'),('probe_sha256',previous.PIN),('usb','0'*64)):
            local534.publish(checkpoint,dict(d,**{key:value}))
            with self.assertRaises(Stop): pc.prior(self.root,ID)
        checkpoint.unlink()
        with self.assertRaisesRegex(Stop,'r534_identity_or_checkpoint'): pc.prior(self.root,ID)
    def test_receipt_rechecked_independently(self):
        for key,value in [('profile','other'),('installer_enabled',True),('sha256',previous.PIN),('mount_actions',True),('automatic_scripts',True),('supervisor_sha256','f'*64),
                          ('original_teamwin_main',True),('xml',{}),('abi',{}),('pages',[]),
                          ('preview_sha256',kit534.prev.UI_SHA),('minui_sha256',kit534.prev.DISPLAY_SHA),
                          ('ramdisk_bytes',0),('development_verified',1),('header',3)]:
            local534.publish(self.receipt,dict(info(),**{key:value}))
            with self.assertRaises(Stop): pc.prior(self.root,ID)
            with self.assertRaises(Stop): pc.history(self.root)
        local534.publish(self.receipt,dict(info(),preview_sha256=checksum('other')))
        with self.assertRaisesRegex(Stop,'review_mismatch'): pc.history(self.root)
        self.receipt.unlink()
        with self.assertRaisesRegex(Stop,'checkpoint_changed'): pc.prior(self.root,ID)
    def test_observe_requires_parent_and_all_samples(self):
        d=report(self.root,'observe')
        local534.publish(self.path,d)
        self.assertEqual(pc.history(self.root)['android_reads'],2)
        for vals in (dict(before=readback(167)),dict(writes=[{}]),dict(assembly=info()),
                     dict(probe_installed=readback(169)),dict(r533_review=None)):
            local534.publish(self.path,dict(d,**vals))
            with self.assertRaisesRegex(Stop,'review_mismatch'): pc.history(self.root)
        local534.publish(self.path,d)
        (self.root/'pdx256-r533-synthetic'/'review.json').unlink()
        with self.assertRaisesRegex(Stop,'review_mismatch'): pc.history(self.root)
    def test_operator_stop_never_counts(self):
        d=json.loads(self.raw)
        d.update(result='stopped',stage='watching',reason='operator_stop')
        local534.publish(self.path,d)
        with self.assertRaisesRegex(Stop,'r534_completed_review_mismatch'): pc.history(self.root)
    def test_no_incomplete_or_faulted_evidence(self):
        for key,value in [
            ('action','observe'),('stage','watching'),('response','MANUAL'),('forced_return',True),
            ('startup_result','reported_menu'),('observations',['panic']),('ui_error_code','E78'),
            ('splash','PAGE'),('zip_trial_scope','SD'),('full_twrp_decision','pass'),
            ('accepts_external_zip',True),('persistent_storage_install',True),
            ('trial_passed',False),('trial_passed',1),('arbitrary_zip',True),('sony_storage_writable',True),
            ('preview.settings_and_advanced','NO'),('preview.settings_and_advanced','?'),
            ('preview.main_menu_seen',False),('preview.main_menu_seen',1),('full_twrp_booted',True),
            ('preview.independently_verified',True),('preview.timer_confirmed',True),('timer.activation_confirmed',True),
            ('timer.primary_seconds',150),('timer.fallback_seconds',120),('usb.status','connected'),
            ('system_button_requests_restart',True),('explicit_exit_supported',False),
            ('card',{}),('expected_zip_code',None),('zip_trial',{}),('after_card',{}),
            ('preview.restart_now_tapped','true'),('preview.startup_visible',False),
            ('preview.source','unknown'),('preview.general_installer_tested',True),('timing.forced',True),
            ('timing.reported_stall',True),('after_probe.samples.blocks',13),('last_stage_before_abort','touch'),
            ('after_probe.boot_count',170),('probe_installed.boot_count',True),('before.boot_count',166),
            ('probe_installed.samples.code','7000'),('after_probe.samples.sha256','b'*64),
            ('after_probe.checks.recovery_a','stock'),('after_probe.checks.recovery_b','probe'),
            ('after_probe.checks.ota_after','review'),('probe_installed.checks.inflight_before','review'),
            ('before.checks.bcb_2048_before','unknown'),('before.checks.boot_a','skipped'),
            ('before.checks.init_boot_a','different'),('probe_installed.reason_hints.android','fault'),
            ('after_probe.reason','panic_or_watchdog'),('before.reason_hints.bootloader','fault'),
            ('probe_installed.android_flash','0'),('after_probe.android_color','orange'),
            ('after_probe.dsu','normal'),('before.review',['recovery_b']),
            ('storage.sony_hashes','different'),('storage.reads',2),('storage.vs_r533.before','unavailable'),
            ('assembly.sha256','b'*64),('assembly.unrestricted_startup',True),
            ('assembly.bootloader_message_clear',True),('assembly.parsed_pages',85),
            ('assembly.automatic_scripts',True),('assembly.adapted_upstream_theme',False),('assembly.overlay_sha256','b'*64),
            ('assembly.installer_enabled',True),('assembly_match','recorded_on_pc'),
            ('pc.probe_sha256',previous.PIN),('pc.probe_key_matches_sony',True),
            ('native.install.values.current-slot','b'),('native.install.values.unlocked','no'),
            ('writes',[]),('normal_restarts',[]),('slot_change_requested',True),
            ('r533_review.route','NAV'),('r533_review.report_sha256','0'*64),
            ('r533_sample_before','unavailable'),('previous_sha256','0'*64),
            ('recovery_restoration','stock_a_b_readback_matched')]:
            with self.subTest(key=key):
                d=json.loads(self.raw)
                path=key.split('.')
                node=d
                for k in path[:-1]: node=node[k]
                node[path[-1]]=value
                local534.publish(self.path,d)
                with self.assertRaisesRegex(Stop,'r534_completed_review_mismatch'):
                    pc.history(self.root)
    def test_reject_conflicting_ancestry(self):
        d=json.loads(self.raw)
        d['r533_review']['outputs_verified']=False
        local534.publish(self.path,d)
        with self.assertRaisesRegex(Stop,'review_mismatch'): pc.history(self.root)
        self.path.write_bytes(self.raw)
        old=self.root/'pdx256-r533-synthetic'/'review.json'
        d=json.loads(old.read_bytes())
        d['splash']='ONE'
        local534.publish(old,d)
        with self.assertRaisesRegex(Stop,'review_mismatch'): pc.history(self.root)
    def test_handset_bound_to_both_trials(self):
        older=self.root/previous.local533.RETURN/previous.local533.BIND
        d=json.loads(older.read_bytes())
        previous.local533.publish(older,dict(d,usb='0'*64))
        with self.assertRaises(Stop): pc.prior(self.root,ID)
    def test_newer_reports(self):
        alt=self.root/'pdx256-r534-z'/'review.json'
        alt.parent.mkdir(mode=0o700)
        for other in (dict(action='run',result='stopped',writes=[],reason='r2_outstanding_or_unknown'),
                      dict(action='run',result='stopped',writes=[],reason='unfinished_trial',stage='before'),
                      dict(action='check'),dict(action='prepare'),dict(action='verify')):
            local534.publish(alt,other)
            pc.recheck_history(self.guard)
        local534.publish(alt,dict(action='observe',result='stopped',writes=[],reason='unusual_android_return'))
        with self.assertRaisesRegex(Stop,'r534_completed_review_mismatch'): pc.history(self.root)
        alt.chmod(0o644)
        with self.assertRaisesRegex(Stop,'mismatch'): pc.history(self.root)
    def test_duplicate_keys_and_untrusted_reports(self):
        self.path.write_bytes(b'{"splash":"MENU",'+self.raw[1:])
        with self.assertRaisesRegex(Stop,'r534_completed_review_mismatch'): pc.history(self.root)
        self.path.write_bytes(self.raw)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(Stop,'mismatch'): pc.history(self.root)
        self.path.chmod(0o600)
        outside=self.path.with_name('alternate')
        self.path.rename(outside)
        self.path.symlink_to(outside)
        with self.assertRaisesRegex(Stop,'mismatch'): pc.history(self.root)
    def test_parent_abi_checks(self):
        for field,value in [('libraries',63),('strong_imports',0),('versioned_strong_imports',1600),
                            ('versioned_strong_imports',False),('objects',55),('weak_without_provider',-1),
                            ('loads_4096_and_16384',False),('runtime_tested',True)]:
            row=json.loads(self.raw)
            row['assembly']['abi'][field]=value
            local534.publish(self.receipt,row['assembly'])
            local534.publish(self.path,row)
            with self.assertRaises(Stop): pc.prior(self.root,ID)
            with self.assertRaises(Stop): pc.history(self.root)
    def test_mismatched_observe(self):
        alt=self.root/'pdx256-r534-z'/'review.json'
        alt.parent.mkdir(mode=0o700)
        for item in [dict(probe_installed=readback(168)),dict(after_probe=readback(169)),
                     dict(preview={}),dict(response='HOME')]:
            local534.publish(alt,dict(action='run',result='stopped',writes=[],**item))
            with self.assertRaises(Stop): pc.history(self.root)
    def test_no_ui_evidence(self):
        self.path.unlink()
        with self.assertRaisesRegex(Stop,'r534_completed_review_required'): pc.history(self.root)
    def test_pending_or_failed_write_never_skipped(self):
        alt=self.root/'pdx256-r534-z'/'review.json'
        alt.parent.mkdir(mode=0o700)
        for row in (dict(action='run',result='stopped',writes=[dict(image='probe')]),
                    dict(action='run',result='incomplete',writes=[],watching_utc='later'),
                    dict(action='run',result='stopped')):
            local534.publish(alt,row)
            with self.assertRaises(Stop):pc.history(self.root)
    def test_current_phone_readback(self):
        d=self.guard.d
        for key,value in [('sha256','c'*64),('status','incomplete'),('blocks',13),('code','0000')]:
            d['before']=readback(169)
            d['before']['samples'][key]=value
            with self.assertRaisesRegex(Stop,'r534_live_sample_mismatch'): pc.recheck_history(self.guard)
        d['before']=readback(168)
        with self.assertRaisesRegex(Stop,'r534_report_boot_mismatch'): pc.recheck_history(self.guard)
        d['before']=readback(170)
        pc.recheck_history(self.guard)
        for key,bad in [('checks.inflight_after','review'),('checks.recovery_a','stock'),
                        ('checks.recovery_b','probe'),('reason_hints.bootloader','fault'),
                        ('android_color','orange'),('dsu','normal'),('review',['problem']),
                        ('checks.boot_a','skipped'),('reason','panic_or_watchdog')]:
            item=readback(170)
            if '.' in key:
                a,b=key.split('.')
                item[a][b]=bad
            else: item[key]=bad
            d['before']=item
            with self.assertRaisesRegex(Stop,'r534_live_readback_mismatch'): pc.recheck_history(self.guard)
    def test_independent_return(self):
        checkpoint=self.root/local534.RETURN/local534.BIND
        blob=checkpoint.read_bytes()
        self.assertIsNone(pc.load(self.root))
        pc.directory(self.root,True)
        pc.mark(self.root,ID,'probe_pending',checksum('next'))
        self.receipt.unlink()
        self.path.unlink()
        self.assertEqual(pc.bound(self.root,ID),'probe_pending')
        for phase in ['sony_pending','sony_acknowledged','stock_verified']:
            pc.mark(self.root,ID,phase)
        self.assertEqual(checkpoint.read_bytes(),blob)
    def test_protocol_uses_live_simulator(self):
        f=trial.Flow('test_widgets_and_recovery')
        f.setUp()
        f.sample_bytes[8]=9
        try:
            (local534.directory(f.root)/kit534.RECEIPT).unlink()
            f.fakeinfo=info(trial.test_media58.digest(f.probe))
            kit534.receipt(f.root,f.fakeinfo,publish=True)
            f.go(trial.ENTER+trial.VIEW,0)
            self.assertEqual(pc.history(f.root)['route'],'MENU')
            self.assertEqual(pc.prior(f.root,ID),('R5.34',f.fakeinfo['sha256']))
            f.go(trial.VIEW,0,'observe')
            self.assertEqual(pc.history(f.root)['action'],'observe')
            f.go(['HOME','E78'],0,'observe')
            with self.assertRaises(Stop): pc.history(f.root)
        finally: f.doCleanups()

if __name__=='__main__': unittest.main()
