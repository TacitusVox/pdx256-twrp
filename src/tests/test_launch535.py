# SPDX-License-Identifier: GPL-3.0-or-later
from contextlib import ExitStack,redirect_stdout
import io,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import launch535 as l
import kit535 as k

class Launch535(unittest.TestCase):
    def setUp(self):
        c=ExitStack()
        self.addCleanup(c.close)
        self.log=c.enter_context(redirect_stdout(io.StringIO()))
        self.root=Path(c.enter_context(tempfile.TemporaryDirectory()))
        self.arc=self.root/'pdx256-r535.zip'
        self.ref=self.root/l.build.WORK/l.build.SUCCESS
        self.ref.parent.mkdir()
        self.prepare=c.enter_context(patch.object(l.session535,'run',return_value=0))
        self.link=c.enter_context(patch.object(l.build,'run',return_value=0))
        self.sleep=c.enter_context(patch('launch534.time.sleep'))
        self.free=c.enter_context(patch.object(l.shutil,'disk_usage',return_value=SimpleNamespace(free=32<<30)))
    def go(self):
        return l.build_local(self.root,12,self.arc,4)
    def test_reuse(self):
        self.ref.touch()
        self.free.return_value=SimpleNamespace(free=2<<30)
        self.assertEqual(self.go(),0)
        self.link.assert_not_called()
        self.prepare.assert_called_once_with(self.root,'prepare',12,self.arc)
        self.assertIn('READY |',self.log.getvalue())
    def test_missing(self):
        self.assertEqual(self.go(),0)
        self.link.assert_called_once_with(self.root,jobs=4)
    def test_space(self):
        self.free.return_value=SimpleNamespace(free=17<<30)
        with self.assertRaises(ValueError):self.go()
        self.link.assert_not_called()
    def test_space_assembly(self):
        self.free.return_value=SimpleNamespace(free=(2<<30)-1)
        self.ref.touch()
        with self.assertRaises(ValueError):self.go()
        self.prepare.assert_not_called()
    def test_failure(self):
        self.link.return_value=1
        with self.assertRaises(ValueError):self.go()
        self.prepare.assert_not_called()
    def test_interrupted(self):
        self.prepare.return_value=2
        self.assertEqual(self.go(),2)
        self.assertNotIn('READY |',self.log.getvalue())
    def test_wait(self):
        self.link.side_effect=[ValueError('TWRP tree already busy'),0]
        self.prepare.side_effect=[ValueError('Another Xperia job is running. Wait for the PC workspace.'),0]
        self.assertEqual(self.go(),0)
        self.assertEqual(self.sleep.call_count,2)
    def test_pair(self):
        with self.assertRaises(ValueError):k.check_pair(b'\0',b'\0')
    def test_pin(self):
        self.assertTrue(k.candidate(k.PIN))
        for x in (k.media.STOCK,k.media.VIEWER,k.PREVIOUS,k.EXE,k.MINI,k.RAW,k.PACKED,k.PIN[::-1],None):
            self.assertFalse(k.candidate(x))
    def test_facts(self):
        d=k.describe()
        self.assertEqual(d['parsed_pages'],85)
        self.assertEqual(d['general_installer'],'TWinstall_zip')
        self.assertTrue(d['original_teamwin_main'])
        for key in ('automatic_return','hardware_tested','firmware_install_tested','automatic_adb','userdata_in_fstab'):
            self.assertIs(d[key],False)
    def test_bad_image(self):
        with self.assertRaises(ValueError):k.validate(b'junk',k.describe())
        with self.assertRaises(ValueError):k._unpack(b'junk')
    def test_late_change(self):
        d=k.describe()
        k.receipt(self.root,d,publish=True)
        self.assertEqual(k.prepared(self.root),k.PIN)
        with self.assertRaises(ValueError):k.receipt(self.root,dict(d,hardware_tested=True))
