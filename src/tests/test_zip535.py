# SPDX-License-Identifier: Apache-2.0
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import inspect533
import zip533
import zip535 as demo

class SignedRAMPackage(unittest.TestCase):
    def setUp(self):
        self.raw,self.certs = demo.package()

    def test_standard_static_updater(self):
        binary = demo.inspect(self.raw,self.certs)
        self.assertEqual(demo.digest(binary), demo.BIN_SHA)
        self.assertEqual(zip533.signed_parts(self.raw)[0], demo.build535.unsigned(binary)[:-2])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'demo.zip'
            path.write_bytes(self.raw)
            self.assertEqual(inspect533.classify(path), ('Traditional update-binary | ARM64 ELF',3,True))

    def test_members(self):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as z:
            self.assertEqual(z.namelist(), [demo.NAME, demo.BIN, demo.SCRIPT])
            self.assertEqual(z.read(demo.NAME), b'PDX256 R5.35\napi=3\nmode=ram\n')
            self.assertTrue(z.read(demo.SCRIPT).startswith(b'#'))
            self.assertEqual(z.read(demo.SCRIPT).count(b'\n'), 1)
            updater = z.read(demo.BIN)
            self.assertIn(b'ui_print PDX535 PASS\nui_print\n', updater)
            for marker in (b'/dev/block/', b'/mnt/pdx533', b'wipe_cache', b'/system/bin/sh'):
                self.assertNotIn(marker, updater)

    def test_pinned_identity(self):
        with zipfile.ZipFile(io.BytesIO(self.certs)) as z:
            self.assertEqual(z.namelist(), ['pdx535.x509.pem'])
            self.assertNotIn(b'PRIVATE KEY', z.read(demo.CERT))
        with self.assertRaises(ValueError):
            demo.inspect(self.raw, self.certs+b'x')

    def test_changed_bytes_rejected(self):
        for blob in (self.raw[:-1], self.raw+b'x', self.raw[:-10]+b'X'+self.raw[-9:],
                     self.raw[:45]+b'?'+self.raw[46:], self.raw+b'\0'):
            with self.assertRaises(ValueError):
                demo.inspect(blob, self.certs)
        for blob in (self.certs[:-1], self.certs+b'x', self.certs[:30]+b'X'+self.certs[31:]):
            with self.assertRaises(ValueError):
                demo.inspect(self.raw, blob)

    def test_changed_source_or_link_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in demo.PINS:
                (root/name).write_bytes((demo.HERE/name).read_bytes())
            with mock.patch.object(demo, 'HERE', root):
                self.assertEqual(demo.package(), (self.raw, self.certs))
                path = root/'update535.cpp'
                path.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    demo.package()
                path.unlink()
                path.symlink_to(root/'build535.py')
                with self.assertRaises(ValueError):
                    demo.package()

if __name__ == '__main__':
    unittest.main()
