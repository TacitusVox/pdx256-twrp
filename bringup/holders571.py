# SPDX-License-Identifier: GPL-3.0-or-later
"""Excerpt of carrier570.py, scoped to an exact input. No device I/O."""
from hashlib import sha256
def need(condition, label):
    if not condition:
        raise ValueError(label)
def sha(data):
    return sha256(data).hexdigest()

APP_SHA = '969fcdca9663ff4ee4b1195e037df54c382b521081ffabe195d3d95140bbf542'
# Dedicated installer only. For this exact build, Process_Fstab calls
# fs_mgr::CreateLogicalPartitions before the first fstab row is read.
# The original CBNZ jumps to the existing next block at 0xf8a8c on the
# no-automap path. Take that path for both results of access(). This omits
# one complete temporary string lifetime, including its constructor and
# destructor. This site has no role in the actual ZIP verification or the
# updater's separate block device checks. Do not generalize to other builds.
BRANCH = 0xf8a5c
AFTER = 0xf8a8c
BLOCK = bytes.fromhex('93010035e02340f9e8830191ff7f06a9ff3b00f98b550094'
                      'e0830191b2950494e883413968000036e03b40f9ce920494')
NO_MAP = '4a53919c887e0de38c2fb6db0d124f23263a6d6bebc1ed0b28a0154a91541ed0'
APP_OUT = 'b9cc8822bbaab9053eef59956286a4c2834dac55f8c1eae01f3d4e16528c93f6'
UNLOCK_CALLS = ((0xfa194, bytes.fromhex('43010094')), (0x1ed6c4, bytes.fromhex('f733fc97')))
CARD_ONLY = b'# PDX571 installer. Only the read-only exFAT card from twrp.flags is used.\n'
FSTAB_OUT = 'a28f93ac709254a93679d8627081fb1415991f9b27365dba97c7035da772387b'


def _no_automap(app):
    need(type(app) is bytes and sha(app) == APP_SHA and
         app[BRANCH:AFTER] == BLOCK and AFTER-BRANCH == 48, 'r571_automap_input')
    # b +48, preserving the original destination. No detached /dev nodes.
    b = (0x14000000 | ((AFTER-BRANCH)//4)).to_bytes(4, 'little')
    result = app[:BRANCH] + b + app[BRANCH+4:]
    need(b == bytes.fromhex('0c000014') and sha(result) == NO_MAP and
         result[:BRANCH]+BLOCK[:4]+result[BRANCH+4:] == app, 'r571_automap_output')
    # Do not ask TeamWin to change block read-only flags during the fstab
    # setup or GUI flash. Both are calls to the same void routine. Keep any
    # kernel protection and the signed installer's independent write checks.
    for site, bl in UNLOCK_CALLS:
        op = int.from_bytes(bl, 'little')
        imm = op & 0x3ffffff
        delta = imm if imm < 0x2000000 else imm - 0x4000000
        need(result[site:site+4] == bl and op >> 26 == 0b100101
             and site + 4*delta == 0xfa6a0, 'r571_unlock_site')
        result = result[:site] + bytes.fromhex('1f2003d5') + result[site+4:]
    need(sha(result) == APP_OUT, 'r571_recovery_output')
    return result
