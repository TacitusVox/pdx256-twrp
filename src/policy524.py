# SPDX-License-Identifier: GPL-2.0-only
"""Single recovery-only policy addition for the exact XQ-FS72 .265 lab image.

See policy/verify524.py and policy/rule524.c for independent reproduction.
This PC build step takes and returns bytes. No device or policy loading.
"""
from hashlib import sha256
from struct import Struct

BEFORE = '4ae137b6a196307c38d204449e104daaf9fa63df763c5a18cdb205870302cc9a'
AFTER = '42cd582bed3678914c876427af072e907cb1825f3cc26a623d0905122d20f602'
RULE = 'allow recovery system_dlkm_file:dir { read getattr open search };'
# libsepol resolved all numbers by symbol in this exact v30 input.
# Four little-endian u16 values followed by a u32 access vector.
ROW = Struct('<4HI').pack(1141, 738, 8, 1, 0x10040012)
COUNT = 35947
START = 134366
END = 583884
U32 = Struct('<I')


def apply(old):
    """Reproduce the verified libsepol rule without re-encoding unrelated data."""
    if type(old) is not bytes or len(old) != 688298 or sha256(old).hexdigest() != BEFORE:
        raise ValueError('r524_wrong_recovery_policy')
    if U32.unpack_from(old, START)[0] != COUNT or ROW in old:
        raise ValueError('r524_unexpected_policy_table')
    # Only the avtab item count and one new AVTAB_ALLOWED item change. In
    # particular retain Android's policy configuration bits and table order.
    new = old[:START] + U32.pack(COUNT + 1) + old[START+4:END] + ROW + old[END:]
    if len(new) != 688310 or sha256(new).hexdigest() != AFTER:
        raise ValueError('r524_recovery_policy_digest')
    return new
