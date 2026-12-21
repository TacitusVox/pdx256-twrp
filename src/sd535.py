# SPDX-License-Identifier: GPL-2.0-only
"""R5.35 card integration for one exact donor and the pinned TeamWin parser.

The caller supplies stock526.stage members after validation. The TeamWin v1
entry is visible in Mount, excluded from storage, settings and wipe lists.
Its underlying device is fixed, with no alternatives or filesystem detection.
Normal TeamWin Update_Size can temporarily mount inserted cards before any
tap and again after installation. This is not a device-wide write blocker.
An unrestricted updater can access block devices independently of this row.
See policy/verify535.py for the libsepol reproduction.
"""
from hashlib import sha256
from struct import Struct
import policy524
import stock526 as stock

BEFORE = policy524.AFTER
AFTER = '23d1f68b315d7a578541a08556a16efd2441957c9b330025de188ddfb16fb289'
RULES = ('allow recovery exfat:dir { read open search };',
         'allow recovery exfat:file { read getattr map open };')
# Directory getattr and filesystem mount privileges already exist. The file
# map permission lets TeamWin read selected ZIPs via CreateMemoryPackage.
AV = Struct('<4HI')
ROWS = (AV.pack(1141,470,8,1,0x10040002), AV.pack(1141,470,6,1,0x00040412))
U32 = Struct('<I')
START, END, COUNT = 134366, 583896, 35948

POLICY = 'sepolicy'
FLAGS = 'system/etc/twrp.flags'
DIR = 'external_sd'
FUSE = 'system/bin/exfat-fuse'
FUSE_SHA = '86a6028476cf17556b941b091d13f9d084174bb1231d6aeba3a20ff804c2b93e'
# /external_sd normally defaults to storage and wipe support. Clear both
# explicitly after the parser has assigned defaults. Keep no other rows.
ROW = (b'/external_sd exfat /dev/block/mmcblk1p1 flags=removable;ignoreblkid;'
       b'settingsstorage=0;storage=0;wipeingui=0;wipeduringfactoryreset=0;'
       b'canbewiped=0;backup=0;fsflags=ro,nodev,nosuid,noexec,noatime\n')
MARKERS = (b'I:Skipping Additional Fstab Processing', b'I:Processing remaining twrp.flags',
           b'/etc/twrp.flags\0', b'/external_sd\0', b'/system/bin/exfat-fuse\0',
           b'ignoreblkid\0', b'settingsstorage\0', b'storage\0', b'wipeingui\0',
           b'wipeduringfactoryreset\0', b'canbewiped\0', b'backup\0', b'removable\0',
           b'fsflags=\0', b'ro\0', b'noatime\0', b'nodev\0', b'noexec\0',
           b'nosuid\0', b'exfat\0')
UNSAFE = (b'Mounting exfat failed, trying vfat', b'Unable to parse vendor fstab')

def _require(ok, detail):
    if not ok:
        raise ValueError('r535_sd_' + detail)

def check_app(blob):
    """Extra feature checks. The caller binds the full pair independently."""
    # The optional TW_NO_EXFAT_FUSE code falls back to vfat with zero flags.
    # Omit the FUSE executable so its own unflagged path cannot run either.
    _require(isinstance(blob,(bytes,bytearray,memoryview)), 'binary')
    blob = bytes(blob)
    _require(all(k in blob for k in MARKERS) and not any(k in blob for k in UNSAFE),
             'parser_profile')
    return True

def _policy(old):
    _require(type(old) is bytes and len(old)==688310 and sha256(old).hexdigest()==BEFORE,
             'wrong_recovery_policy')
    _require(U32.unpack_from(old,START)==(COUNT,) and not any(row in old for row in ROWS),
             'unexpected_policy_table')
    new = old[:START]+U32.pack(COUNT+2)+old[START+4:END]+b''.join(ROWS)+old[END:]
    _require(len(new)==688334 and sha256(new).hexdigest()==AFTER,'policy_member')
    return new

def _base(files):
    _require(files.get('etc')==(0o120644,b'/system/etc') and
             files.get('system/etc')==(0o40755,b'') and
             'etc/twrp.flags' not in files and 'system/etc/twrp.fstab' not in files and
             'etc/twrp.fstab' not in files and 'etc/recovery.fstab' not in files,
             'fstab_alias')
    _require(files.get(stock.FSTAB,(None,))[0]==0o100644 and
             sha256(files[stock.FSTAB][1]).hexdigest()==stock.ORIGINALS[stock.FSTAB],
             'fstab')
    _require(not any(k.startswith(DIR+'/') for k in files), 'mount_tree')
    _require(files.get(stock.APP,(None,))[0]==0o100755,'app')
    check_app(files[stock.APP][1])

def verify(files):
    _base(files)
    _require(FUSE not in files and files.get(FLAGS)==(0o100644,ROW) and
             files.get(DIR)==(0o40755,b''),'profile')
    _require(files.get(POLICY,(None,))[0]==0o100644 and
             len(files[POLICY][1])==688334 and sha256(files[POLICY][1]).hexdigest()==AFTER,
             'policy_member')
    return True

def apply(files):
    """Return a new dict. No device, filesystem or mount operations."""
    _base(files)
    _require(DIR not in files and FLAGS not in files and
             files.get(FUSE,(None,))[0]==0o100755 and
             sha256(files[FUSE][1]).hexdigest()==FUSE_SHA, 'donor')
    _require(files.get(POLICY,(None,))[0]==0o100644,'donor_policy')
    out = dict(files)
    del out[FUSE]
    out[DIR]=(0o40755,b'')
    out[FLAGS]=(0o100644,ROW)
    out[POLICY]=(0o100644,_policy(bytes(files[POLICY][1])))
    verify(out)
    return out
