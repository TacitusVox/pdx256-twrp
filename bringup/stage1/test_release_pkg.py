#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests for release_pkg.py on stand-in folders. No phone, no real images."""
import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_pkg as rel
try:
    import b_fastboot_pkg as pkg       # only needed for the LineageOS tests
except (ImportError, SystemExit):
    pkg = None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def recovery_image(size=12288, version=4, kernel=0, footer=b'AVBf'):
    head = bytearray(4096)
    head[:8] = b'ANDROID!'
    struct.pack_into('<II', head, 8, kernel, 1234)
    struct.pack_into('<I', head, 40, version)
    return bytes(head) + b'r' * (size - 4096 - 64) + footer.ljust(64, b'\0')


def record(image, name='twrp', build='2', of=None):
    """The two files recovery_stage1.py writes beside an image it built."""
    Path(str(image) + '.sources.txt').write_text(
        f'# comment\n# recovery {name}, build {build}\n# image {of or sha(image.read_bytes())}\n'
        'bootable/recovery https://example.org/recovery 0123456789abcdef\n')
    Path(str(image) + '.changes.patch').write_text('--- a/x\n+++ b/x\n')


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.out = self.root / 'release'
        saved, rel.RECOVERY_BYTES = rel.RECOVERY_BYTES, 12288
        self.addCleanup(setattr, rel, 'RECOVERY_BYTES', saved)
        self.images = {'boot': b'b' * 8192, 'system': b's' * 12288,
                       'system_ext': b'e' * 8192, 'vendor': b'v' * 16384, 'vbmeta_system': b'm' * 4096,
                       'vbmeta': b't' * 4096}
        self.logical = ('system', 'system_ext', 'vendor')
        self.order = ['boot', 'system', 'system_ext', 'vendor', 'vbmeta_system', 'vbmeta']
        self.recovery = self.root / 'twrp.img'
        self.recovery.write_bytes(recovery_image())
        record(self.recovery)
        if pkg is None:
            self.base = self.over = None
            return
        self.base = self.folder('pdx256-gapps-b-00000001', self.images, self.order)
        self.new = {'system_ext': b'E' * 12288, 'vbmeta_system': b'M' * 4096}
        self.over = self.folder('pdx256-signed-b-00000002', self.new, ['system_ext', 'vbmeta_system'])
        (self.over / 'manifest.json').write_text(json.dumps(dict(base=dict(
            folder=self.base.name, images={n: sha(d) for n, d in self.images.items()}))))

    def tearDown(self):
        self.temp.cleanup()

    def folder(self, name, images, order):
        folder = self.root / name
        folder.mkdir()
        for n in order:
            (folder / (n + '_b.img')).write_bytes(images[n])
        (folder / 'SHA256SUMS').write_text(''.join('%s  %s_b.img\n' % (sha(images[n]), n) for n in order))
        parts = [(n, len(images[n]), n in self.logical) for n in order]
        (folder / 'flash-b.sh').write_text(pkg.script(parts, 0x480000000))
        return folder

    def go(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = rel.main(list(argv))
        return code, buf.getvalue()

    def pack(self, tried=','.join(rel.TRIED)):
        return self.go('recovery', str(self.recovery), '--out', str(self.out), *(() if tried is None else ('--tried', tried)))

    def zips(self):
        return sorted(self.out.iterdir()) if self.out.exists() else []

    def unpack(self):
        where = self.root / 'unpacked'
        for z in sorted(self.out.glob('*.zip')):
            with zipfile.ZipFile(z) as f:
                f.extractall(where)
        tops = list(where.iterdir())
        self.assertEqual(len(tops), 1)
        return tops[0]

    def test_recovery_zip(self):
        code, text = self.pack()
        self.assertEqual(code, 0, text)
        top = self.unpack()
        self.assertTrue(top.name.startswith('pdx256-twrp-experimental-'))
        self.assertEqual((top / 'recovery.img').read_bytes(), self.recovery.read_bytes())
        self.assertEqual(subprocess.run(['sha256sum', '--status', '-c', 'SHA256SUMS'], cwd=top).returncode, 0)
        self.assertEqual(subprocess.run(['bash', '-n', str(top / 'flash-recovery.sh')]).returncode, 0)
        self.assertIn(b'\r\n', (top / 'flash-recovery.bat').read_bytes())
        # The sources of exactly this image and the licences are beside it.
        self.assertIn(sha(self.recovery.read_bytes()), (top / 'SOURCES.txt').read_text())
        self.assertEqual((top / 'changes.patch').read_bytes(), Path(str(self.recovery) + '.changes.patch').read_bytes())
        for name, words in (('COPYING-GPL-2', 'Version 2, June 1991'), ('COPYING-GPL-3', 'Version 3, 29 June 2007'),
                            ('LICENSE-Apache-2.0', 'Version 2.0, January 2004')):
            self.assertIn(words, (top / name).read_text()[:400])

    def test_the_licences_are_found_in_both_repositories(self):
        texts = rel.licences()
        self.assertEqual(sorted(texts), ['COPYING-GPL-2', 'COPYING-GPL-3', 'LICENSE-Apache-2.0'])
        self.addCleanup(setattr, rel, 'HERE', rel.HERE)
        public = self.root / 'public'
        rel.HERE = public / 'bringup/stage1'
        rel.HERE.mkdir(parents=True)
        for second in ('COPYING', 'COPYING-GPL-2'):      # its name changed there
            for name, (text, _) in texts.items():
                (public / name.replace('COPYING-GPL-2', second)).write_text(text)
            self.assertEqual(rel.licences(), texts)
            (public / second).unlink()
        code, text = self.pack()
        self.assertEqual(code, 2)
        self.assertIn('the licence texts are missing', text)
        self.assertEqual(self.zips(), [])

    def test_the_readme(self):
        for name, own in (('twrp', ('TeamWin Recovery Project', 'from the menu, only with a test zip that writes nothing')),
                          ('orangefox', ('fox_vendor_prebuilts_repos.txt', 'zip from the menu, Format Data: not tested'))):
            record(self.recovery, name=name, build=rel.BUILD)
            code, text = self.pack()
            self.assertEqual(code, 0, text)
            top = next(p for p in self.zips() if f'-{name}-' in p.name)
            with zipfile.ZipFile(top) as z:
                readme = z.read(top.stem + '/README.txt').decode()
                files = {n.split('/')[1] for n in z.namelist()}
            self.assertIn(f'Build {rel.BUILD}, packed', readme)
            self.assertIn(sha(self.recovery.read_bytes()), readme)
            self.assertNotRegex(readme, '@[A-Z]+@')
            self.assertLessEqual(max(len(line) for line in readme.splitlines() if ' sha256 ' not in line), 80)
            for file in ('SOURCES.txt', 'changes.patch', 'COPYING-GPL-2', 'COPYING-GPL-3', 'LICENSE-Apache-2.0',
                         'flash-recovery.sh', 'flash-recovery.bat', 'recovery.img'):
                self.assertIn(file, readme)
                self.assertIn(file, files)
            # What a stranger must know before he writes anything, and what is not known.
            for must in (*own, 'Unlocking erases the phone', 'Never lock', "never with Sony's kernel", 'Write one slot only',
                         'sony-recovery_a.img', 'with the keys, not with a command', 'BOTH slots. Before it, remove the Google account and the screen lock',
                         'serial number',
                         'Never flash vbmeta with --disable-verity', 'If System and Vendor are not in the list',
                         'full access over USB', 'leave "Flash to both slots" unticked',
                         'back to the recovery at every start', 'restore it only while the same slot runs',
                         'not tried on a phone when this was written', 'Tested on one phone with this build',
                         'Tested with build 1 of 23 December 2026, and not again'):
                self.assertIn(must, ' '.join(readme.split()))
            # It names one slot, and no way to write both.
            self.assertNotRegex(readme, r'(?m)flash-recovery\S* both')

    def readme(self):
        path, = self.zips()
        with zipfile.ZipFile(path) as z:
            text = z.read(path.stem + '/README.txt').decode()
        path.unlink()
        return text

    def test_the_answers_stand_in_the_readme(self):
        for name in rel.RECOVERIES:
            record(self.recovery, name=name)
            for no in (None, *rel.TRIED):
                asked = []
                def answer(question):
                    asked.append(question)
                    word = list(rel.TRIED)[[q in question for q, _, _ in rel.TRIED.values()].index(True)]
                    if len(asked) == 1:
                        return ''                       # no answer is no yes: it asks again
                    return 'N' if word == no else ' Yes '
                with mock.patch('builtins.input', answer):
                    code, text = self.pack(None)
                self.assertEqual(len(asked), len(rel.TRIED) + 1)
                if no == 'starts':
                    self.assertEqual(code, 2)
                    self.assertIn('not for others', text)
                    self.assertEqual(self.zips(), [])
                    continue
                self.assertEqual(code, 0, text)
                self.assertIn('tried: ' + ', '.join(word for word in rel.TRIED if word != no) + '\n', text)
                self.assertIn('recovery.img ' + sha(self.recovery.read_bytes()), text)
                body = self.readme()
                self.assertNotRegex(body, '@[A-Z]+@')
                self.assertLessEqual(max(len(line) for line in body.splitlines() if ' sha256 ' not in line), 80)
                seen = body[body.index('Tested on one phone with this build'):body.index('Tested with build 1')]
                new = body[body.index('New in this build, and not tried'):body.index('Not working or not tested')]
                rest = body[body.index('Not working or not tested'):body.index('The phone gets warm')]
                for word, (_, good, bad) in rel.TRIED.items():
                    self.assertEqual(good in seen, word != no, (name, no, word))
                    if word in ('slot', 'settings'):
                        self.assertEqual(bad in new, word == no)
                    elif word != 'starts':
                        self.assertEqual('not tried with this build: ' + bad in rest, word == no)
        with mock.patch('builtins.input', side_effect=EOFError):
            self.assertEqual(self.pack(None)[0], 130)
        self.assertEqual(self.pack('starts,other')[0], 2)
        self.assertEqual(self.zips(), [])

    def test_the_lists_speak_about_the_build_that_is_packed(self):
        record(self.recovery, build='7')
        code, text = self.pack()
        self.assertEqual(code, 2)
        self.assertIn('this image is build 7', text)
        self.assertEqual(self.zips(), [])
        self.assertEqual(rel.BUILD, __import__('recovery_stage1').BUILD)

    def test_the_sources_have_to_belong_to_the_image(self):
        listing, changes = (Path(str(self.recovery) + end) for end in ('.sources.txt', '.changes.patch'))
        good = listing.read_text(), changes.read_text()
        cases = (
            (listing, None, 'twrp.img.sources.txt is missing'), (changes, None, 'twrp.img.changes.patch is missing'),
            (listing, good[0].replace(sha(self.recovery.read_bytes()), 'f' * 64), 'belongs to another image'),
            (listing, good[0].replace('recovery twrp,', 'recovery other,'), 'does not say which recovery'),
            (changes, good[1] + f'+path = {Path.home()}/tree\n', 'names your home folder'))
        for path, body, words in cases:
            listing.write_text(good[0])
            changes.write_text(good[1])
            path.unlink() if body is None else path.write_text(body)
            code, text = self.pack()
            self.assertEqual(code, 2, words)
            self.assertIn(words, text)
            self.assertEqual(self.zips(), [])
        # "$(OUT)/root/..." is no home folder, and old sources are not all UTF-8.
        patch = good[1].encode() + f'+    x:$(OUT){Path.home()}/system/bin/x\n'.encode() + b'+ caf\xe9\n'
        changes.write_bytes(patch)
        self.assertEqual(self.pack()[0], 0)
        with zipfile.ZipFile(self.zips()[0]) as z:
            self.assertEqual(z.read(self.zips()[0].stem + '/changes.patch'), patch)

    def test_the_record_that_the_build_writes_is_understood(self):
        stage1 = __import__('recovery_stage1')
        with tempfile.TemporaryDirectory() as temp:
            tree = Path(temp) / 'twrp-14.1'
            (tree / stage1.DEVICE).mkdir(parents=True)
            (tree / stage1.DEVICE / 'new.mk').write_text('x := 1\n')
            with redirect_stdout(io.StringIO()):
                stage1.write_sources(stage1.Place(tree), 'twrp.img', self.recovery)
            work = tree.parent / stage1.WORK
            for end in ('.sources.txt', '.changes.patch'):
                Path(str(self.recovery) + end).write_bytes((work / ('twrp.img' + end)).read_bytes())
        name, build, listing, changes = rel.read_sources(self.recovery, sha(self.recovery.read_bytes()))
        self.assertEqual((name, build), ('twrp', stage1.BUILD))
        self.assertIn('new.mk', changes)
        self.assertIn(name, rel.RECOVERIES)

    def test_recovery_script_writes_one_slot(self):
        self.pack()
        top = self.unpack()
        fake = self.root / 'fastboot'
        seen = self.root / 'seen'
        seen.write_text('0123456789\t fastboot\n')
        # The Windows client ends its lines with CR LF.
        fake.write_text('#!/bin/sh\nif [ "$1" = getvar ]; then printf "current-slot: b\\r\\n" >&2; exit 0; fi\n'
                        '[ "$1" != devices ] || exec cat "%s"\necho "$@" >> "%s"\n' % (seen, self.root / 'calls'))
        fake.chmod(0o755)
        env = dict(os.environ, FASTBOOT=str(fake))
        def go(*argv, **more):
            return subprocess.run([shutil.which('bash'), str(top / 'flash-recovery.sh'), *argv], env=dict(env, **more),
                                  capture_output=True, text=True, timeout=20)
        for arg, want in (((), 'flash recovery_b recovery.img'), (('b',), 'flash recovery_b recovery.img'),
                          (('a',), 'flash recovery_a recovery.img')):
            (self.root / 'calls').write_text('')
            run = go(*arg)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertEqual((self.root / 'calls').read_text().splitlines(), [want])
            self.assertIn('First start: cable out', run.stdout)
            self.assertEqual('the phone runs slot b' in run.stdout, arg == ('a',), run.stdout)
        (self.root / 'calls').write_text('')
        # Both slots at once would take Sony's recovery away. It is not offered any more.
        run = go('both')
        self.assertEqual(run.returncode, 1)
        for text, word in (('', 'sees no phone'), ('? no permissions; see [x]\t fastboot\n', 'may not open'),
                           ('1\t fastboot\n2\t fastboot\n', 'more than one phone')):
            seen.write_text(text)
            run = go('b')
            self.assertEqual(run.returncode, 1)
            self.assertIn(word, run.stdout)
        run = go('b', FASTBOOT='/no/fastboot')
        self.assertIn('there is no program', run.stdout)
        self.assertEqual((self.root / 'calls').read_text(), '')
        seen.write_text('0123456789\t fastboot\n')
        # A computer without either program for the sums: said as it is, and nothing is written.
        bare = self.root / 'bare'
        bare.mkdir()
        for name in ('dirname', 'tr', 'sed', 'head', 'cat', 'sh'):
            (bare / name).symlink_to(shutil.which(name))
        run = go('b', PATH=str(bare))
        self.assertEqual(run.returncode, 1)
        self.assertIn('no program for SHA-256', run.stdout)
        (top / 'recovery.img').write_bytes(b'x')
        run = go('a')
        self.assertEqual(run.returncode, 1)
        self.assertIn('does not match SHA256SUMS', run.stdout)
        self.assertEqual((self.root / 'calls').read_text(), '')

    def test_recovery_script_and_a_phone_that_still_waits_for_the_rest_of_an_image(self):
        """It is listed and does not answer. After a pulled cable it answers once, with the old error."""
        self.pack()
        top = self.unpack()
        quick, left, calls = self.root / 'quick', self.root / 'left', self.root / 'calls'
        quick.mkdir()
        for name, text in (('sleep', 'exec /bin/sleep 0.02'), ('fastboot', """[ "$1" != devices ] || { printf '0123456789\\t fastboot\\n'; exit; }
[ "$1" = getvar ] || echo "$@" >> "%s"
n=$(cat "%s")
[ "$n" -gt 0 ] || exec /bin/sleep 300
echo $((n - 1)) > "%s"
echo "getvar:$2 FAILED (remote: 'Couldn't download data')" >&2
exit 1""" % (calls, left, left))):
            (quick / name).write_text('#!/bin/sh\n%s\n' % text)
            (quick / name).chmod(0o755)
        for answers in 0, 1:
            calls.write_text('')
            left.write_text(str(answers))
            run = subprocess.run([shutil.which('bash'), str(top / 'flash-recovery.sh'), 'b'], capture_output=True, text=True,
                                 env=dict(os.environ, PATH='%s:%s' % (quick, os.environ['PATH'])), timeout=20)
            self.assertEqual((run.returncode, calls.read_text()), (1, ''), run.stdout)
            self.assertIn('does not answer. That is so after a transfer that was cut off. Start the fastboot mode of the phone '
                          'again.', run.stdout)
            self.assertIn('Nothing was written.', run.stdout)

    def test_recovery_must_be_version_4_without_a_kernel_and_signed(self):
        for data in (recovery_image(version=2), recovery_image(kernel=4096), b'x' * 12288, recovery_image(footer=b''),
                     recovery_image(8192), recovery_image(16384)):
            self.recovery.write_bytes(data)
            record(self.recovery)
            code, text = self.pack()
            self.assertEqual(code, 2)
            self.assertIn('image', text)
            self.assertEqual(self.zips(), [])

    def test_an_interrupted_zip_does_not_get_the_name(self):
        real = zipfile.ZipFile.write
        self.addCleanup(setattr, zipfile.ZipFile, 'write', real)
        for error, want, words in ((OSError(28, 'No space left on device'), 2, 'No space left'),
                                   (KeyboardInterrupt(), 130, 'No zip was written')):
            def broken(z, path, name):
                raise error
            zipfile.ZipFile.write = broken
            code, text = self.pack()
            self.assertEqual(code, want)
            self.assertIn(words, text)
            self.assertEqual(self.zips(), [])

    @unittest.skipIf(pkg is None, 'b_fastboot_pkg.py is not beside this file')
    def test_a_set_with_another_one_laid_over_it(self):
        rows, script = rel.lineage_set(self.base, self.over)
        want = dict(self.images, **self.new)
        self.assertEqual([(n, path.read_bytes(), value) for n, path, value, _, _ in rows], [(n, want[n], sha(want[n])) for n in self.order])
        self.assertEqual(rel.read_parts(script)[1], [(n, len(want[n]), int(n in self.logical)) for n in self.order])
        rows, _ = rel.lineage_set(self.base, None)
        self.assertEqual([path.parent for _, path, _, _, _ in rows], [self.base] * len(self.order))

    @unittest.skipIf(pkg is None, 'b_fastboot_pkg.py is not beside this file')
    def test_sets_that_do_not_belong_together(self):
        def stops(text):
            with self.assertRaises(rel.Stop) as caught:
                rel.lineage_set(self.base, self.over)
            self.assertIn(text, str(caught.exception))
        (self.base / 'vendor_b.img').write_bytes(b'V' * 16384)
        stops('does not match')
        (self.base / 'vendor_b.img').write_bytes(self.images['vendor'])
        (self.over / 'manifest.json').write_text(json.dumps(dict(base=dict(folder='pdx256-gapps-b-other', images={}))))
        stops('was built from')
        (self.over / 'manifest.json').write_text(json.dumps(dict(format='another kind of set')))
        stops('is no folder of b_sign_app.py')


if __name__ == '__main__':
    unittest.main()
