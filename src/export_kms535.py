#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the four pinned TeamWin minuitwrp sources for offline review."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import kms528

def export(source,dest):
    source=Path(source).resolve(strict=True)
    dest=Path(dest)
    if not source.is_dir() or dest.exists() or dest.is_symlink():
        raise ValueError('Supply the original TeamWin source directory and a new output directory.')
    base=dest.parent.resolve(strict=True)
    if base==source or source in base.parents:
        raise ValueError('Choose a directory outside the source tree.')
    changes=kms528.build_overlay(source)
    dest.mkdir(mode=0o700)
    for name,blob in sorted(changes.items()):
        path=dest/name
        path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
        with path.open('xb') as f:
            f.write(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=kms528.OVERLAY_HASHES[name]:
            raise ValueError('Output differs at '+name)
        print(kms528.OVERLAY_HASHES[name],name)
    return len(changes)
if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('teamwin',type=Path)
    p.add_argument('destination',type=Path)
    a=p.parse_args()
    try: print('Generated',export(a.teamwin,a.destination),'source files. No checkout edits.')
    except (OSError,ValueError) as e: sys.exit('STOP | '+str(e))
