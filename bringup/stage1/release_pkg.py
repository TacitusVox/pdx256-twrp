#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Pack a recovery that was tested on the phone into a zip file for other people. PC only.

It builds nothing, signs nothing, needs no passphrase and sends no phone command.
It only reads an image that already lies on the PC, checks it, and writes a zip
with a flash script for Linux, macOS and Windows, the licences and the sources.

    python3 -I release_pkg.py recovery ~/xperia-265/pdx256-recovery-s1/twrp-s1-recovery.img
    python3 -I release_pkg.py recovery ~/xperia-265/pdx256-fox-s1/fox-s1-recovery.img

IMAGE comes from "recovery_stage1.py build". That also writes the two files with
the sources, which have to lie beside it. The program asks what was tried with
the image on the phone and writes that into README.txt. The zip goes to
~/xperia-265/release (or --out). Publishing it is a separate decision.

The tools for the LineageOS zip use the functions for sets of images in here.
They are not in the public repository of the recoveries.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import struct
import sys
import zipfile
from pathlib import Path

EDITION = 4     # the tools for the LineageOS zip ask for it, so that a copy from an older bundle is noticed
HOME = Path.home()
ROOT = HOME / 'xperia-265'
RECOVERY_BYTES = 104857600
SAFE = re.compile(r'[a-z][a-z0-9_]*')
CHUNK = 1 << 20


class Stop(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Stop(text)


def say(text):
    print(text, flush=True)


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(CHUNK), b''):
            h.update(block)
    return h.hexdigest()


def plain_file(path, what):
    path = Path(path).expanduser()
    need(path.is_file() and not path.is_symlink(), '%s is not a plain file: %s' % (what, path))
    return path


def recovery_facts(path):
    """Size and header of a recovery image. It must be a version 4 image without a kernel."""
    path = plain_file(path, 'the recovery image')
    size = path.stat().st_size
    need(4096 < size <= RECOVERY_BYTES, 'the recovery image has %d bytes. The partition holds %d.' % (size, RECOVERY_BYTES))
    with open(path, 'rb') as f:
        head = f.read(4096)
        f.seek(-64, 2)
        tail = f.read()
    need(head[:8] == b'ANDROID!', 'this is not a boot image: %s' % path)
    kernel, ramdisk = struct.unpack_from('<II', head, 8)
    version = struct.unpack_from('<I', head, 40)[0]
    need(version == 4 and kernel == 0 and ramdisk > 0,
         'expected a version 4 image without a kernel, found version %d, kernel %d bytes' % (version, kernel))
    # The signed table of the slot names the recovery. Android's first program looks for the
    # signature at the end of that partition and gives up without one.
    need(size == RECOVERY_BYTES and tail[:4] == b'AVBf',
         'the recovery image has no signature at the end of its partition. Android would not start with it in place')
    return dict(bytes=size, ramdisk_bytes=ramdisk)


HERE = Path(__file__).resolve().parent
# Name in the zip, and what the same text is called in the repositories.
LICENCES = {'COPYING-GPL-2': ('COPYING-GPL-2', 'COPYING'), 'COPYING-GPL-3': ('COPYING-GPL-3',),
            'LICENSE-Apache-2.0': ('LICENSE-Apache-2.0',)}

# What was tried on the phone with the image that is packed. The program asks, and README.txt says it:
# word -> (question, line under "Tested" after a yes, line under "New" or "not tested" after a no).
SLOT = ('the button for the other slot: the phone refuses, and the recovery says so\n'
        '    and stays with the slot that runs. Before, it wrote into the other one')
SETTINGS = 'a zip may change the storage settings that the recovery takes from vendor.\n    Before, the phone restarted'
TRIED = {
    'starts': ('It starts, and the picture, touch and ADB work', 'starts; screen, touch and ADB work', None),
    'sideload': ('ADB sideload of the test zip ended with "Nothing on the phone was changed."',
                 'ADB sideload, with a small test zip that writes nothing', 'ADB sideload'),
    'fastboot': ('In its fastboot mode "fastboot getvar partition-size:super" printed 0x480000000',
                 'fastboot mode (Reboot > Fastboot): reads', 'fastboot mode'),
    'slot': ('Its button for slot A gave a red line, and the slot stayed B',
             SLOT, SLOT),
    'settings': ('The long "adb shell" line printed a 1 and then the same number twice', SETTINGS, SETTINGS)}

# What each recovery is called, what is known from an earlier build, and what is special about it.
BUILD = '2'     # the build that these lists speak about
RECOVERIES = {
    'twrp': ('TeamWin Recovery Project 3.7.1 (Android 14 tree)', '''\
@TRIED@Tested with build 1 of 23 December 2026, and not again
  - the screen switches off and on
  - the SD card (exFAT)
  - fastboot mode: reads, writes, logical partitions
  - installing LineageOS and MindTheGapps by ADB sideload
  - installing a zip from the menu, only with a test zip that writes nothing
  - Wipe > Format Data, and LineageOS started on the result
@NEW@  - "Install TWRP App" is gone. After Format Data the app kept Android from
    starting
Not working or not tested
  - the internal storage is encrypted and is NOT decrypted: no backup or
    restore of /data, no files from internal storage. Use the SD card or ADB
  - no battery level; the clock is wrong
  - no slot switching (Reboot > Slot, fastboot set_active)
  - no MTP, no USB storage
  - flashing an image from the menu, backup and restore: not tested
@OPEN@''', ''),
    'orangefox': ('OrangeFox Recovery R12.0 (fox_14.1 tree), unofficial', '''\
@TRIED@Tested with build 1 of 23 December 2026, and not again
  - the SD card (exFAT)
  - fastboot mode: reads, and it has written one recovery image
@NEW@  - "Flash current OrangeFox", "Install Recovery Ramdisk" and "Install Ramdisk"
    are gone. They wrote the recovery of the other slot as well
  - no battery level instead of -1 %; the Magisk page says that it is disabled
  - free fonts in the place of five that may not be passed on
Not working or not tested
  - the internal storage is encrypted and is NOT decrypted ("Storage is not
    encrypted" on its screen is wrong). Use the SD card or ADB
  - no battery level; the clock is wrong
  - screen off and on, installing a zip from the menu, Format Data: not tested
  - no slot switching
@OPEN@''', '''\
  Where OrangeFox's ready-made programs come from is written in its folder
  vendor/recovery, file Files/fox_vendor_prebuilts_repos.txt.
'''),
}
NEW = '''\
New in this build, and not tried on a phone when this was written
  - it waits for the storage when it starts. Before, System and Vendor could be
    missing for a whole session
  - the screen stays on while something is installed
  - Format Data always prepares the storage for file names in which big and
    small letters count the same. This phone's Android expects that
  - "Erase all data" in Android's settings leads to a format of the data.
    Before, nothing was erased and Android could stay unusable
  - packages with a payload.bin inside (A/B packages) are refused. Before, they
    were written over the other slot and then failed
  - Super is no target for images, and Metadata cannot be ticked for wiping. It
    holds the key of your data
'''

RECOVERY_README = '''@TITLE@
for the Sony Xperia 1 VII XQ-FS72 (pdx256)
EXPERIMENTAL. Build @BUILD@, packed @DATE@

This is a test build from one person with one phone. Read all of it before
you write anything.

Before you start
  - The bootloader has to be unlocked. Unlocking erases the phone. Never lock
    it again while this recovery or LineageOS is on the phone. A locked
    bootloader starts only what Sony has signed.
  - The image has no kernel. It runs on the boot images of the slot it is
    started from. It was only run on a slot that holds the LineageOS build of
    the same project with its own kernel (6.6.127), never with Sony's kernel.
    "fastboot boot recovery.img" cannot start it.
  - The phone has two slots, a and b, each with its own recovery. It starts
    the recovery of the slot it runs. Write one slot only. The other one may
    still hold Sony's recovery.
  - Have Sony's recovery for your firmware on the computer. It is your way
    back. If the other slot still holds it, you can copy it while this recovery
    runs. If that slot is a:
      adb pull /dev/block/bootdevice/by-name/recovery_a sony-recovery_a.img
  - Never flash vbmeta with --disable-verity or --disable-verification, whatever
    other guides say. This phone then shows "Your device is corrupt" and does
    not start that slot. Way back: flash the unchanged vbmeta of the slot again,
    then enter "fastboot set_active" with the letter of the same slot.
  - Never switch to the other slot, with "fastboot set_active" or in the
    recovery. It can be empty or old, and then the phone may not start at all.
  - Charge the phone first. This recovery shows no battery level, and it is not
    known whether the phone charges while it runs.

@TESTED@
The phone gets warm in recovery, so this build limits the processor to 1.5 GHz.

Install
  1. Phone off, cable out. Hold volume up and plug in the USB cable. The LED
     turns blue. This is the bootloader's fastboot mode.
  2. Find the slot the phone runs:   fastboot getvar current-slot
  3. Write the recovery of that slot. Example for slot b:
       Linux/macOS:   bash flash-recovery.sh b
       Windows:       flash-recovery.bat b
       By hand:       fastboot flash recovery_b recovery.img
  4. Make the first start with the keys, not with a command: cable out, phone
     off, hold volume down and press power.
  5. Look at the Mount page. If System and Vendor are not in the list, start the
     recovery again before you do anything else.

If the screen stays on the logo
  - After a start with the keys: hold power and volume up until the phone has
    vibrated three times, then press power alone. Android starts.
  - After "fastboot reboot recovery" or "adb reboot recovery" the phone goes
    back to the recovery at every start, until a recovery has run. Force it off
    as above, go to fastboot mode (step 1), write Sony's recovery back (below),
    enter "fastboot reboot recovery" and choose "Reboot system now" in Sony's
    menu.

While you use it
  - Format Data erases the storage of the Android in BOTH slots. Before it,
    remove the Google account and the screen lock in Android's settings. The
    theft protection has a partition of its own and can stay on otherwise.
  - Never hold keys down while something is written. If the screen is dark,
    press the power key once, briefly.
  - Backup: choose the SD card and untick Data. A backup holds the images of
    the running slot. Write the slot into its name, and restore it only while
    the same slot runs. A backup of Super holds the systems of both slots and
    fits only the start images of the same day.
  - Install Image: leave "Flash to both slots" unticked. The other slot may hold
    your way back.
  - Before you post a log, delete the lines with ro.serialno and
    ro.boot.serialno. They hold your phone's serial number.
  - Whoever holds the phone can start this recovery and has full access over
    USB. The internal storage stays encrypted.

Go back
  fastboot flash recovery_b <Sony's recovery for your firmware>
  Use the letter of the slot you wrote.

Files
  recovery.img   @BYTES@ bytes   sha256 @SHA@

Sources and licences
  SOURCES.txt names every project this image was built from, with its address
  and exact revision. changes.patch holds every change to them and the folder
  for this phone; it applies in the top folder of the source tree.
@MORE@  How to build it: https://github.com/TacitusVox/pdx256-twrp
  The recovery is under the GPL, version 3 or later. It contains programs under
  the GPL version 2, the GPL version 3, the Apache licence and others. These
  three texts are here: COPYING-GPL-2, COPYING-GPL-3, LICENSE-Apache-2.0. The
  two flash scripts are under the Apache licence.
'''

RECOVERY_SH = r'''#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Writes recovery.img to the recovery partition of one slot.
# Phone in the bootloader's fastboot mode (blue LED) or in a recovery's fastboot mode.
set -u
cd "$(dirname "$0")" || exit 1
FB=${FASTBOOT:-fastboot}
again="Start the fastboot mode of the phone again. Blue LED: phone off, hold volume up, plug in the cable. TWRP and OrangeFox: Enable ADB, then Enable Fastboot. Then run this again."
stop() { echo "STOP | $1"; exit 1; }
seen() {
 command -v "$FB" > /dev/null || stop "there is no program '$FB' here. Install Android's platform tools, or name yours: FASTBOOT=/path/to/fastboot bash flash-recovery.sh"
 list=$("$FB" devices 2> /dev/null | tr -d '\r')
 case "$list" in
 '') stop "fastboot sees no phone. Look at the cable, and on Windows at the driver. Phone off, hold volume up, plug in the cable: the LED turns blue." ;;
 *permission*) stop "fastboot may not open the phone. On Linux the udev rules for Android phones are missing." ;;
 *$'\n'*) stop "more than one phone is connected. Leave only the one that is meant." ;;
 esac
}
# After a transfer that was cut off, the phone does not answer. If the cable was pulled as well, it answers once more with
# the old error and then never again: hence two questions. The same as in flash-b.sh.
answers() {
 for n in 1 2; do
  "$FB" getvar current-slot > /dev/null 2>&1 & ask=$!
  for ((t = 0; t < 40; t++)); do kill -0 $ask 2> /dev/null || continue 2; sleep 0.2; done
  kill $ask
  wait $ask 2> /dev/null
  return 1
 done
}
if command -v sha256sum > /dev/null; then sums() { sha256sum "$@"; }
elif command -v shasum > /dev/null; then sums() { shasum -a 256 "$@"; }
else stop "this computer has no program for SHA-256 sums. Nothing was written."; fi
sums -c SHA256SUMS > /dev/null 2>&1 || stop "recovery.img does not match SHA256SUMS. Unpack the zip again."
seen
answers || stop "the phone is connected and does not answer. That is so after a transfer that was cut off. $again Nothing was written."
now=$("$FB" getvar current-slot 2>&1 | tr -d '\r' | sed -n 's/^\((bootloader) \)\{0,1\}current-slot: *_\{0,1\}//p' | head -n 1)
slot=${1:-$now}
case "$slot" in
 a|b) ;;
 '') stop "could not read the current slot. Name one: a or b." ;;
 *) stop "use: bash flash-recovery.sh [a|b]" ;;
esac
[ -z "$now" ] || [ "$now" = "$slot" ] ||
 echo "NOTE     | the phone runs slot $now and starts the recovery of that slot, not this one."
echo "writing  | recovery_$slot"
"$FB" flash "recovery_$slot" recovery.img || stop "writing recovery_$slot failed."
echo "DONE     | First start: cable out, phone off, hold volume down and press power."
'''

RECOVERY_BAT = '''@echo off
rem SPDX-License-Identifier: Apache-2.0
rem Writes recovery.img to the recovery partition of one slot: flash-recovery.bat a  or  b
rem Compare the file with SHA256SUMS first:  certutil -hashfile recovery.img SHA256
if "%1"=="" (
  echo use: flash-recovery.bat a   or   flash-recovery.bat b
  exit /b 2
)
if not "%1"=="a" if not "%1"=="b" (
  echo use: flash-recovery.bat a   or   flash-recovery.bat b
  exit /b 2
)
fastboot flash recovery_%1 "%~dp0recovery.img"
if not "%errorlevel%"=="0" (
  echo STOP: writing recovery_%1 failed.
  exit /b 1
)
echo DONE. First start: cable out, phone off, hold volume down and press power.
'''


def read_sums(folder):
    text = plain_file(folder / 'SHA256SUMS', 'the list of images').read_text()
    out = {}
    for line in text.splitlines():
        m = re.fullmatch(r'([0-9a-f]{64})  ([a-z][a-z0-9_]*_b\.img)', line)
        need(m, 'unexpected line in %s/SHA256SUMS' % folder.name)
        out[m.group(2)] = m.group(1)
    need(out, '%s/SHA256SUMS names no image' % folder.name)
    return out


def read_parts(script_text):
    """The rows name:bytes:logical of a flash-b.sh, in writing order."""
    found = re.findall(r'^PARTS="([a-z0-9_: ]+)"$', script_text, re.M)
    need(len(found) == 1, 'flash-b.sh of the base folder has no single PARTS line')
    rows = []
    for row in found[0].split():
        m = re.fullmatch(r'([a-z][a-z0-9_]*):([0-9]+):([01])', row)
        need(m, 'unexpected row in flash-b.sh: %s' % row)
        rows.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return found[0], rows


def lineage_set(base, over):
    """A set of images with another one laid over it, as b_finish.py starts from them. Rows of
    (name, path, sha256, bytes, logical) in writing order, and the text of the flash script."""
    base = Path(base)
    sums = read_sums(base)
    script_text = plain_file(base / 'flash-b.sh', 'the flash script').read_text()
    old_line, rows = read_parts(script_text)
    need(sorted(n + '_b.img' for n, _, _ in rows) == sorted(sums),
         'flash-b.sh and SHA256SUMS of %s name different images' % base.name)
    files = {n: (plain_file(base / (n + '_b.img'), n + '_b'), sums[n + '_b.img']) for n, _, _ in rows}
    if over is not None:
        over = Path(over)
        osums = read_sums(over)
        report = json.loads(plain_file(over / 'manifest.json', 'the record of the second folder').read_text())
        started = report.get('base', {})
        need(started.get('folder'), '%s is no folder of b_sign_app.py' % over.name)
        need(started.get('folder') == base.name,
             '%s was built from %s, not from %s' % (over.name, started.get('folder'), base.name))
        for name, value in started.get('images', {}).items():
            need(sums.get(name + '_b.img') == value or sums.get(name) == value,
                 '%s was built from another %s than the one in %s' % (over.name, name, base.name))
        for file_name, value in osums.items():
            name = file_name[:-len('_b.img')]
            need(name in files, '%s holds %s, which the base folder does not have' % (over.name, file_name))
            files[name] = (plain_file(over / file_name, file_name), value)
    out, new_rows = [], []
    for name, _, logical in rows:
        path, want = files[name]
        got = digest(path)
        need(got == want, '%s does not match its list. Nothing was written.' % path)
        size = path.stat().st_size
        need(size > 0 and size % 4096 == 0, '%s has a size that is no multiple of 4096' % path)
        out.append((name, path, got, size, logical))
        new_rows.append('%s:%d:%d' % (name, size, logical))
    return out, script_text.replace('PARTS="%s"' % old_line, 'PARTS="%s"' % ' '.join(new_rows))


def write_zip(target, top, texts, files):
    """texts: name -> (text, mode). files: (name in zip, path). The zip gets its name when it is whole."""
    need(not target.exists(), '%s exists already. Move it away first.' % target)
    part = target.with_name('.' + target.name + '.part')
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for name, (text, mode) in texts.items():
                info = zipfile.ZipInfo('%s/%s' % (top, name), date_time=datetime.datetime.now().timetuple()[:6])
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o100000 | mode) << 16
                z.writestr(info, text)
            for name, path in files:
                say('     packing %s' % name)
                z.write(path, '%s/%s' % (top, name))
        with zipfile.ZipFile(part) as z:
            need(z.testzip() is None and z.namelist() == ['%s/%s' % (top, n) for n in [*texts, *(n for n, _ in files)]],
                 'the zip does not read back as packed')
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target


def today():
    return datetime.date.today().strftime('%Y%m%d')


BYTES = 'utf-8', 'surrogateescape'       # a patch of old sources is not all UTF-8


def read_sources(image, sha):
    """What the build wrote down beside its image: which recovery, which build, the sources and the changes."""
    listing, changes = (Path(str(image) + end) for end in ('.sources.txt', '.changes.patch'))
    for path in (listing, changes):
        need(path.is_file(), '%s is missing. "recovery_stage1.py build" writes it beside the image.\n'
             '     | Others may only get this recovery together with its sources. Build it once more.' % path.name)
    text, patch = (path.read_text(*BYTES) for path in (listing, changes))
    need('\n# image %s\n' % sha in text, '%s belongs to another image. Build once more with recovery_stage1.py.' % listing.name)
    found = re.search(r'^# recovery ([a-z]+), build ([0-9]+)$', text, re.M)
    need(found and found.group(1) in RECOVERIES, '%s does not say which recovery this is.' % listing.name)
    for name, body in ((listing.name, text), (changes.name, patch)):    # "$(OUT)/root/..." is no home folder
        need(not re.search(r'(?<![\w)])%s(?![\w-])' % re.escape(str(HOME)), body),
             '%s names your home folder. Take that out before others get it.' % name)
    return found.group(1), found.group(2), text, patch


def licences():
    """The licence texts: beside this program, from its repository, or from the top of the public one."""
    for folder in (HERE, HERE.parent / 'port/recovery/r550b', HERE.parents[1]):
        found = {name: next((folder / other for other in others if (folder / other).is_file()), None)
                 for name, others in LICENCES.items()}
        if all(found.values()):
            return {name: (path.read_text(), 0o644) for name, path in found.items()}
    raise Stop('the licence texts are missing: %s.\n     | Run this program from a complete copy of the repository.'
               % ', '.join(LICENCES))


def ask(name):
    """What was tried with this image on the phone. Only a clear yes counts."""
    say('What did you do on the phone with this %s? Answer y or n.' % name)
    done = []
    for word, (question, _, _) in TRIED.items():
        answer = ''
        while answer not in ('y', 'yes', 'n', 'no'):
            answer = input('  %s? [y/n] ' % question).strip().lower()
        if answer[0] == 'y':
            done.append(word)
    return done


def tested_text(text, tried):
    """The lists of README.txt with the answers in them."""
    need(set(tried) <= set(TRIED), 'only these can be named: %s' % ', '.join(TRIED))
    need('starts' in tried, 'an image that was not seen starting on a phone is not for others. No zip was written.')
    row = '  - %s\n'
    yes = 'Tested on one phone with this build\n' + ''.join(row % TRIED[word][1] for word in TRIED if word in tried)
    new = NEW + ''.join(row % TRIED[word][2] for word in ('slot', 'settings') if word not in tried)
    late = [TRIED[word][2] for word in ('sideload', 'fastboot') if word not in tried]
    left = row % ('not tried with this build: ' + ', '.join(late)) if late else ''
    return text.replace('@TRIED@', yes).replace('@NEW@', new).replace('@OPEN@', left)


def pack_recovery(image, out, date=None, tried=None):
    date = date or today()
    facts = recovery_facts(image)
    image = plain_file(image, 'the recovery image')
    sha = digest(image)
    name, build, listing, changes = read_sources(image, sha)
    need(build == BUILD, 'this image is build %s, and what README.txt says was tried with build %s.\n'
         '     | Bring the lists under RECOVERIES in this program up to date first.' % (build, BUILD))
    title, tested, more = RECOVERIES[name]
    tried = ask({'twrp': 'TWRP', 'orangefox': 'OrangeFox'}[name]) if tried is None else tried
    top = 'pdx256-%s-experimental-%s' % (name, date)
    readme = RECOVERY_README.replace('@TESTED@', tested_text(tested, tried))
    for key, value in dict(TITLE=title, BUILD=build, DATE=date, MORE=more, BYTES=str(facts['bytes']), SHA=sha).items():
        readme = readme.replace('@%s@' % key, value)
    out = Path(out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    target = write_zip(out / (top + '.zip'), top, {
        'README.txt': (readme, 0o644), 'SHA256SUMS': ('%s  recovery.img\n' % sha, 0o644),
        'flash-recovery.sh': (RECOVERY_SH, 0o755), 'flash-recovery.bat': (RECOVERY_BAT.replace('\n', '\r\n'), 0o644),
        'SOURCES.txt': (listing.encode(*BYTES), 0o644), 'changes.patch': (changes.encode(*BYTES), 0o644), **licences(),
    }, [('recovery.img', image)])
    say('PACKED | %s' % target)
    say('       | sha256 %s' % digest(target))
    say('       | recovery.img %s' % sha)
    say('       | build %s, tried: %s' % (build, ', '.join(word for word in TRIED if word in tried)))
    return target


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='command', required=True)
    r = sub.add_parser('recovery')
    r.add_argument('image')
    r.add_argument('--out', default=str(ROOT / 'release'))
    r.add_argument('--tried', help='what was tried on the phone, without the questions: ' + ','.join(TRIED))
    args = ap.parse_args(argv)
    try:
        pack_recovery(args.image, args.out, tried=None if args.tried is None else args.tried.split(','))
        return 0
    except (KeyboardInterrupt, EOFError):
        say('\nSTOP | stopped by you. No zip was written.')
        return 130
    except (Stop, OSError, ValueError) as stop:
        say('STOP | %s' % stop)
        return 2


if __name__ == '__main__':
    sys.exit(main())
