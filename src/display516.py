# SPDX-License-Identifier: GPL-2.0-only
"""XQ-FS72 71.1.A.2.265 • one-file recovery label correction. PC only."""
import hashlib
import stat
import struct

PREVIOUS = 'c4be22aeea289cec72f5f95db7e05b1539ab98f46771ca2f8b829389195fd984'
CORRECTED = 'af7e19d4a25dd475ee70cf8f6123c18d2dd1668bc9a91e3aa2ac66c969930771'
CPIO_BEFORE = 'e4d7137c5e18f3734d80aff93c0e2053c8b2c93a9078df22cc70738fd47f96f4'
CPIO_AFTER = '2b0779d6c68bc4c1b98fa95730c372250b82bc84a8847422ebd9473223579760'
VENDOR = 'vendor_file_contexts'
NODE = b'/dev/dri/card0'
LABEL = b'u:object_r:graphics_device:s0'
ROW = NODE.ljust(48) + LABEL + b'\n'
AFTER = '33b93e1b3b4719303243c34bb3ee572a800f70718b9bd131157c0c7985fbca52'
PINS = {
    VENDOR: '22e8033581237708ba895004db631071e812f28de88729529e04d7b04b398f74',
    'plat_file_contexts': '38db4ad3ddf43b1fd896e44bf096bb4a53128fc87d6a80b388b13dc99b0b2cc6',
    'system/lib64/libselinux.so': 'df7545995e15ba5f1a830481d8777a2eee14f400fb737dfa35dba1868f8bd6d2',
    'sepolicy': '4ae137b6a196307c38d204449e104daaf9fa63df763c5a18cdb205870302cc9a',
    'system/bin/init': '6ee422c801d542e5d82e3e1a642e3a13422a01071855593762a23d695c0f94d5',
    'system/etc/ueventd.rc': 'e981e8ada0289cfe8af031eb0f35f420a556a1dbd3b701c42bf94c5e68ad8b51',
    'system/bin/recovery': 'a19b0ad33ea4b95f291937af7c3aa39665706ab8257e5531b9c79e067ba186a7',
    'system/etc/init/hw/init.rc': 'ad4969c38bf516daedb0051b56e63b8c72f70d587c130b381c606113aa01ee38',
}

def check(value, reason):
    if not value:
        raise ValueError(reason)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def unpack(img, s):
    n, = struct.unpack_from('<I', img, 12)
    check(0<n<32<<20, 'Ramdisk length')
    return s._legacy(img[4096:4096+n])

def change(before, stock):
    check(len(before)==94 and before[VENDOR][0]==0o100644,
          'Unexpected R5.15 file layout')
    for name, expected in PINS.items():
        check(stat.S_ISREG(before[name][0]) and sha(before[name][1])==expected,
              'Unexpected R5.15 input '+name)
    check('vendor/etc/selinux/vendor_file_contexts' not in before and
          'vendor_file_contexts.bin' not in before and
          all(not bytes(before[k+'_file_contexts'][1]) for k in ('odm','product','system_ext')),
          'Review other context files')
    lib = bytes(before['system/lib64/libselinux.so'][1])
    # The pinned AArch64 libselinux uses a two-entry table per partition.
    off = struct.unpack_from('<QQ',lib,0x30240)
    check(off==(0x2c8c,0x3bd9) and
          [lib[x:x+60].split(b'\0')[0] for x in off]==
          [b'/vendor/etc/selinux/vendor_file_contexts',b'/vendor_file_contexts'],
          'Review context loader')
    found = [line for line in bytes(stock[VENDOR][1]).splitlines(True)
             if line.split()[:1]==[NODE]]
    check(found==[ROW], 'Unexpected stock card rule')
    old = bytes(before[VENDOR][1])
    updated = old + found[0]
    check(sha(updated)==AFTER, 'New vendor context digest')
    files = dict(before)
    files[VENDOR] = (before[VENDOR][0],updated)
    return files

def verify_change(old, new):
    check(old.keys()==new.keys() and len(new)==94, 'Member set changed')
    check([k for k in old if new[k]!=old[k]]==[VENDOR], 'More than one changed member')
    mode, body = old[VENDOR]
    check(mode==0o100644 and new[VENDOR]==(mode, bytes(body)+ROW)
          and sha(new[VENDOR][1])==AFTER, 'Unexpected label or metadata')

