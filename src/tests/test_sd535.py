# SPDX-License-Identifier: GPL-2.0-only
"""In-memory checks for the R5.35 card row, binary profile and policy."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sd535 as s
import pm529

class Card535(unittest.TestCase):
    def setUp(self):
        self.app=b'\0'.join(s.MARKERS)
        old=bytearray(688310)
        s.U32.pack_into(old,s.START,35948)
        old[s.END:s.END+4]=b'NEXT'
        self.raw=bytes(old)
        self.new=(self.raw[:134366]+(35950).to_bytes(4,'little')+
                  self.raw[134370:583896]+b''.join(s.ROWS)+self.raw[583896:])
        self.files={'etc':(0o120644,b'/system/etc'),'system/etc':(0o40755,b''),
                    s.stock.APP:(0o100755,self.app),s.FUSE:(0o100755,b'fixture'),
                    s.POLICY:(0o100644,self.raw),s.stock.FSTAB:(0o100644,pm529.FSTAB)}
    def fake(self):
        return patch.multiple(s,BEFORE=sha256(self.raw).hexdigest(),
                              AFTER=sha256(self.new).hexdigest(),
                              FUSE_SHA=sha256(b'fixture').hexdigest())
    def test_policy_contract(self):
        self.assertEqual(s.BEFORE,'42cd582bed3678914c876427af072e907cb1825f3cc26a623d0905122d20f602')
        self.assertEqual(s.AFTER,'23d1f68b315d7a578541a08556a16efd2441957c9b330025de188ddfb16fb289')
        self.assertEqual(s.RULES,('allow recovery exfat:dir { read open search };',
                                  'allow recovery exfat:file { read getattr map open };'))
        self.assertEqual([s.AV.unpack(row) for row in s.ROWS],[
            (1141,470,8,1,sum(1<<i for i in (1,18,28))),
            (1141,470,6,1,sum(1<<i for i in (1,4,10,18)))])
    def test_unknown_input(self):
        for bad in (None, '', b'', bytes(688298), self.raw, self.new, bytearray(self.raw)):
            with self.assertRaises(ValueError):
                s._policy(bad)
    def test_table_guard(self):
        for count,entry in ((35947,b''),(35949,b''),(35948,s.ROWS[0]),(35948,s.ROWS[1])):
            raw=bytearray(self.raw)
            s.U32.pack_into(raw,s.START,count)
            raw[s.START+4:s.START+4+len(entry)]=entry
            with patch.object(s,'BEFORE',sha256(raw).hexdigest()):
                with self.assertRaisesRegex(ValueError,'unexpected_policy_table'):
                    s._policy(bytes(raw))
    def test_output_guard(self):
        with patch.object(s,'BEFORE',sha256(self.raw).hexdigest()):
            with self.assertRaisesRegex(ValueError,'policy_member'):
                s._policy(self.raw)
    def test_exact_delta(self):
        snapshot=dict(self.files)
        with self.fake():
            out=s.apply(self.files)
            self.assertEqual(self.files,snapshot)
            self.assertEqual(set(out)-set(snapshot),{'external_sd','system/etc/twrp.flags'})
            self.assertEqual(set(snapshot)-set(out),{'system/bin/exfat-fuse'})
            self.assertEqual([k for k in out if k in snapshot and out[k]!=snapshot[k]],['sepolicy'])
            self.assertEqual(out['sepolicy'],(0o100644,self.new))
            self.assertEqual(out['external_sd'],(0o40755,b''))
            self.assertEqual(out['system/etc/twrp.flags'],(0o100644,s.ROW))
            self.assertTrue(s.verify({k:(m,memoryview(b)) for k,(m,b) in out.items()}))
            with self.assertRaises(ValueError):s.apply(out)
    def test_flags(self):
        self.assertTrue(s.ROW.endswith(b'\n') and s.ROW.count(b'\n')==1 and len(s.ROW)<2048)
        mount,kind,node,flags=s.ROW.decode().split()
        self.assertEqual((mount,kind,node),('/external_sd','exfat','/dev/block/mmcblk1p1'))
        self.assertEqual(flags.split(';'),['flags=removable','ignoreblkid','settingsstorage=0',
            'storage=0','wipeingui=0','wipeduringfactoryreset=0','canbewiped=0','backup=0',
            'fsflags=ro,nodev,nosuid,noexec,noatime'])
    def test_marker_contract(self):
        self.assertTrue(s.check_app(memoryview(self.app)))
        for name in s.MARKERS:
            with self.assertRaises(ValueError):s.check_app(self.app.replace(name,b''))
        for text in (b'Mounting exfat failed, trying vfat',b'Unable to parse vendor fstab'):
            with self.assertRaises(ValueError):s.check_app(self.app+text)
    def test_reject_unknown_donors(self):
        with self.fake():
            for key in self.files:
                files=dict(self.files)
                del files[key]
                with self.assertRaises(ValueError):s.apply(files)
                with self.assertRaises(ValueError):s.apply(dict(files,**{key:(0o120755,b'elsewhere')}))
            for extra in (s.DIR,s.FLAGS,'external_sd/a','etc/twrp.flags','system/etc/twrp.fstab',
                          'etc/twrp.fstab','etc/recovery.fstab'):
                with self.assertRaises(ValueError):s.apply(dict(self.files,**{extra:(0o100644,b'')}))
    def test_reject_changed_inputs(self):
        with self.fake():
            for name in (s.FUSE,s.POLICY,s.stock.FSTAB):
                mode,data=self.files[name]
                with self.assertRaises(ValueError):s.apply(dict(self.files,**{name:(mode,data+b'x')}))
    def test_no_extra_rw_or_internal_mounts(self):
        with self.fake():
            out=s.apply(self.files)
            for flags in (s.ROW.replace(b'=ro,',b'=rw,'),s.ROW.replace(b'p1',b'p2'),
                          s.ROW.replace(b'storage=0',b'storage=1'),s.ROW+b'/data ext4 /dev/block/data\n'):
                with self.assertRaises(ValueError):s.verify(dict(out,**{s.FLAGS:(0o100644,flags)}))
            for path in (s.FUSE,'external_sd/foo','system/etc/twrp.fstab','etc/twrp.flags'):
                with self.assertRaises(ValueError):s.verify(dict(out,**{path:(0o100644,b'')}))
            for path in (s.POLICY,s.FLAGS,s.stock.FSTAB,s.DIR):
                mode,raw=out[path]
                with self.assertRaises(ValueError):s.verify(dict(out,**{path:(mode,raw+b'x')}))
                with self.assertRaises(ValueError):s.verify(dict(out,**{path:(0o120755,raw)}))
