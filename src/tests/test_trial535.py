# SPDX-License-Identifier: GPL-2.0-only
"""Isolated protocol simulator. Fake transports, temporary files and fake input only."""
from pathlib import Path
import contextlib
import io
import json
import os
import sys
import subprocess
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import session535 as s
import phone526
import native535 as n
import local535 as pc
import local534 as previous
import test_gate535 as fixtures, kit535
import media58 as m
import slot56 as slots
import test_checks57
import test_media58
from transport56 import ADB,FB,Stop

ID='TEST-HANDSET-000'
ENTER=['OFF','WRITE TWRP A','SONY','HOME']
VIEW=['HOME','MENU','YES','YES','YES']
RESTORE=['IDLE','RESTORE SONY A','SONY']

class Flow(unittest.TestCase):
    def setUp(self):
        test_media58.Media.setUp(self)
        self.probe=test_media58.example(100)
        self.proof_mod={}
        self.capture=dict(status='unavailable',reason='missing',sysfs='absent',first_seen_ms=None)
        self.watches=[]
        self.watching=False
        self.arm_failure=False
        self.home_count=0
        self.delta=1
        self.codes='.'
        self.sample_bytes={i:9 for i in range(1,8)}
        self.action='run'
        parent=self
        self.parent_pin=fixtures.PIN
        self.live_pin=fixtures.PIN
        stage=pc.Report.stage
        def simulate_stage(r,label):
            if label=='watching' and r.d.get('result')!='stopped':
                parent.watching=True
                parent.watches.append('ready')
            elif parent.watching:
                parent.watching=False
                parent.watches.append('closed')
            return stage(r,label)
        self.enterContext(patch.object(pc.Report,'stage',simulate_stage))
        self.enterContext(patch.object(slots,'_RECOVERY_SIZE',m.SIZE))
        self.history=fixtures.seed(self.root,ID)
        self.previous=previous.load(self.root)
        self.old_path=self.root/previous.RETURN/previous.BIND
        self.old_bytes=self.old_path.read_bytes()
        h=s.kit535
        self.fakeinfo={'test':True,'sha256':test_media58.digest(self.probe),'profile':h.PROFILE,
            'executable_sha256':h.EXE,'baseline':h.PREVIOUS}
        self.enterContext(patch.object(h,'PIN',self.fakeinfo['sha256']))
        h.receipt(self.root,self.fakeinfo,publish=True)
        def fake_build(root,out):
            s.media.load_viewer(root)
            return self.probe,dict(self.fakeinfo,**self.proof_mod)
        def fake_validate(data,proof):
            if data!=self.probe or proof!=self.fakeinfo:
                raise ValueError('wrong_fixture')
            return test_media58.digest(self.probe)
        self.enterContext(patch.object(h,'validate',fake_validate))
        self.enterContext(patch.object(s.shutil,'disk_usage',return_value=type('Usage',(),{'free':8<<30})))
        build=patch.object(h,"create",fake_build)
        build.start()
        self.addCleanup(build.stop)
        sz=patch.object(slots,"_RECOVERY_SIZE",m.SIZE)
        sz.start()
        self.addCleanup(sz.stop)
        self.archive=self.root/'dummy.zip'
        self.archive.write_bytes(b'test')
        self.priv=0
        self.mode='sony'
        self.boot=169
        self.a='old'
        self.calls=[]
        self.flashes=[]
        self.serial=ID
        self.fbid=ID
        self.readback_bad=False
        self.bad_b=False
        self.edit_old_on_consent=False
        self.stop_after_watch=False
        self.mismatch=False
        self.inflight=False
        self.stale_bcb_at=set()
        self.command_at=set()
        self.transient=set()
        self.recheck_fault=''
        self.pending_at=set()
        self.bootloader_fault=False
        self.failure=None
        self.flips={}
        self.values={'is-userspace':'no','current-slot':'a','version-bootloader':slots._VERSION,
            'slot-count':'2','unlocked':'yes','slot-unbootable:a':'no','slot-unbootable:b':'no',
            'slot-successful:a':'yes','slot-successful:b':'no','snapshot-update-status':'none',
            'slot-retry-count:a':'6','slot-retry-count:b':'7','has-slot:boot':'yes',
            'partition-size:boot_a':'0x6000000','partition-size:boot_b':'0x6000000',
            'has-slot:recovery':None,'is-logical:recovery_a':None,'has-slot:recovery_a':'no',
            'partition-size:recovery_a':str(m.SIZE),'partition-size:recovery_b':str(m.SIZE),
            'max-download-size':'0x30000000'}
    def answer(self,prompt):
        if not self.inputs: raise EOFError
        answer=self.inputs.pop(0)
        if str(answer).strip().upper()=='OFF': self.mode='off'
        if answer=='WRITE TWRP A':
            self.values.update(self.flips)
            if self.edit_old_on_consent: self.old_path.unlink()
        if str(answer).strip().upper() in ('HOME','MANUAL'):
            self.home_count+=1
            if self.watching or self.stop_after_watch:
                self.boot+=self.delta
                self.stop_after_watch=False
            if self.mismatch: self.serial='OTHER-DEVICE'
        if answer=='STUCK' and self.watching: self.stop_after_watch=True
        if isinstance(answer,BaseException): raise answer
        return answer
    def fake(self,args,**kw):
        self.calls.append(tuple(args))
        def ok(raw=b'',rc=0): return subprocess.CompletedProcess(args,rc,raw,b'')
        env=kw['env']
        self.assertNotIn('FASTBOOT_DEVICE',env)
        self.assertNotIn('ADB_SERVER_SOCKET',env)
        self.assertNotIn(ID,str(args))
        self.assertFalse(kw.get('shell'))
        if args==[ADB,'version']:return ok(b'Android Debug Bridge')
        if args==[FB,'--version']:return ok(b'fastboot')
        if args==[ADB,'devices']:
            return ok(b'List of devices attached\n'+((self.serial+'\tdevice\n').encode() if self.mode=='sony' else b''))
        if args==[ADB,'-d','get-serialno']:
            self.assertEqual(self.mode,'sony')
            return ok(self.serial.encode()+b'\n')
        if args==[ADB,'shell','-T','/system/bin/sh','-s']:
            self.priv+=1
            before_trial=self.action in ('run','check') and not self.flashes
            pin=self.parent_pin if before_trial else test_media58.digest(self.probe)
            self.assertEqual(kw['input'],phone526.request(pin))
            self.assertEqual(env['ANDROID_SERIAL'],ID)
            raw=test_checks57.fixture(self.boot).replace(b'ota_before ',b'probe connected seen spi seen\nota_before ',1)
            if self.bootloader_fault: raw+=b'reason515 fault requested_shutdown\n'
            raw+=b'uptime515 34.12\nend515 42.12\n'
            markers=self.codes if self.watches else '.'
            raw+=f'markers515 sampled - - {markers}\n'.encode()
            if self.priv in self.sample_bytes and self.priv not in self.transient:
                block=('%02x'%self.sample_bytes[self.priv]).encode('ascii')*4096
                raw+=b''.join(b'sample521 %d '%page+block+b'\n' for page in s.samples521.PAGES)
            if (self.a=='old' and pin==self.live_pin) or (self.a=='probe' and pin==test_media58.digest(self.probe)):
                raw=raw.replace(b'recovery_a stock',b'recovery_a probe')
            elif self.a!='stock': raw=raw.replace(b'recovery_a stock',b'recovery_a different')
            if self.bad_b: raw=raw.replace(b'recovery_b stock',b'recovery_b different')
            if self.readback_bad and self.a=='probe': raw=raw.replace(b'recovery_a probe',b'recovery_a different')
            if self.inflight: raw=raw.replace(b'inflight_before clear',b'inflight_before review')
            if self.priv in self.stale_bcb_at:
                raw=raw.replace(b'bcb_2048_before all_zero',b'bcb_2048_before review')
            if self.priv in self.command_at:
                raw=raw.replace(b'commands_after none_visible',b'commands_after review')
            if self.priv in self.transient:
                raw=raw.replace(b'inflight_before clear',b'inflight_before review')
                raw=raw.replace(b'markers515 sampled - - .',b'markers515 skipped - - -')
                for name in phone526.checks57._PARTS:
                    raw=__import__('re').sub(b'(?m)^'+name.encode()+b' [a-z0-9_]+$',name.encode()+b' skipped',raw)
                if self.recheck_fault=='ota':
                    raw=raw.replace(b'ota_after idle_sample',b'ota_after review')
                if self.recheck_fault=='unknown':
                    raw=raw.replace(b'inflight_before review',b'inflight_before unknown')
            if self.priv in self.pending_at:
                raw=raw.replace(b'inflight_after clear',b'inflight_after review')
            return ok(raw)
        if args==[FB,'devices','-l']:
            if self.mode=='off':
                self.mode='native'
                return ok()
            return ok((self.fbid+'      fastboot usb:3-1.2\n').encode() if self.mode=='native' else b'')
        self.assertEqual(env['ANDROID_SERIAL'],ID)
        self.assertEqual(self.mode,'native')
        if args[:2]==[FB,'getvar']:
            self.assertEqual(len(args),3)
            key=args[2]
            value=self.values[key]
            if isinstance(value,list):value=value.pop(0)
            if value is None:
                return ok(("getvar:"+key+"   FAILED (remote: 'GetVar Variable Not found')\nFinished. Total time: 0.003s\n").encode())
            return ok((key+': '+value+'\nFinished. Total time: 0.003s\n').encode())
        if args==[FB,'reboot']:
            self.boot+=1
            self.mode='sony'
            return ok(b'Rebooting    OKAY')
        if args[:2]==[FB,'flash']:
            self.assertTrue(kw.get('start_new_session'))
            self.assertNotIn('timeout',kw)
            self.assertEqual(args[2:],['recovery_a','/proc/self/fd/'+str(kw['pass_fds'][0])])
            self.assertEqual(len(kw['pass_fds']),2)
            self.assertTrue(os.path.samestat(os.fstat(kw['pass_fds'][1]),self.root.stat()))
            with self.assertRaisesRegex(ValueError,'Another Xperia job'):
                with pc.workspace(self.root): self.fail('Workspace lock missing')
            block=Path(args[-1]).read_bytes()
            self.assertIn(block,(self.stock,self.probe))
            self.assertRaises(OSError,os.write,kw['pass_fds'][0],b'X')
            kind='stock' if block==self.stock else 'probe'
            self.assertEqual(pc.bound(self.root,ID),'sony_pending' if kind=='stock' else 'probe_pending')
            self.flashes.append(kind)
            if self.failure==kind: return ok(b"FAILED (remote: 'not allowed')",1)
            if self.failure=='disconnected': raise OSError('hidden')
            self.a=kind
            return ok(b"Sending 'recovery_a' (102400 KB)    OKAY [ 2.001s]\nWriting 'recovery_a'     OKAY [ 0.503s]\nFinished. Total time: 2.504s")
        self.fail('Unrecognized USB action')
    def go(self,items,rc=2,action='run'):
        self.action=action
        self.inputs=list(items)
        stream=io.StringIO()
        before=set(self.root.glob('pdx256-r535-*/review.json'))
        with contextlib.redirect_stdout(stream),patch('builtins.input',self.answer),\
             patch.object(subprocess,'Popen',side_effect=AssertionError('Unexpected subprocess')),\
             patch.object(subprocess,'run',self.fake),patch.object(n.termios,'tcflush'),\
             patch.object(n.sys,'stdin',io.StringIO()),patch.object(n.sys,'stdout',stream),\
             patch.object(n.sys.stdin,'isatty',return_value=True),patch.object(stream,'isatty',return_value=True),\
             patch.object(n.sys.stdin,'fileno',return_value=0),\
             patch.dict(os.environ,{'ADB_SERVER_SOCKET':'bad','FASTBOOT_DEVICE':'udp:bad','ANDROID_SERIAL':'bad'}):
            self.assertEqual(s.run(self.root,action,90,self.archive),rc,stream.getvalue())
        self.stdout=stream.getvalue()
        new,=set(self.root.glob('pdx256-r535-*/review.json'))-before
        raw=new.read_text()
        self.assertFalse(self.watching)
        self.assertNotIn('_anchor',raw)
        self.assertNotIn(ID,raw+self.stdout)
        self.assertNotIn(self.previous['usb'],raw+self.stdout)
        self.assertNotIn(self.previous['salt'],raw+self.stdout)
        self.assertEqual(new.stat().st_mode&0o077,0)
        self.assertNotIn('usb:3-1',raw+self.stdout)
        d=json.loads(raw)
        self.assertFalse(d['slot_change_requested'])
        self.assertIsNone(d['timer'])
        self.assertEqual(d['full_twrp_decision'],'experimental')
        return d


    def test_widgets_and_recovery(self):
        d=self.go(ENTER+VIEW,0)
        self.assertEqual(d['r534_review']['route'],'MENU')
        self.assertTrue(d['trial_passed'])
        self.assertEqual(d['zip_trial']['signature_verified'],'YES')
        self.assertEqual(d['zip_trial']['pass_and_successful'],'YES')
        self.assertTrue(d['full_twrp_booted'])
        self.assertNotIn('timer_window',d['timing'])
        self.assertNotIn('timer_s',d['timing'])
        self.assertNotIn('last_stage_before_abort',d)
        self.assertNotIn('ui_error_code',d)
        self.assertEqual(d['startup_result'],'reported_menu_and_signed_zip')
        self.assertFalse(d['zip_trial']['independently_verified'])
        self.assertIn('TWRP PASS',self.stdout)
        self.assertEqual(self.priv,3)
        self.assertNotIn('card',d)
        self.assertNotIn('STAGE CARD TEST',self.stdout)
        self.assertEqual(d['zip_trial']['reboot_system'],'YES')
        self.assertEqual(d['storage']['sony_hashes'],'matched')
        self.assertEqual(d['recovery_restoration'],'r535_retained')
        self.assertEqual(self.flashes,['probe'])
        self.assertIn('MONITOR READY',self.stdout)
        self.assertIn('No automatic return',self.stdout)
        self.assertIn('Keep Read Only',self.stdout)
        self.assertIn('try to',self.stdout)
        self.assertIn('remove read-only flags',self.stdout)
        self.assertIn('Do not swipe',self.stdout)
        self.assertIn('/sdcard/pdx535.zip',self.stdout)
        self.assertIn('No reinstall needed',self.stdout)
        self.assertIn('Reboot System',self.stdout)
        self.assertIn('PDX535 PASS',self.stdout)
        self.assertEqual(self.old_path.read_bytes(),self.old_bytes)
        self.assertEqual(self.go([],0,'verify')['reason'],'probe_verified')
        self.assertIn('VERIFIED | TWRP R5.35 on recovery A',self.stdout)
        self.assertIn('No reinstall needed',self.stdout)
        self.mode='native'
        self.img.unlink()
        self.raw.unlink()
        (pc.directory(self.root)/kit535.RECEIPT).unlink()
        self.go(RESTORE,0,'restore')
        self.assertEqual(self.flashes,['probe','stock'])
        self.assertEqual(self.go([],0,'verify')['reason'],'stock_verified')
    def test_stop_before_flash_if_bcb_nonempty(self):
        self.stale_bcb_at={1}
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_stop_before_flash_if_queued_command(self):
        self.command_at={1}
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_stop_before_recovery_if_bcb_nonempty(self):
        self.stale_bcb_at={2}
        self.go(ENTER+VIEW)
        self.assertEqual(self.flashes,['probe'])
        self.assertFalse(self.watches)
    def test_stop_before_recovery_if_queued_command(self):
        self.command_at={2}
        self.go(ENTER+VIEW)
        self.assertEqual(self.flashes,['probe'])
        self.assertFalse(self.watches)
    def test_after_recovery_if_bcb_nonempty(self):
        self.stale_bcb_at={3}
        d=self.go(ENTER+VIEW)
        self.assertFalse(d['trial_passed'])
        self.assertNotIn('TWRP PASS',self.stdout)
    def test_slot_change_at_confirm(self):
        self.flips={'current-slot':'b'}
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_no_usb_for_prepare(self):
        self.go([],0,'prepare')
        self.assertFalse(self.calls)
    def test_no_upgrade_if_absent_record(self):
        self.history.unlink()
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_no_upgrade_after_changed_record(self):
        self.edit_old_on_consent=True
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_no_upgrade_after_changed_receipt(self):
        orig=self.answer
        def switch(prompt):
            a=orig(prompt)
            if a=='WRITE TWRP A':
                (pc.directory(self.root)/kit535.RECEIPT).unlink()
            return a
        self.answer=switch
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_writes_never_repeat(self):
        self.failure='disconnected'
        self.go(ENTER)
        self.go(ENTER)
        self.assertEqual(self.flashes,['probe'])
    def test_reject_mismatched_pair(self):
        self.bad_b=True
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_unresolved_mss(self):
        self.inflight=True
        self.assertEqual(self.go(ENTER)['reason'],'r2_outstanding_or_unknown')
        self.assertFalse(self.flashes)
    def test_no_upgrade_on_panic(self):
        self.bootloader_fault=True
        self.assertEqual(self.go(ENTER)['reason'],'unexpected_panic_before_trial')
        self.assertFalse(self.flashes)
    def test_invalid_new_sample(self):
        self.sample_bytes[1]=11
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_failed_readback_stops_buttons(self):
        self.readback_bad=True
        self.go(ENTER)
        self.assertFalse(self.watches)
        self.assertEqual(self.flashes,['probe'])
    def test_transient(self):
        self.transient={3}
        with patch.object(s.time,'sleep') as wait:
            x=self.go(ENTER+['HOME','error'],0)
        self.assertEqual(x['startup_result'],'reported_error')
        self.assertFalse(x['trial_passed'])
        self.assertEqual(self.flashes,['probe'])
        self.assertEqual(self.priv,4)
    def test_resuming_after_normal_boot(self):
        self.go(ENTER[:-1])
        self.go([],0,'verify')
        self.assertEqual(self.go(['HOME','ERROR'],0,'observe')['startup_result'],'reported_error')
        self.assertEqual(self.flashes,['probe'])
    def test_no_arm_on_first_two_mistakes(self):
        self.go(['oFf','WRITE PROBE A','WRITE TWRP A ','write twrp a'])
        self.assertFalse(self.flashes)
    def test_no_earlier_consent(self):
        self.go(ENTER+VIEW,0)
        self.go(ENTER)
        self.assertEqual(self.flashes,['probe'])
    def test_no_receipt_blocks_before_phone(self):
        (pc.directory(self.root)/kit535.RECEIPT).unlink()
        self.go(ENTER)
        self.assertFalse(self.calls)
    def test_final_samples_changed(self):
        self.sample_bytes[3]=11
        self.go(ENTER+VIEW)
        self.assertEqual(self.flashes,['probe'])
    def test_missing_slot_success(self):
        self.values['slot-successful:a']='no'
        self.go(ENTER)
        self.assertFalse(self.flashes)
    def test_prior_trial_can_still_be_running_for_prepare(self):
        self.history.unlink()
        self.old_path.unlink()
        self.go([],0,'prepare')
        self.assertFalse(self.calls)
    def test_observe_after_interruption(self):
        self.go(ENTER[:-1])
        self.go([],0,'verify')
        d=self.go(VIEW,0,'observe')
        self.assertTrue(d['trial_passed'])
        self.assertEqual(d['writes'],[])
        self.assertEqual(d['storage']['reads'],2)
        self.assertEqual(self.flashes,['probe'])
    def test_no_restart_confirmation(self):
        d=self.go(ENTER+['HOME','MENU','YES','YES','NO'],0)
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['zip_trial']['reboot_system'],'NO')
    def test_no_signature(self):
        d=self.go(ENTER+['HOME','MENU','NO','YES','YES'],0)
        self.assertFalse(d['trial_passed'])
        self.assertIn('TWRP REVIEW',self.stdout)
    def test_no_payload_result(self):
        d=self.go(ENTER+['HOME','MENU','YES','NO','YES'],0)
        self.assertFalse(d['trial_passed'])
        self.assertTrue(d['full_twrp_booted'])
    def test_sig_uncertain(self):
        d=self.go(ENTER+['HOME','MENU','?','YES','YES'],0)
        self.assertFalse(d['trial_passed'])
        self.assertFalse(d['zip_trial']['independently_verified'])
    def test_uncertain_result(self):
        d=self.go(ENTER+['HOME','MENU','YES','?','YES'],0)
        self.assertFalse(d['trial_passed'])
    def test_uncertain_reboot(self):
        d=self.go(ENTER+['HOME','MENU','YES','YES','?'],0)
        self.assertFalse(d['trial_passed'])
    def test_only_logo(self):
        d=self.go(ENTER+['HOME','SONY'],0)
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['splash'],'LOGO')
        self.assertIsNone(d['zip_trial']['reboot_system'])
        self.assertEqual(self.priv,3)
    def test_different_page(self):
        d=self.go(ENTER+['HOME','PAGE'],0)
        self.assertFalse(d['trial_passed'])
        self.assertFalse(d['zip_trial']['main_menu_seen'])
        self.assertIsNone(d['full_twrp_booted'])
    def test_error_before_menu(self):
        d=self.go(ENTER+['HOME','error'],0)
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['startup_result'],'reported_error')
    def test_previous_codes_not_a_pass(self):
        d=self.go(ENTER+['HOME','7500','7000','PAGE'],0)
        self.assertEqual(self.stdout.count('Unexpected response'),2)
        self.assertFalse(d['trial_passed'])
    def test_bad_then_correct(self):
        d=self.go(['off','typo','WRITE TWRP A','sony','home','home','typo','menU','yes','yes','yes'],0)
        self.assertTrue(d['trial_passed'])
        self.assertEqual(self.flashes,['probe'])
    def test_manual_after_install(self):
        d=self.go(ENTER+['MANUAL','MENU','YES','YES','YES'],0)
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['reason'],'forced_return')
    def test_stall_after_logo(self):
        with patch.object(s,'elapsed',return_value=315):
            d=self.go(ENTER+['STUCK','IDLE','HOME','LOGO'],0)
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['reason'],'reported_stall')
    def test_stop_on_unexpected_screen(self):
        d=self.go(ENTER+['STOP'])
        self.assertEqual(d['reason'],'operator_stop')
        self.assertIn('If still in recovery, leave USB out',self.stdout)
        self.assertNotIn('THREE vibrations',self.stdout)
    def test_refuse_stuck_while_busy(self):
        with patch.object(s,'elapsed',return_value=305):
            self.go(ENTER+['STUCK','STOP'])
        self.assertNotIn('THREE vibrations',self.stdout)
    def test_stuck_before_five_minutes(self):
        with patch.object(s,'elapsed',return_value=299):
            self.go(ENTER+['STUCK','STOP'])
        self.assertIn('Too early',self.stdout)
        self.assertNotIn('THREE vibrations',self.stdout)
    def test_first_screen_retry(self):
        d=self.go(ENTER+['HOME','7500','7500','7500'])
        self.assertEqual(d['reason'],'three_unexpected_responses')
        self.assertEqual(self.flashes,['probe'])
    def test_second_boot_delta(self):
        self.delta=2
        d=self.go(ENTER+VIEW)
        self.assertFalse(d['trial_passed'])
        self.assertIn('after_probe_boot_count',d['observations'])
    def test_restore_decline_no_write(self):
        self.go(ENTER+VIEW,0)
        self.mode='native'
        self.go(['IDLE','STOP'],2,'restore')
        self.assertEqual(self.flashes,['probe'])
    def test_install_question_stop(self):
        d=self.go(ENTER+['HOME','MENU','STOP'])
        self.assertFalse(d['trial_passed'])
        self.assertEqual(d['reason'],'operator_stop')
        self.assertEqual(self.flashes,['probe'])
    def test_persistent_guidance_when_return_copy_matches(self):
        pc.backup_kit(self.root,self.archive)
        r=type('Launch',(),dict(root=self.root,use_running_kit=True,running_kit=self.archive))
        self.assertEqual(s.continuation(r,s.VERIFY),s.VERIFY)
        self.assertEqual(s.continuation(r,s.OBSERVE),s.OBSERVE)
        self.assertEqual(s.continuation(r,s.RESTORE),s.RESTORE)
        self.archive.write_bytes(b'other rescue copy')
        self.assertIn(str(self.archive),s.continuation(r,s.RESTORE))
    def test_check_no_transfer(self):
        self.go([],0,'check')
        self.assertEqual(self.priv,1)
        self.assertFalse(self.flashes)
    def test_old_receipt_unsupported(self):
        self.assertEqual(self.go([] ,2,'receipt')['reason'],'bad_action')
        self.assertFalse(self.calls)

if __name__=='__main__': unittest.main()
