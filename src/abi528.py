# SPDX-License-Identifier: GPL-3.0-or-later
"""Static imports and GNU version check for the locally linked R5.28 widget pair.

Run only after pinning the CPIO inputs. This reads ELF headers and metadata
in memory, without running the linker, the application or shared libraries.
This is not a relocation test or a hardware test.
"""
from collections import defaultdict
import re
import struct

import elf59
import elfdeps

APP = 'system/bin/pdx526-preview'
INTERPRETER = 'system/bin/linker64'
LD = 'ld-android.so'


from abi527 import _inspect, _need

def validate(files):
    """Use the donor linker's runtime SONAME for ld-android.so references."""
    def get(path):
        mode, data = files[path]
        _need(mode == (0o100755 if path.startswith('system/bin/') else 0o100644))
        return bytes(data)

    try:
        parts = {}
        pending = [APP]
        while pending:
            key = pending.pop()
            if key in parts:
                continue
            _need(len(parts) < 63)
            data = get(APP if key == APP else 'system/lib64/' + key)
            parts[key] = _inspect(data, key)
            pending.extend(parts[key][2])
        _need(50 <= len(parts) <= 63 and LD in parts and 'libminuitwrp.so' in parts)
        linker = _inspect(get(INTERPRETER), LD)
        _need(not linker[2] and parts[LD][0] <= linker[0])
        parts[LD] = linker
        supply = defaultdict(set)
        for key, (exports, _, _) in parts.items():
            for symbol in exports:
                supply[symbol].add(key)
        strong = versioned = missing_weak = 0
        for _, imports, _ in parts.values():
            for name, label, provider, weak in imports:
                sites = supply[(name, label)]
                ok = bool(sites and (provider is None or provider in sites))
                if weak:
                    missing_weak += int(not ok)
                else:
                    if not ok:
                        raise ValueError('r528_elf_import')
                    strong += 1
                    versioned += int(label is not None)
        _need(strong > 0 and versioned > 0)
        return dict(objects=len(parts)+1, libraries=len(parts)-1, strong_imports=strong,
                    versioned_strong_imports=versioned, weak_without_provider=missing_weak,
                    loads_4096_and_16384=True, runtime_tested=False)
    except (struct.error, KeyError, IndexError, UnicodeError) as exc:
        raise ValueError('r528_elf_layout') from exc
