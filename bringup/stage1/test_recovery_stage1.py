#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests for recovery_stage1.py with a stand-in tree and stand-in images."""
import subprocess
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recovery_stage1 as s1


def sha(data):
    return hashlib.sha256(data).hexdigest()


HERE = Path(__file__).resolve().parent
# The display port of the earlier work: in this repository's record, or in src/ of
# the public recovery repository when this file lies in its bringup/stage1 folder.
PORT = next((p for p in (HERE.parent / 'port/recovery/r535', HERE.parents[1] / 'src')
             if (p / 'kms526.py').is_file()), HERE.parent / 'port/recovery/r535')


def pinned_driver():
    """The display driver as the earlier work left it, rebuilt from the record."""
    sys.path.insert(0, str(PORT))
    try:
        import kms526
        return kms526._driver()
    finally:
        sys.path.remove(str(PORT))


DRIVER = pinned_driver()


def literal_block(data):
    """A valid LZ4 block that holds the data as one run of literals."""
    count = len(data)
    if count < 15:
        return bytes([count << 4]) + data
    head, rest = bytearray([0xf0]), count - 15
    while rest >= 255:
        head.append(255)
        rest -= 255
    head.append(rest)
    return bytes(head) + data


def legacy(data, piece=1 << 16):
    out = [b'\x02\x21\x4c\x18']
    for i in range(0, len(data), piece):
        block = literal_block(data[i:i + piece])
        out.append(struct.pack('<I', len(block)) + block)
    return b''.join(out)


def archive(entries):
    out = bytearray()
    for name, (mode, body) in list(entries.items()) + [('TRAILER!!!', (0, b''))]:
        raw = name.encode() + b'\0'
        field = [0, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(raw), 0]
        out += b'070701' + b''.join(b'%08X' % v for v in field) + raw
        out += b'\0' * (-len(out) % 4)
        out += body
        out += b'\0' * (-len(out) % 4)
    return bytes(out) + b'\0' * 512


def image(entries, size=s1.IMAGE_BYTES, kernel=0):
    packed = legacy(archive(entries))
    head = bytearray(4096)
    head[:8] = b'ANDROID!'
    struct.pack_into('<II', head, 8, kernel, len(packed))
    struct.pack_into('<I', head, 40, 4)
    body = bytes(head) + b'\0' * ((kernel + 4095) & ~4095) + packed
    return body + b'\0' * (size - len(body))


def elf(names, wide=True):
    """A minimal program that names a loader."""
    path = names.encode() + b'\0'
    if wide:
        head = bytearray(64)
        head[:6] = b'\x7fELF\x02\x01'
        struct.pack_into('<Q', head, 32, 64)
        struct.pack_into('<HH', head, 54, 56, 2)
        first = struct.pack('<IIQQQQQQ', 1, 5, 0, 0, 0, 64, 64, 4096)
        entry = struct.pack('<IIQQQQQQ', 3, 4, 64 + 112, 0, 0, len(path), len(path), 1)
    else:
        head = bytearray(52)
        head[:6] = b'\x7fELF\x01\x01'
        struct.pack_into('<I', head, 28, 52)
        struct.pack_into('<HH', head, 42, 32, 2)
        first = struct.pack('<IIIIIIII', 1, 0, 0, 0, 52, 52, 5, 4096)
        entry = struct.pack('<IIIIIIII', 3, 52 + 64, 0, 0, len(path), len(path), 4, 1)
    return bytes(head) + first + entry + path


def good_entries():
    entries = {
        'system/bin/servicemanager': (0o100755, elf(s1.LOADER_WANTED)),
        'system/bin/linker64': (0o100755, b'\x7fELF the loader'),
        f'system/lib64/hw/{s1.SLOT_LIBRARY}.so': (0o100644, b'\x7fELF' + b' '.join(s1.SLOT_MARKS)),
        'system/bin/fastbootd': (0o100755, b'\x7fELF fastbootd ' + s1.FASTBOOT_MARK),
        'system/bin/recovery': (0o100755, b'\x7fELF recovery ' + s1.TEAMWIN_MARK + b' ' + s1.PROPLIB.encode()),
        'system/lib64/' + s1.PROPLIB: (0o100644, b'\x7fELF the property library'),
        'system/bin/pdx256-cpu.sh': (0o100755, s1.CPU_SH.encode()),
        'system/etc/task_profiles.json': (0o100644, b'{"AggregateProfiles": [{"Name": "SCHED_SP_BACKGROUND"}]}'),
        'system': (0o40755, b''), 'system/bin': (0o40755, b''),
        'system/etc/recovery.fstab': (0o100644, s1.FSTAB.encode()),
        'system/etc/twrp.flags': (0o100644, s1.FLAGS.encode()),
        'init.recovery.qcom.rc': (0o100644, b'on init\n    setprop sys.usb.configfs 1\n'),
        'init.recovery.usb.rc': (0o100644, s1.START_RC.encode()),
        'system/bin/setenforce': (0o120777, b'toybox'),
        'twres/splash.xml': (0o100644, b'<recovery>' + s1.SPLASH_MARK + b'</recovery>'),
        'prop.default': (0o100644, b'ro.debuggable=1\n'),
        'system/lib64/libminuitwrp.so': (0o100644, b'\x7fELF' + b' '.join(s1.MARKS)),
        'system/bin/toybox': (0o100755, b'\x7fELF toybox'),
        'system/bin/sh': (0o120777, b'toybox'),
    }
    for name in s1.PROGRAMS:
        entries.setdefault(f'system/bin/{name}', (0o100755, b'\x7fELF ' + name.encode()))
    return entries


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = s1.main(list(argv))
    return code, out.getvalue()


class Formats(unittest.TestCase):
    def test_block_with_matches(self):
        # "abcabcabcabc": 3 literals, then a match of 9 at offset 3 (overlapping).
        block = bytes([0x35]) + b'abc' + b'\x03\x00'
        self.assertEqual(s1.lz4_block(block), b'abc' * 4)
        # A long match length and a trailing run of literals.
        block = bytes([0x1f]) + b'x' + b'\x01\x00' + bytes([6]) + bytes([0x20]) + b'yz'
        self.assertEqual(s1.lz4_block(block), b'x' * 26 + b'yz')

    def test_against_the_real_compressor(self):
        try:
            import lz4.block
        except ImportError:
            self.skipTest('lz4 package not installed')
        data = (b'recovery ' * 5000 + os.urandom(3000) + bytes(9000)) * 3
        block = lz4.block.compress(data, store_size=False)
        self.assertEqual(s1.lz4_block(block), data)
        frame = b'\x02\x21\x4c\x18' + struct.pack('<I', len(block)) + block
        self.assertEqual(s1.lz4_legacy(frame), data)

    def test_archive_and_links(self):
        files = s1.cpio(archive(good_entries()) + archive({'second': (0o100644, b'two')}))
        self.assertEqual(files['second'][1], b'two')
        self.assertEqual(s1.target(files, 'system/bin/sh'), b'\x7fELF toybox')
        self.assertIsNone(s1.target(files, 'system/bin/absent'))

    def test_wrong_ramdisk_format_stops(self):
        with self.assertRaises(s1.Stop):
            s1.lz4_legacy(b'\x1f\x8b\x08\x00rest')


class Images(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def check(self, entries, **more):
        path = self.dir / 'recovery.img'
        path.write_bytes(image(entries, **more))
        return run('check', str(path), '--tree', str(self.dir))

    def test_a_complete_image_passes(self):
        code, text = self.check(good_entries())
        self.assertEqual(code, 0, text)
        self.assertIn('CHECK PASSED', text)
        self.assertNotIn('FAIL', text)

    def test_each_missing_part_fails(self):
        cases = {
            'old partition list': ('system/etc/recovery.fstab', (0o100644, b'system /system ext4\n')),
            'plain display library': ('system/lib64/libminuitwrp.so', (0o100644, b'\x7fELF plain')),
            'user build': ('prop.default', (0o100644, b'ro.debuggable=0\n')),
        }
        for label, (name, value) in cases.items():
            entries = good_entries()
            entries[name] = value
            code, text = self.check(entries)
            self.assertEqual(code, 1, label)
            self.assertIn('FAIL', text, label)
        for name in ('system/etc/twrp.flags', 'system/bin/fastbootd', 'system/bin/make_f2fs'):
            entries = good_entries()
            del entries[name]
            code, text = self.check(entries)
            self.assertEqual(code, 1, name)
        entries = good_entries()
        entries['system/bin/sh'] = (0o120777, b'nothing')     # dangling link
        self.assertEqual(self.check(entries)[0], 1)

    def test_a_program_without_its_loader_fails(self):
        # As the image was: the loader path is not made at start.
        entries = good_entries()
        entries['init.recovery.usb.rc'] = (0o100644, s1.START_RC.replace(s1.LOADER_RC, '').encode())
        code, text = self.check(entries)
        self.assertEqual(code, 1)
        self.assertIn(f'system/bin/servicemanager names {s1.LOADER_WANTED}', text)
        # The path is made, but points at a loader the image does not have.
        entries = good_entries()
        del entries['system/bin/linker64']
        self.assertEqual(self.check(entries)[0], 1)
        # A loader that is simply in the image is fine, link or file.
        entries = good_entries()
        entries['system/bin/servicemanager'] = (0o100755, elf('/system/bin/linker64'))
        self.assertEqual(self.check(entries)[0], 0)
        entries['system/bin/adbd'] = (0o100755, elf('/system/bin/linker', wide=False))
        self.assertEqual(self.check(entries)[0], 1)
        entries['system/bin/linker'] = (0o120777, b'linker64')
        self.assertEqual(self.check(entries)[0], 0)
        # Another program is reported and does not fail the image.
        entries['vendor/bin/other'] = (0o100755, elf('/vendor/bin/nowhere'))
        code, text = self.check(entries)
        self.assertEqual(code, 0, text)
        self.assertIn('NOTE vendor/bin/other names the loader /vendor/bin/nowhere', text)

    def test_the_loader_a_program_names(self):
        self.assertEqual(s1.loader(elf('/system/bin/bootstrap/linker64')), '/system/bin/bootstrap/linker64')
        self.assertEqual(s1.loader(elf('/system/bin/linker', wide=False)), '/system/bin/linker')
        for body in (b'', b'\x7fELF', b'\x7fELF toybox', b'#!/system/bin/sh\n', elf('/x')[:70],
                     b'\x7fELF\x02\x01' + b'\xff' * 80):
            self.assertIsNone(s1.loader(body))
        real = Path('/bin/ls')
        if real.is_file() and real.read_bytes()[:4] == b'\x7fELF':
            self.assertTrue(s1.loader(real.read_bytes()).startswith('/lib'))

    def test_an_image_with_the_unchanged_fastboot_program_fails(self):
        for body in (b'\x7fELF fastbootd ' + s1.FASTBOOT_GONE,
                     b'\x7fELF fastbootd ' + s1.FASTBOOT_GONE + s1.FASTBOOT_MARK, b'\x7fELF fastbootd'):
            entries = good_entries()
            entries['system/bin/fastbootd'] = (0o100755, body)
            code, text = self.check(entries)
            self.assertEqual(code, 1)
            self.assertIn('FAIL fastboot program hands back', text)

    def test_an_image_without_the_frequency_limit_or_the_release_fails(self):
        entries = good_entries()
        entries['system/bin/recovery'] = (0o100755, b'\x7fELF recovery')
        code, text = self.check(entries)
        self.assertEqual(code, 1)
        self.assertIn('FAIL recovery releases the logical partitions', text)
        for change in ('script', 'older script', 'service'):
            entries = good_entries()
            if change == 'script':
                del entries['system/bin/pdx256-cpu.sh']
            elif change == 'older script':
                entries['system/bin/pdx256-cpu.sh'] = (0o100755, b'#!/system/bin/sh\n')
            else:
                entries['init.recovery.usb.rc'] = (0o100644, s1.START_RC.replace(s1.CPU_RC, '').encode())
            code, text = self.check(entries)
            self.assertEqual(code, 1, change)
            self.assertIn('FAIL processor frequency is limited at start', text, change)

    def test_an_image_without_the_property_library_fails(self):
        for change, row in (('absent', 'FAIL property library is in the image'),
                            ('unused', 'FAIL recovery program uses the property library')):
            entries = good_entries()
            if change == 'absent':
                del entries['system/lib64/' + s1.PROPLIB]
            else:
                entries['system/bin/recovery'] = (0o100755, b'\x7fELF recovery ' + s1.TEAMWIN_MARK)
            code, text = self.check(entries)
            self.assertEqual(code, 1, change)
            self.assertIn(row, text)
            self.assertEqual(text.count('FAIL '), 1, text)

    def test_an_image_without_the_task_profiles_fails(self):
        entries = good_entries()
        del entries['system/etc/task_profiles.json']
        code, text = self.check(entries)
        self.assertEqual(code, 1)
        self.assertIn('FAIL task profiles for the log service', text)

    def test_an_image_without_the_slot_service_fails(self):
        name = f'system/lib64/hw/{s1.SLOT_LIBRARY}.so'
        entries = good_entries()
        del entries[name]
        code, text = self.check(entries)
        self.assertEqual(code, 1)
        self.assertIn('FAIL slot service that only reads', text)
        entries[name] = (0o100644, b'\x7fELF some other slot service HIDL_FETCH_IBootControl')
        self.assertEqual(self.check(entries)[0], 1)

    def test_wrong_size_or_a_kernel_fails(self):
        self.assertEqual(self.check(good_entries(), size=8 << 20)[0], 1)
        self.assertEqual(self.check(good_entries(), kernel=5000)[0], 1)

    def test_not_an_image_stops(self):
        path = self.dir / 'recovery.img'
        path.write_bytes(b'something else' * 1000)
        code, text = run('check', str(path), '--tree', str(self.dir))
        self.assertEqual(code, 2)
        self.assertIn('STOP', text)


class Tree(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.tree = base / 'twrp-14.1'
        (self.tree / 'build/soong').mkdir(parents=True)
        (self.tree / 'build/soong/soong_ui.bash').write_text('#!/bin/bash\n')
        self.device = self.tree / s1.DEVICE
        (self.device / 'init').mkdir(parents=True)
        self.minui = self.tree / s1.MINUI
        self.minui.mkdir(parents=True)
        self.old = {'BoardConfig.mk': b'TW_OEM_BUILD := true\n', 'device.mk': b'# old\n',
                    'init/recovery.fstab': b'system /system ext4 ro wait\n'}
        for name, data in self.old.items():
            (self.device / name).write_bytes(data)
        (self.device / 'twrp_pdx256.mk').write_text('PRODUCT_NAME := twrp_pdx256\n')
        self.display = base / s1.OVERLAY
        self.display.mkdir(parents=True)
        self.pins = {}
        self.port = {name: DRIVER if name == s1.DRM else f'// port {name}\n'.encode()
                     for name in s1.DISPLAY}
        for name in s1.DISPLAY:
            (self.minui / name).write_text(f'// upstream {name}\n')
            (self.display / name).write_bytes(self.port[name])
            self.pins[name] = sha(self.port[name])
        self.readers = ''.join(
            f'bool Get{n}(FastbootDevice* device, std::string* message) {{\n'
            f'    if (!ok()) {{\n        {s1.FASTBOOT_OLD}\n    }}\n'
            f'    if (!more()) {{\n            {s1.FASTBOOT_OLD}\n    }}\n    return true;\n}}\n'
            for n in ('BatterySerialNumber', 'BatteryPartStatus')).encode()
        (self.tree / s1.FASTBOOT).parent.mkdir(parents=True)
        (self.tree / s1.FASTBOOT).write_bytes(self.readers)
        (self.tree / s1.PROFILES).parent.mkdir(parents=True)
        (self.tree / s1.PROFILES).write_text('{}\n')
        for name in s1.PROPLIB_SOURCES:
            (self.tree / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tree / name).write_text('\n')
        self.entry = ('#include "data.hpp"\n\n#include "partitions.hpp"\n\n'
                      'static void process_fastbootd_mode() {\n\t\tLOGINFO("starting fastboot\\n");\n\n'
                      + s1.TEAMWIN_OLD + '\n\t\tgui_msg("fastboot");\n}\n').encode()
        (self.tree / s1.TEAMWIN).parent.mkdir(parents=True, exist_ok=True)
        (self.tree / s1.TEAMWIN).write_bytes(self.entry)
        self.splash = ('<recovery version="{themeversion}">\n' + s1.SPLASH_FIX[0][0] + '</recovery>\n').encode()
        (self.tree / s1.SPLASH).parent.mkdir(parents=True)
        (self.tree / s1.SPLASH).write_bytes(self.splash)
        self.splash_pins = (s1.SPLASH_PINNED, s1.SPLASH_FIXED)
        s1.SPLASH_PINNED = sha(self.splash)
        s1.SPLASH_FIXED = sha(s1.rewrite(self.splash, s1.SPLASH_FIX, 'splash'))
        self.saved = (dict(s1.DISPLAY), dict(s1.BEFORE))
        s1.DISPLAY.clear()
        s1.DISPLAY.update(self.pins)
        s1.BEFORE.clear()
        s1.BEFORE.update({name: sha(data) for name, data in self.old.items()})
        self.addCleanup(self.restore)
        self.work = base / s1.WORK

    def restore(self):
        s1.SPLASH_PINNED, s1.SPLASH_FIXED = self.splash_pins
        s1.DISPLAY.clear()
        s1.DISPLAY.update(self.saved[0])
        s1.BEFORE.clear()
        s1.BEFORE.update(self.saved[1])

    def go(self, *argv):
        return run(*argv, '--tree', str(self.tree))

    def test_apply_then_undo(self):
        code, text = self.go('state')
        self.assertIn('not applied', text)
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        for name, new in s1.NEW.items():
            self.assertEqual((self.device / name).read_text(), new)
        for name in s1.DISPLAY:
            self.assertEqual((self.minui / name).read_bytes(),
                             s1.display_text(name, self.port[name]))
        self.assertNotEqual((self.minui / s1.DRM).read_bytes(), DRIVER)
        self.assertEqual((self.display / s1.DRM).read_bytes(), DRIVER)
        self.assertEqual((self.device / 'twrp_pdx256.mk').read_text(), 'PRODUCT_NAME := twrp_pdx256\n')
        self.assertIn('Stage 1 is applied.', self.go('state')[1])
        self.assertIn('Already applied', self.go('apply')[1])
        code, text = self.go('undo')
        self.assertEqual(code, 0, text)
        for name, data in self.old.items():
            self.assertEqual((self.device / name).read_bytes(), data)
        self.assertFalse((self.device / 'init/twrp.flags').exists())
        for name in s1.DISPLAY:
            self.assertEqual((self.minui / name).read_text(), f'// upstream {name}\n')

    def test_the_first_saved_copy_is_kept(self):
        self.go('apply')
        (self.device / 'BoardConfig.mk').write_text('# edited after apply\n')
        code, text = self.go('apply', '--force')
        self.assertEqual(code, 0, text)
        self.assertEqual((self.work / 'saved' / s1.DEVICE / 'BoardConfig.mk').read_bytes(),
                         self.old['BoardConfig.mk'])

    def test_unknown_device_file_stops_without_change(self):
        (self.device / 'BoardConfig.mk').write_text('# somebody else\n')
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertIn('Nothing was changed', text)
        self.assertEqual((self.device / 'device.mk').read_bytes(), self.old['device.mk'])
        self.assertFalse(self.work.exists())

    def test_another_display_port_stops_without_change(self):
        (self.display / 'graphics.cpp').write_text('// something else\n')
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertEqual((self.device / 'BoardConfig.mk').read_bytes(), self.old['BoardConfig.mk'])
        self.assertEqual((self.minui / 'truetype.cpp').read_text(), '// upstream truetype.cpp\n')

    def test_diagnostic_variant_and_back(self):
        self.go('apply')
        code, text = self.go('apply', '--diag')
        self.assertEqual(code, 0, text)
        self.assertIn('DIAGNOSTIC', text)
        self.assertEqual((self.device / 'device.mk').read_text(), s1.DIAG_MK)
        for name, body in s1.DIAG.items():
            self.assertEqual((self.device / name).read_text(), body)
        self.assertIn('DIAGNOSTIC variant of stage 1 is applied', self.go('state')[1])
        self.assertIn('Already applied', self.go('apply', '--diag')[1])
        # The variant replaces the empty USB script and adds the reporter.
        self.assertNotIn('init/init.recovery.usb.rc:', s1.DIAG_MK)
        self.assertIn('init/pdx256-diag.rc:$(TARGET_COPY_OUT_RECOVERY)/root/init.recovery.usb.rc', s1.DIAG_MK)
        self.assertIn('root/system/bin/pdx256-diag.sh', s1.DIAG_MK)
        # Both variants switch enforcement off first, from the su domain.
        for text in (s1.START_RC, s1.DIAG_RC):
            self.assertIn('on early-init\n    exec u:r:su:s0 root root -- /system/bin/setenforce 0\n', text)
        self.assertTrue(s1.DIAG_RC.startswith(s1.START_RC))
        self.assertIn('seclabel u:r:su:s0', s1.DIAG_RC)
        # The reporter never restarts the phone and never stops the kernel.
        for text in (s1.DIAG_RC, s1.DIAG_SH):
            self.assertNotIn('sysrq', text)
            self.assertNotIn('reboot', text.replace('boot-recovery', ''))
            self.assertNotIn('powerctl', text)
        self.assertIn('for at in 20 60; do', s1.DIAG_SH)
        # A half-made variant is neither.
        (self.device / 'init/pdx256-diag.sh').unlink()
        self.assertIn('not applied', self.go('state')[1])
        self.assertEqual(self.go('build')[0], 2)
        # Back to the ordinary build: the extra files go.
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        self.assertEqual((self.device / 'device.mk').read_text(), s1.DEVICE_MK)
        for name in s1.DIAG:
            self.assertFalse((self.device / name).exists())
        self.assertIn('Stage 1 is applied.', self.go('state')[1])
        # Undo from the variant leaves nothing of it behind.
        self.go('apply', '--diag')
        self.assertEqual(self.go('undo')[0], 0)
        for name in s1.DIAG:
            self.assertFalse((self.device / name).exists())
        self.assertEqual((self.device / 'device.mk').read_bytes(), self.old['device.mk'])

    def test_files_of_an_earlier_tool_version_are_replaced(self):
        self.go('apply')
        import hashlib
        for stale in ('# device.mk of the first tool version\n',):
            (self.device / 'device.mk').write_text(stale)
            real = s1.PRIOR['device.mk']
            s1.PRIOR['device.mk'] = real + (hashlib.sha256(stale.encode()).hexdigest(),)
            self.addCleanup(s1.PRIOR.__setitem__, 'device.mk', real)
        (self.device / 'init/pdx256-diag.sh').write_text('#!/system/bin/sh\n# older reporter\n')
        (self.device / 'init/pdx256-diag.rc').write_text('# older\n')
        (self.device / 'BoardConfig.mk').write_text('# board file of an earlier tool version\n')
        real = s1.PRIOR['BoardConfig.mk']
        s1.PRIOR['BoardConfig.mk'] = real + (sha(b'# board file of an earlier tool version\n'),)
        self.addCleanup(s1.PRIOR.__setitem__, 'BoardConfig.mk', real)
        self.assertIn('prior', self.go('state')[1])
        code, text = self.go('apply', '--diag')
        self.assertEqual(code, 0, text)
        self.assertEqual((self.device / 'init/pdx256-diag.sh').read_text(), s1.DIAG_SH)
        (self.device / 'init/pdx256-diag.sh').write_text('#!/system/bin/sh\n# older reporter\n')
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        self.assertFalse((self.device / 'init/pdx256-diag.sh').exists())
        # Somebody else's device.mk still stops it.
        (self.device / 'device.mk').write_text('# unknown\n')
        self.assertEqual(self.go('apply')[0], 2)

    def test_a_tree_of_the_previous_tool_version_is_brought_up(self):
        # What the tool wrote before the task profiles, before the frequency
        # limit, and before the loader path and the slot service.
        make = s1.DEVICE_MK.replace(s1.PROFILES_MK, '')
        self.assertIn(sha(make.encode()), s1.PRIOR['device.mk'])
        self.assertIn(sha(s1.DIAG_MK.replace(s1.PROFILES_MK, '').encode()), s1.PRIOR['device.mk'])
        start = s1.START_RC.replace(s1.CPU_RC, '')
        make = make.replace(s1.CPU_MK, '')
        self.assertIn(sha(start.encode()), s1.PRIOR['init/pdx256-start.rc'])
        self.assertIn(sha(make.encode()), s1.PRIOR['device.mk'])
        self.assertIn(sha(s1.DIAG_MK.replace(s1.PROFILES_MK, '').replace(s1.CPU_MK, '').encode()),
                      s1.PRIOR['device.mk'])
        start = start.replace(s1.LOADER_RC, '')
        make = make.replace(s1.SLOT_MK, '')
        self.assertIn(sha(start.encode()), s1.PRIOR['init/pdx256-start.rc'])
        self.assertIn(sha(make.encode()), s1.PRIOR['device.mk'])
        self.go('apply')
        (self.device / 'init/pdx256-start.rc').write_text(start)
        (self.device / 'device.mk').write_text(make)
        for name in ('slots/Android.bp', 'slots/BootControl.cpp', 'init/pdx256-cpu.sh'):
            (self.device / name).unlink()
        (self.device / 'slots').rmdir()
        for name in s1.PATCHES:
            (self.tree / name).write_bytes((self.work / 'saved' / name).read_bytes())
        record = self.work / 'saved.json'
        listing = json.loads(record.read_text())
        for name in ('init/pdx256-start.rc', 'slots/Android.bp', 'slots/BootControl.cpp',
                     'init/pdx256-cpu.sh'):
            del listing[s1.DEVICE + '/' + name]
        for name in s1.PATCHES:
            del listing[name]
        record.write_text(json.dumps(listing))
        code, text = self.go('state')
        self.assertIn('not applied', text)
        self.assertEqual(self.go('build')[0], 2)
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        self.assertEqual((self.device / 'slots/BootControl.cpp').read_text(), s1.SLOT_CPP)
        self.assertEqual((self.device / 'init/pdx256-start.rc').read_text(), s1.START_RC)
        listing = json.loads(record.read_text())
        for name in ('init/pdx256-start.rc', 'slots/Android.bp', 'slots/BootControl.cpp',
                     'init/pdx256-cpu.sh'):
            self.assertIsNone(listing[s1.DEVICE + '/' + name], name)
        self.assertEqual((self.device / 'init/pdx256-cpu.sh').read_text(), s1.CPU_SH)
        self.assertEqual(s1.patch_state(s1.TEAMWIN, (self.tree / s1.TEAMWIN).read_bytes()), 'stage1')
        code, text = self.go('undo')
        self.assertEqual(code, 0, text)
        self.assertEqual((self.tree / s1.TEAMWIN).read_bytes(), self.entry)
        self.assertEqual((self.tree / s1.FASTBOOT).read_bytes(), self.readers)
        self.assertFalse((self.device / 'init/pdx256-cpu.sh').exists())
        self.assertFalse((self.device / 'slots').exists())
        self.assertFalse((self.device / 'init/pdx256-start.rc').exists())
        self.assertEqual((self.device / 'device.mk').read_bytes(), self.old['device.mk'])

    def test_the_release_of_logical_partitions_in_fastboot_mode(self):
        source = self.tree / s1.TEAMWIN
        self.assertEqual(self.go('apply')[0], 0)
        text = source.read_text()
        self.assertNotIn('#ifdef', text)
        self.assertNotIn('#endif', text)
        self.assertEqual(text.count('PartitionManager.Unmap_Super_Devices();'), 1)
        self.assertIn(s1.TEAMWIN_MARK.decode() + '\\n",', text)
        self.assertEqual(text.count('{'), text.count('}'))
        self.assertEqual(text.count('('), text.count(')'))
        for line in ('#include <dirent.h>', '#include <vector>', '#include <fs_mgr_dm_linear.h>'):
            self.assertEqual(text.count(line), 1)
            self.assertLess(text.index(line), text.index('process_fastbootd_mode'))
        self.assertEqual(text.count('#include "partitions.hpp"'), 1)
        self.assertIn('android::fs_mgr::DestroyLogicalPartition(name)', text)
        self.assertIn('Already applied', self.go('apply')[1])
        # The tree as the previous version of this tool left it is brought up.
        earlier = self.entry.decode().replace(s1.PATCHES_PRIOR[s1.TEAMWIN][1], s1.PATCHES_PRIOR[s1.TEAMWIN][0])
        self.assertNotEqual(earlier.encode(), self.entry)
        source.write_text(earlier)
        self.assertIn('prior   ' + s1.TEAMWIN, self.go('state')[1])
        self.assertEqual(self.go('apply')[0], 0)
        self.assertEqual(source.read_text(), text)
        self.assertEqual(self.go('undo')[0], 0)
        self.assertEqual(source.read_bytes(), self.entry)
        source.write_bytes(self.entry.replace(b'#ifdef TW_LOAD_VENDOR_MODULES', b'#if 0'))
        code, text = self.go('apply')
        self.assertEqual(code, 2, text)
        self.assertIn('Nothing was changed', text)
        self.assertEqual((self.tree / s1.FASTBOOT).read_bytes(), self.readers)

    def test_apply_needs_the_task_profiles_in_the_tree(self):
        (self.tree / s1.PROFILES).unlink()
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertIn('Nothing was changed', text)
        self.assertEqual((self.device / 'device.mk').read_bytes(), self.old['device.mk'])
        self.assertEqual((self.tree / s1.TEAMWIN).read_bytes(), self.entry)

    def test_apply_needs_the_property_library_source(self):
        (self.tree / s1.PROPLIB_SOURCES[1]).unlink()
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertIn('Nothing was changed', text)
        self.assertEqual((self.device / 'BoardConfig.mk').read_bytes(), self.old['BoardConfig.mk'])
        self.assertEqual((self.tree / s1.TEAMWIN).read_bytes(), self.entry)

    def test_the_board_file_of_the_previous_version_is_known(self):
        start = s1.BOARD.index('# The recovery has no battery data yet')
        end = s1.BOARD.index('TW_NO_BATT_PERCENT := true\n') + len('TW_NO_BATT_PERCENT := true\n')
        shown = s1.BOARD[:start] + s1.BOARD[end:]       # with the battery level shown
        self.assertIn(sha(shown.encode()), s1.PRIOR['BoardConfig.mk'])
        self.assertIn(sha((shown + s1.FOX_BOARD[len(s1.BOARD):]).encode()),
                      s1.FOX_PRIOR['BoardConfig.mk'])
        earlier = shown[:shown.index('# TeamWin takes two storage settings')]
        self.assertTrue(s1.BOARD.endswith('TW_INCLUDE_RESETPROP := true\n'))
        self.assertIn(sha(earlier.encode()), s1.PRIOR['BoardConfig.mk'])
        earlier = shown[:shown.index('# The library reaches the image')]
        self.assertTrue(earlier.endswith('TW_INCLUDE_LIBRESETPROP := true\n'))
        self.assertIn(sha(earlier.encode()), s1.PRIOR['BoardConfig.mk'])

    def test_the_package_that_changes_nothing(self):
        import shutil
        import subprocess
        import zipfile
        code, text = run('testzip', '--tree', str(self.tree))
        self.assertEqual(code, 0, text)
        path = self.work / s1.TESTZIP
        first = path.read_bytes()
        with zipfile.ZipFile(path) as package:
            self.assertIsNone(package.testzip())
            names = package.namelist()
            script = package.read('META-INF/com/google/android/update-binary').decode()
            mode = package.getinfo('META-INF/com/google/android/update-binary').external_attr >> 16
        self.assertEqual(names, ['META-INF/com/google/android/update-binary',
                                 'META-INF/com/google/android/updater-script'])
        self.assertEqual(script, s1.TESTZIP_SCRIPT)
        self.assertEqual(mode & 0o777, 0o755)
        run('testzip', '--tree', str(self.tree))
        self.assertEqual(path.read_bytes(), first)          # the same bytes every time
        # The installer as a recovery runs it: version, message descriptor, path.
        # It may only write to that descriptor.
        for word in ('dd ', 'mount', 'rm ', 'flash', '/dev/block', 'setprop', 'reboot', 'by-name'):
            self.assertNotIn(word, script, word)
        self.assertEqual(script.count('>>'), 2)
        self.assertEqual(script.count('>> "$OUT"'), 2)
        self.assertEqual(script.count('>'), 4)
        for shell in [s for s in ('sh', 'bash', 'dash') if shutil.which(s)]:
            with tempfile.TemporaryDirectory() as temp:
                fake = Path(temp) / 'getprop'
                fake.write_text('#!/bin/sh\necho "value of $1"\n')
                fake.chmod(0o755)
                (Path(temp) / 'update-binary').write_text(script)
                out = Path(temp) / 'messages'
                with open(out, 'w') as messages:
                    ran = subprocess.run(
                        [shell, str(Path(temp) / 'update-binary'), '3', str(messages.fileno()), '/sideload/package.zip'],
                        env=dict(os.environ, PATH=temp + ':' + os.environ['PATH']),
                        pass_fds=(messages.fileno(),), capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, '', ''), shell)
                shown = out.read_text().splitlines()
                self.assertEqual(shown[0], 'ui_print pdx256 install test')
                self.assertIn('ui_print package: /sideload/package.zip', shown)
                self.assertIn('ui_print slot: value of ro.boot.slot_suffix', shown)
                self.assertEqual(shown[-2], 'ui_print Nothing on the phone was changed.')
                self.assertEqual(len(shown), 10)
                self.assertEqual(sorted(p.name for p in Path(temp).iterdir()),
                                 ['getprop', 'messages', 'update-binary'])

    def test_battery_readers_of_the_fastboot_program(self):
        source = self.tree / s1.FASTBOOT
        self.assertEqual(self.go('apply')[0], 0)
        text = source.read_text()
        self.assertEqual(text.count(s1.FASTBOOT_NEW), 4)
        self.assertNotIn('WriteFail', text)
        self.assertEqual(text.replace(s1.FASTBOOT_NEW, s1.FASTBOOT_OLD).encode(), self.readers)
        self.assertIn('Already applied', self.go('apply')[1])
        self.assertEqual(self.go('undo')[0], 0)
        self.assertEqual(source.read_bytes(), self.readers)
        # Half changed, or without the readers: stop and change nothing.
        for odd in (self.readers.replace(s1.FASTBOOT_OLD.encode(), s1.FASTBOOT_NEW.encode(), 1),
                    b'// another version\n'):
            source.write_bytes(odd)
            code, text = self.go('apply')
            self.assertEqual(code, 2, text)
            self.assertIn('Nothing was changed', text)
            self.assertEqual(source.read_bytes(), odd)
            self.assertEqual((self.device / 'device.mk').read_bytes(), self.old['device.mk'])
        source.unlink()
        self.assertEqual(self.go('apply')[0], 2)

    def test_somebody_elses_slot_files_are_kept_for_undo(self):
        (self.device / 'slots').mkdir()
        (self.device / 'slots/Android.bp').write_text('// theirs\n')
        self.assertEqual(self.go('apply')[0], 2)
        self.assertEqual((self.device / 'slots/Android.bp').read_text(), '// theirs\n')
        self.assertEqual(self.go('apply', '--force')[0], 0)
        self.assertEqual((self.device / 'slots/Android.bp').read_text(), s1.SLOT_BP)
        self.assertEqual(self.go('undo')[0], 0)
        self.assertEqual((self.device / 'slots/Android.bp').read_text(), '// theirs\n')
        self.assertFalse((self.device / 'slots/BootControl.cpp').exists())

    def test_the_unfixed_driver_in_the_tree_is_replaced(self):
        self.go('apply')
        (self.minui / s1.DRM).write_bytes(DRIVER)       # as an earlier tool version left it
        code, text = self.go('state')
        self.assertIn('prior', text)
        self.assertIn('not applied', text)
        self.assertEqual(self.go('build')[0], 2)
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        self.assertEqual(sha((self.minui / s1.DRM).read_bytes()), s1.DRM_FIXED)

    def build_with(self, entries):
        out = self.tree / s1.OUT / s1.PRODUCT
        (self.tree / 'prepared.img').write_bytes(image(entries))
        script = self.tree / 'build/soong/soong_ui.bash'
        script.write_text(f'#!/bin/bash\nmkdir -p {out} && cp prepared.img {out}/recovery.img\n')
        script.chmod(0o755)
        if os.geteuid() == 0:
            real, os.geteuid = os.geteuid, lambda: 1000
            self.addCleanup(setattr, os, 'geteuid', real)
        return self.go('build')

    def test_splash_page_names_the_port_and_goes_back(self):
        self.go('apply')
        page = (self.tree / s1.SPLASH).read_bytes()
        self.assertIn(s1.SPLASH_MARK, page)
        self.assertIn(b'Recovery Project %tw_version%', page)       # TeamWin's own line stays
        self.assertEqual((self.work / 'saved' / s1.SPLASH).read_bytes(), self.splash)
        # The copy the build made earlier has the theme version filled in.
        built = self.tree / s1.OUT / s1.PRODUCT / 'recovery/root/twres/splash.xml'
        built.parent.mkdir(parents=True)
        earlier = self.splash.replace(b'{themeversion}', b'3')
        built.write_bytes(earlier)
        code, text = self.build_with(good_entries())
        self.assertEqual(code, 0, text)
        self.assertIn(s1.SPLASH_MARK, built.read_bytes())
        self.assertIn(b'version="3"', built.read_bytes())
        once = built.read_bytes()
        self.build_with(good_entries())
        self.assertEqual(built.read_bytes(), once)
        self.assertEqual(self.go('undo')[0], 0)
        self.assertEqual((self.tree / s1.SPLASH).read_bytes(), self.splash)
        self.assertEqual(built.read_bytes(), earlier)

    def test_an_image_without_the_new_splash_fails_the_check(self):
        self.go('apply')
        entries = good_entries()
        entries['twres/splash.xml'] = (0o100644, b'<recovery/>')
        code, text = self.build_with(entries)
        self.assertEqual(code, 1, text)
        self.assertIn('FAIL splash page names the port', text)

    def test_another_splash_page_stops_apply(self):
        (self.tree / s1.SPLASH).write_text('<recovery/>\n')
        code, text = self.go('apply')
        self.assertEqual(code, 2, text)
        self.assertEqual((self.device / 'BoardConfig.mk').read_bytes(), self.old['BoardConfig.mk'])

    def test_build_makes_the_library_copy_run_again(self):
        self.go('apply')
        root = self.tree / s1.OUT / s1.PRODUCT / 'recovery/root'
        root.mkdir(parents=True)
        for name in ('relink_libraries-timestamp', 'relink_binaries-timestamp'):
            (root / name).write_bytes(b'')
        (root / 'init.rc').write_text('kept\n')
        code, text = self.build_with(good_entries())
        self.assertEqual(code, 0, text)
        self.assertIn('copied into the recovery again', text)
        self.assertEqual(sorted(p.name for p in root.iterdir()), ['init.rc'])
        # Without markers it says so and still builds.
        code, text = self.build_with(good_entries())
        self.assertEqual(code, 0, text)
        self.assertIn('no copy markers', text)

    def diag_entries(self):
        entries = good_entries()
        entries['init.recovery.usb.rc'] = (0o100644, s1.DIAG_RC.encode())
        entries['system/bin/pdx256-diag.sh'] = (0o100644, s1.DIAG_SH.encode())
        return entries

    def test_diagnostic_build_is_kept_apart(self):
        self.go('apply', '--diag')
        code, text = self.build_with(self.diag_entries())
        self.assertEqual(code, 0, text)
        self.assertIn('DIAGNOSTIC VARIANT', text)
        self.assertTrue((self.work / s1.DIAG_RESULT).is_file())
        self.assertFalse((self.work / s1.RESULT).exists())

    def test_image_and_tree_must_be_the_same_variant(self):
        # A stale ordinary image while the tree asks for the variant, and the reverse.
        self.go('apply', '--diag')
        code, text = self.build_with(good_entries())
        self.assertEqual(code, 1, text)
        self.assertIn('FAIL the image is the diagnostic variant', text)
        self.go('apply')
        code, text = self.build_with(self.diag_entries())
        self.assertEqual(code, 1, text)
        self.assertIn('FAIL the image is the ordinary build', text)
        # A variant image with an altered reporter fails by itself.
        entries = self.diag_entries()
        entries['system/bin/pdx256-diag.sh'] = (0o100644, b'#!/system/bin/sh\nreboot\n')
        self.go('apply', '--diag')
        code, text = self.build_with(entries)
        self.assertEqual(code, 1, text)
        self.assertIn('FAIL diagnostic variant: start-up script and reporter as written', text)

    def test_build_needs_apply_and_undo_needs_a_save(self):
        self.assertEqual(self.go('build')[0], 2)
        self.assertEqual(self.go('undo')[0], 2)

    def test_build_runs_the_driver_and_checks_the_image(self):
        self.go('apply')
        out = self.tree / s1.OUT / s1.PRODUCT
        script = self.tree / 'build/soong/soong_ui.bash'
        source = self.tree / 'prepared.img'
        source.write_bytes(image(good_entries()))
        script.write_text('#!/bin/bash\n'
                          'echo "$TARGET_PRODUCT $TARGET_RELEASE $TARGET_BUILD_VARIANT $OUT_DIR '
                          '$BUILD_USERNAME $BUILD_HOSTNAME $*" > driver.txt\n'
                          'echo "$OUT|$ANDROID_PRODUCT_OUT|$TOP|$ALLOW_MISSING_DEPENDENCIES" > lunch.txt\n'
                          f'mkdir -p {out} && cp prepared.img {out}/recovery.img\n')
        script.chmod(0o755)
        if os.geteuid() == 0:
            self.assertEqual(self.go('build')[0], 2)      # refuses to build as root
            real, os.geteuid = os.geteuid, lambda: 1000
            self.addCleanup(setattr, os, 'geteuid', real)
        code, text = self.go('build', '-j', '3')
        self.assertEqual(code, 0, text)
        self.assertIn('BUILD PASSED', text)
        self.assertIn('Do not write it to the phone yet', text)
        self.assertEqual((self.tree / 'driver.txt').read_text().split(),
                         ['twrp_pdx256', 'ap2a', 'userdebug', s1.OUT, 'builder', 'pdx256',
                          '--make-mode', '-j3', 'recoveryimage'])
        # What `lunch` sets, and the switch a recovery-only checkout needs.
        self.assertEqual((self.tree / 'lunch.txt').read_text().strip(),
                         f'{out}|{out}|{self.tree}|true')
        self.assertTrue(out.is_absolute())
        self.assertEqual((self.work / s1.RESULT).read_bytes(), source.read_bytes())

    def test_failed_build_shows_the_error_log(self):
        self.go('apply')
        script = self.tree / 'build/soong/soong_ui.bash'
        script.write_text('#!/bin/bash\nmkdir -p "$OUT_DIR"\n'
                          'echo "FAILED: ninja: missing module nano" > "$OUT_DIR/error.log"\nexit 1\n')
        script.chmod(0o755)
        real, os.geteuid = os.geteuid, lambda: 1000
        self.addCleanup(setattr, os, 'geteuid', real)
        code, text = self.go('build')
        self.assertEqual(code, 2)
        self.assertIn('missing module nano', text)
        self.assertFalse((self.work / s1.RESULT).exists())

    def test_facts_report(self):
        stock = self.tree.parent / 'stock.img'
        entries = good_entries()
        entries['init.recovery.sony.rc'] = (0o100644, b'on boot\n    start vendor.sony\n')
        entries['lib/modules/panel.ko'] = (0o100644, b'\x7fELF module')
        entries['system/etc/selinux/plat_file_contexts'] = (
            0o100644, b'/dev/dri/card0 u:object_r:graphics_device:s0\n/dev/null u:object_r:null:s0\n')
        stock.write_bytes(image(entries))
        policy = self.tree / 'bootable/recovery/sepolicy'
        policy.mkdir(parents=True)
        (policy / 'twrp.te').write_text('type twrp;\npermissive recovery;\n')
        code, text = self.go('facts', '--stock', str(stock))
        self.assertEqual(code, 0, text)
        report = (self.work / 'facts.txt').read_text()
        self.assertIn('permissive recovery;', report)
        self.assertIn('start vendor.sony', report)
        self.assertIn('lib/modules/panel.ko', report)
        self.assertIn('/dev/dri/card0', report)
        self.assertNotIn('/dev/null', report)
        self.assertNotIn(str(Path.home()) + '/', report.replace(str(self.tree.parent), ''))


class Texts(unittest.TestCase):
    def test_device_files_are_consistent(self):
        self.assertNotIn('TW_OEM_BUILD', s1.BOARD)
        self.assertIn('TARGET_USERIMAGES_USE_F2FS := true', s1.BOARD)
        self.assertIn('init/twrp.flags:$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.flags', s1.DEVICE_MK)
        for text in (s1.BOARD, s1.DEVICE_MK, s1.FSTAB, s1.FLAGS):
            self.assertTrue(text.endswith('\n'))
            self.assertFalse(any(line != line.rstrip() for line in text.splitlines()))
        # v2 rows: device, mount point, type, options, flags.
        rows = [line.split() for line in s1.FSTAB.splitlines() if line and line[0] != '#']
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(len(row) == 5 for row in rows))
        self.assertEqual(sum('logical' in row[4] for row in rows), 7)
        data = next(row for row in rows if row[1] == '/data')
        self.assertIn('keydirectory=/metadata/vold/metadata_encryption', data[4])
        # v1 rows: every one names a device by-name or the card, and its flags.
        for line in s1.FLAGS.splitlines():
            if line and line[0] != '#':
                row = line.split()
                self.assertTrue(row[0].startswith('/') and row[2].startswith('/dev/block/'), line)
                flags = line[line.index('flags='):]
                self.assertEqual(flags.count('"') % 2, 0, line)
                self.assertNotIn(',', flags)
        self.assertNotIn('super', s1.FLAGS.replace('super partition', ''))

    def test_screen_timer_is_not_switched_off(self):
        # With TW_NO_SCREEN_TIMEOUT the power key only shows the lock page.
        for line in s1.BOARD.splitlines():
            if not line.startswith('#'):
                self.assertNotIn('TW_NO_SCREEN_TIMEOUT', line)
                self.assertNotIn('TW_NO_SCREEN_BLANK', line)

    def test_display_fix_is_pinned(self):
        self.assertEqual(sha(DRIVER), s1.DISPLAY[s1.DRM])
        fixed = s1.display_text(s1.DRM, DRIVER)
        self.assertEqual(sha(fixed), s1.DRM_FIXED)
        self.assertNotIn(b'void bridgeBlank(minui_backend*, bool) {}', fixed)
        for mark in s1.MARKS[1:]:
            self.assertIn(mark, fixed)
        for name in s1.DISPLAY:
            if name != s1.DRM:
                self.assertEqual(s1.display_text(name, b'x'), b'x')
                self.assertEqual(s1.display_want(name), s1.DISPLAY[name])

    def test_screen_off_and_on_against_a_stand_in_display(self):
        import shutil
        import subprocess
        compiler = shutil.which('g++') or shutil.which('clang++')
        if not compiler or not Path('/usr/include/drm/drm_mode.h').is_file():
            self.skipTest('no C++ compiler or kernel display headers here')
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / 'pixelflinger').mkdir()
            (temp / 'pixelflinger/pixelflinger.h').write_text('')
            (temp / 'graphics.h').write_text('')
            shutil.copy(HERE / 'display_blank_harness.cpp', temp)
            for driver, passes in ((s1.display_text(s1.DRM, DRIVER), True), (DRIVER, False)):
                (temp / 'graphics_drm.cpp').write_bytes(driver)
                made = subprocess.run([compiler, '-std=c++17', '-O1', '-I', str(temp), '-o',
                                       str(temp / 'harness'), str(temp / 'display_blank_harness.cpp')],
                                      capture_output=True, text=True)
                self.assertEqual(made.returncode, 0, made.stderr)
                ran = subprocess.run([str(temp / 'harness')], capture_output=True, text=True)
                self.assertEqual(ran.returncode == 0, passes, ran.stdout)
                self.assertIn('HARNESS PASSED' if passes else 'FAILED: screen off shows black',
                              ran.stdout)

    def test_start_script_and_slot_service_texts(self):
        self.assertTrue(s1.START_RC.endswith(s1.LOADER_RC + s1.CPU_RC))
        self.assertIn('/system/bin/pdx256-cpu.sh', s1.CPU_RC)
        self.assertIn('init/pdx256-cpu.sh:$(TARGET_COPY_OUT_RECOVERY)/root/system/bin/pdx256-cpu.sh \\\n',
                      s1.DEVICE_MK)
        self.assertIn(s1.PROFILES + ':$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/task_profiles.json\n\n',
                      s1.DEVICE_MK)
        self.assertIn('pdx256-cpu.sh', s1.DIAG_MK)
        self.assertNotIn('$', s1.CPU_RC)             # init would read it as a property
        lines = s1.START_RC.splitlines()
        first = lines.index('on early-init')
        self.assertIn('setenforce 0', lines[first + 1])           # before anything else
        self.assertIn(f'    symlink {s1.LOADER_HAVE} {s1.LOADER_WANTED}', lines)
        self.assertIn(f'    mkdir {s1.LOADER_WANTED.rsplit("/", 1)[0]} 0755 root root', lines)
        self.assertLess(lines.index(f'    mkdir {s1.LOADER_WANTED.rsplit("/", 1)[0]} 0755 root root'),
                        lines.index(f'    symlink {s1.LOADER_HAVE} {s1.LOADER_WANTED}'))
        self.assertTrue(s1.DIAG_RC.startswith(s1.START_RC))
        # One name for the library: package list, build file, image check.
        self.assertIn(f'\n    {s1.SLOT_LIBRARY}\n', s1.DEVICE_MK)
        self.assertIn(f'\n    {s1.SLOT_LIBRARY}\n', s1.DIAG_MK)
        self.assertIn(f'name: "{s1.SLOT_LIBRARY}"', s1.SLOT_BP)
        self.assertTrue(s1.SLOT_LIBRARY.startswith('android.hardware.boot@1.0-impl'))
        self.assertIn('recovery: true', s1.SLOT_BP)
        self.assertIn('relative_install_path: "hw"', s1.SLOT_BP)
        for mark in s1.SLOT_MARKS:
            self.assertIn(mark.decode(), s1.SLOT_CPP)
        # The service has no way to write: no block device, no ioctl, one
        # write call, and that one goes to the kernel log.
        for word in ('/dev/block', 'ioctl', 'O_RDWR', 'by-name', 'misc', 'fopen', 'ofstream'):
            self.assertNotIn(word, s1.SLOT_CPP, word)
        self.assertEqual(s1.SLOT_CPP.count('open('), 1)
        self.assertIn('open("/dev/kmsg", O_WRONLY | O_CLOEXEC)', s1.SLOT_CPP)
        self.assertEqual(s1.SLOT_CPP.count('write('), 1)
        for text in (s1.SLOT_BP, s1.SLOT_CPP, s1.START_RC):
            self.assertTrue(text.endswith('\n'))
            self.assertFalse(any(line != line.rstrip() for line in text.splitlines()))

    def test_frequency_limit_script(self):
        import shutil
        import subprocess
        shells = [s for s in ('sh', 'bash', 'dash', 'mksh') if shutil.which(s)]
        self.assertTrue(shells)
        for shell in shells:
            with tempfile.TemporaryDirectory() as temp:
                temp = Path(temp)
                script = temp / 'pdx256-cpu.sh'
                script.write_text(s1.CPU_SH)
                top = temp / 'sys/devices/system/cpu/cpufreq'
                start = {'policy0': '3532800', 'policy6': '4320000', 'policy9': '1401600'}
                for name, value in start.items():
                    (top / name).mkdir(parents=True)
                    (top / name / 'scaling_max_freq').write_text(value + '\n')
                    (top / name / 'scaling_governor').write_text('performance\n')
                (top / 'policy_without_a_limit').mkdir()
                log = temp / 'log'
                env = dict(os.environ, PDX256_SYS=str(temp / 'sys'), PDX256_LOG=str(log),
                           PDX256_PAUSES='0 0 0')
                ran = subprocess.run([shell, str(script)], env=env, capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, '', ''), shell)
                limit = str(s1.CPU_LIMIT)
                self.assertEqual((top / 'policy0/scaling_max_freq').read_text().strip(), limit, shell)
                self.assertEqual((top / 'policy6/scaling_max_freq').read_text().strip(), limit, shell)
                self.assertEqual((top / 'policy9/scaling_max_freq').read_text().strip(), '1401600', shell)
                self.assertEqual((top / 'policy0/scaling_governor').read_text(), 'performance\n')
                self.assertIn(f'policy6 limited to {limit} kHz, was 4320000', log.read_text())
                # Nothing to limit, or no frequency driver at all: quiet, no error.
                log.unlink()
                ran = subprocess.run([shell, str(script)], env=env, capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stderr), (0, ''), shell)
                self.assertFalse(log.exists())
                env['PDX256_SYS'] = str(temp / 'nothing')
                ran = subprocess.run([shell, str(script)], env=env, capture_output=True, text=True)
                self.assertEqual((ran.returncode, ran.stdout, ran.stderr), (0, '', ''), shell)
        self.assertIn('PAUSES=${PDX256_PAUSES:-0 2 5 10 20}', s1.CPU_SH)

    def test_slot_service_against_stand_ins(self):
        import shutil
        import subprocess
        compiler = shutil.which('g++') or shutil.which('clang++')
        if not compiler:
            self.skipTest('no C++ compiler here')
        accepts = s1.SLOT_CPP.replace('_hidl_cb(refuse("make another slot the active one"));',
                                      'CommandResult done; done.success = true; _hidl_cb(done);')
        self.assertNotEqual(accepts, s1.SLOT_CPP)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            for name in ('android/hardware/boot/1.0/IBootControl.h', 'hidl/Status.h',
                         'sys/system_properties.h'):
                (temp / 'inc' / name).parent.mkdir(parents=True, exist_ok=True)
                (temp / 'inc' / name).write_text('')
            shutil.copy(HERE / 'slot_service_harness.cpp', temp)
            for source, passes in ((s1.SLOT_CPP, True), (accepts, False)):
                (temp / 'BootControl.cpp').write_text(source)
                made = subprocess.run([compiler, '-std=c++17', '-Wall', '-Werror', '-O1',
                                       '-I', str(temp / 'inc'), '-o', str(temp / 'harness'),
                                       str(temp / 'slot_service_harness.cpp')],
                                      capture_output=True, text=True)
                self.assertEqual(made.returncode, 0, made.stderr)
                ran = subprocess.run([str(temp / 'harness')], capture_output=True, text=True)
                self.assertEqual(ran.returncode == 0, passes, ran.stdout)
                self.assertIn('HARNESS PASSED' if passes else 'FAILED: a slot switch is refused',
                              ran.stdout)

    def test_earlier_device_mk_is_recognised(self):
        earlier = s1.DEVICE_MK.replace(s1.SLOT_MK, '').replace(s1.PROFILES_MK, '').replace(s1.CPU_MK, '').replace('init/pdx256-start.rc:', 'init/init.recovery.usb.rc:').replace(
            'init.recovery.usb.rc \\\n    device/sony/pdx256/init/twrp.flags:'
            '$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.flags\n', 'init.recovery.usb.rc\n')
        self.assertEqual(sha(earlier.encode()), s1.BEFORE['device.mk'])



class Fox(unittest.TestCase):
    """The same commands on a stand-in for the OrangeFox tree."""
    restore = Tree.restore
    go = Tree.go

    def setUp(self):
        Tree.setUp(self)        # the stand-in tree, without TeamWin's tests
        base = Path(self.temp.name)
        (self.tree / s1.FOX_SIGN).write_text('# OrangeFox\n')
        self.entry = ('#include "data.hpp"\n\n#include "partitions.hpp"\n\n'
                      'static void process_fastbootd_mode() {\n\t\tLOGINFO("starting fastboot\\n");\n\n'
                      + s1.FOX_ENTRY_OLD + '\n\t\tgui_msg("fastboot");\n}\n').encode()
        (self.tree / s1.TEAMWIN).write_bytes(self.entry)
        self.sizes = {}
        for name in s1.FOX_SIZE_FILES:
            body = f'// {name}\nvoid make() {{\n\t{s1.FOX_SIZE_OLD}\n\tsurface->width = w;\n}}\n'.encode()
            (self.tree / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tree / name).write_bytes(body)
            self.sizes[name] = body
        for name, pairs in s1.FOX_RAND.items():
            (self.tree / name).parent.mkdir(parents=True, exist_ok=True)
            (self.tree / name).write_text('/* stand-in */\n' + '\n   body();\n}\n'.join(old for old, new in pairs) + '\n')
        self.fox_pins = (s1.FOX_BEFORE, s1.FOX_RES_WANT, s1.FOX_SPLASH)
        s1.FOX_BEFORE = {name: sha(data) for name, data in self.old.items()}
        s1.FOX_RES_WANT = sha(self.port[s1.FOX_RES] + s1.FOX_RES_ADD.encode())
        s1.FOX_SPLASH = sha(self.splash)
        self.addCleanup(self.restore_fox)
        self.work = base / s1.FOX_WORK
        self.before = self.listing()

    def restore_fox(self):
        s1.FOX_BEFORE, s1.FOX_RES_WANT, s1.FOX_SPLASH = self.fox_pins

    def listing(self):
        return {str(path.relative_to(self.tree)): path.read_bytes()
                for path in sorted(self.tree.rglob('*')) if path.is_file()}

    def test_apply_then_undo(self):
        names = {name: getattr(s1, name) for name in s1.orangefox()}
        code, text = self.go('apply')
        self.assertEqual(code, 0, text)
        self.assertIn('OrangeFox tree.', text)
        self.assertIn('Stage 1 is applied.', self.go('state')[1])
        board = (self.device / 'BoardConfig.mk').read_text()
        self.assertTrue(board.startswith(s1.BOARD))
        self.assertTrue(board.endswith('OF_DONT_PATCH_ON_FRESH_INSTALLATION := 1\n'))
        self.assertEqual(board.count('FOX_'), 6)
        self.assertEqual((self.device / 'device.mk').read_text(), s1.DEVICE_MK)
        self.assertEqual((self.minui / s1.FOX_RES).read_bytes(),
                         self.port[s1.FOX_RES] + s1.FOX_RES_ADD.encode())
        self.assertEqual((self.minui / 'truetype.cpp').read_bytes(), self.port['truetype.cpp'])
        for name in s1.FOX_SIZE_FILES:
            text = (self.tree / name).read_text()
            self.assertNotIn(s1.FOX_SIZE_OLD, text)
            self.assertEqual(text.count('sizeof(*surface);'), 1)
        for name, pairs in s1.FOX_RAND.items():
            text = (self.tree / name).read_text()
            for old, new in pairs:
                self.assertNotIn(old, text)
                self.assertEqual(text.count(new), 1)
        text = (self.tree / s1.TEAMWIN).read_text()
        self.assertNotIn(s1.FOX_ENTRY_OLD, text)
        self.assertIn(s1.TEAMWIN_MARK.decode(), text)
        self.assertIn('"ro.virtual_ab.enabled"', text)
        self.assertIn('"ro.boot.dynamic_partitions"', text)
        self.assertEqual(text.count('PartitionManager.Unmap_Super_Devices();'), 1)
        self.assertEqual(text.count('{'), text.count('}'))
        self.assertEqual(text.count('#include <fs_mgr_dm_linear.h>'), 1)
        self.assertEqual((self.tree / s1.SPLASH).read_bytes(), self.splash)   # OrangeFox's page stays
        # Its own work folder; nothing of TeamWin's is made or touched.
        self.assertTrue((self.work / 'saved.json').is_file())
        self.assertFalse((Path(self.temp.name) / s1.WORK).exists())
        # The names of the module are TeamWin's again after every command.
        for name, value in names.items():
            self.assertIs(getattr(s1, name), value, name)
        self.assertIn('Already applied', self.go('apply')[1])
        code, text = self.go('undo')
        self.assertEqual(code, 0, text)
        self.assertEqual(self.listing(), self.before)

    def test_an_unknown_board_file_stops_apply(self):
        (self.device / 'BoardConfig.mk').write_text('# somebody else\n')
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertIn('Nothing was changed', text)
        self.assertNotIn(s1.FOX_SIZE_NEW, (self.tree / s1.FOX_SIZE_FILES[0]).read_text())

    def test_a_changed_interface_file_stops_apply(self):
        name = s1.FOX_SIZE_FILES[1]
        (self.tree / name).write_bytes(self.sizes[name].replace(s1.FOX_SIZE_OLD.encode(), b'done();'))
        code, text = self.go('apply')
        self.assertEqual(code, 2)
        self.assertIn('Nothing was changed', text)
        self.assertEqual((self.device / 'BoardConfig.mk').read_bytes(), self.old['BoardConfig.mk'])
        self.assertEqual((self.tree / s1.TEAMWIN).read_bytes(), self.entry)

    def test_build_folder(self):
        self.assertIn(f'Build folder {s1.FOX_OUT},', self.go('state')[1])
        (self.tree / 'out' / s1.PRODUCT).mkdir(parents=True)
        (self.tree / 'out-empty').mkdir()
        self.assertIn('Build folder out,', self.go('state')[1])
        (self.tree / 'out-second' / s1.PRODUCT).mkdir(parents=True)
        code, text = self.go('state')
        self.assertEqual(code, 2)
        self.assertIn('more than one build folder', text)
        self.assertIn('Build folder out-second,', self.go('state', '--out', 'out-second')[1])
        (self.tree / s1.FOX_OUT / s1.PRODUCT).mkdir(parents=True)
        self.assertIn(f'Build folder {s1.FOX_OUT},', self.go('state')[1])
        self.assertEqual(self.go('state', '--out', '../elsewhere')[0], 2)
        self.assertEqual(s1.OUT, 'out-pdx256-twrp')

    def test_an_image_is_checked_by_this_tree_s_rules(self):
        entries = good_entries()
        entries['twres/splash.xml'] = (0o100644, b'<recovery/>')     # OrangeFox's own page
        path = Path(self.temp.name) / 'recovery.img'
        path.write_bytes(image(entries))
        code, text = self.go('check', str(path))
        self.assertEqual(code, 0, text)
        self.assertNotIn('splash page', text)
        code, text = run('check', str(path), '--tree', str(Path(self.temp.name) / 'elsewhere'))
        self.assertEqual(code, 1)
        self.assertIn('FAIL splash page names the port', text)

    def test_settings_for_the_packaging_script(self):
        text = s1.settings_text('/t/a tree', 'out-x', dict(s1.FOX_SETTINGS))
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith('#'))
        self.assertIn("export OUT='/t/a tree/out-x/target/product/pdx256'", lines)
        self.assertIn('export TARGET_PRODUCT=twrp_pdx256', lines)
        self.assertIn('export FOX_DISABLE_UPDATEZIP=1', lines)
        self.assertEqual(len(lines), 1 + 3 + len(s1.FOX_SETTINGS))
        script = self.tree / 'read.sh'
        (self.tree / 'env.sh').write_text(text)
        script.write_text('. "$1"; printf "%s|%s|%s" "$OUT" "$FOX_AB_DEVICE" "$FOX_BUILD_TYPE"\n')
        done = subprocess.run(['bash', str(script), str(self.tree / 'env.sh')],
                              capture_output=True, text=True, env={'PATH': '/usr/bin:/bin'})
        self.assertEqual(done.stdout, '/t/a tree/out-x/target/product/pdx256|1|Unofficial')
        self.assertEqual(s1.orangefox()['ENV_FILE'], '/tmp/pdx256/fox_env.sh')
        self.assertIsNone(s1.ENV_FILE)

    def test_the_names_for_this_tree(self):
        fox = s1.orangefox()
        self.assertEqual(fox['ENV_EXTRA']['FOX_BUILD_DEVICE'], 'pdx256')
        self.assertEqual(len(fox['ENV_EXTRA']), 9)
        self.assertEqual(sorted(fox['PATCHES']),
                         sorted((s1.FASTBOOT, s1.TEAMWIN) + s1.FOX_SIZE_FILES + tuple(s1.FOX_RAND)))
        for pairs in s1.FOX_RAND.values():
            for old, new in pairs:
                self.assertNotIn(old, new)
        self.assertNotIn(s1.FOX_ENTRY_OLD, s1.FOX_ENTRY_NEW)
        self.assertNotIn(s1.FOX_SIZE_OLD, s1.FOX_SIZE_NEW)
        self.assertEqual(s1.FOX_ENTRY_NEW.count('{'), s1.FOX_ENTRY_NEW.count('}'))
        self.assertEqual(fox['RESULT'], 'fox-s1-recovery.img')
        self.assertIs(s1.is_orangefox(self.tree), True)
        self.assertIs(s1.is_orangefox(Path(self.temp.name)), False)

if __name__ == '__main__':
    unittest.main()
